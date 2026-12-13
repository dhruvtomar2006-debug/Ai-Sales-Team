"""Reusable Agent Runtime enforcing contracts, tool allowlists, safety, and persistence."""

from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any, Callable, Dict, List, Optional

from sqlalchemy.orm import Session

from app.core.sanitization import sanitize_untrusted_text
from app.control.budget_governor import check_budget_allowance
from app.control.company_brain import retrieve_company_knowledge
from app.control.compliance_guard import get_active_kill_switches
from app.models import AgentRun, AuditLog, TenantSetting


@dataclass(frozen=True)
class AgentContract:
    """Canonical specification for each of the 50 specialist agents."""

    id: str
    agent_number: int
    name: str
    department: str
    responsibilities: List[str]
    instructions: str
    input_schema: Dict[str, Any]
    output_schema: Dict[str, Any]
    allowed_tools: List[str]
    trigger_events: List[str]
    emitted_events: List[str]
    dependencies: List[str]
    required_integrations: List[str]
    permission_requirements: List[str]
    approval_requirements: List[str]
    execution_limits: Dict[str, Any]
    model: str
    rate_limit: Dict[str, Any]
    status: str                 # ACTIVE | MOCK-ONLY | NEEDS-PROVIDER | DISABLED-BY-POLICY
    prompt_version: str
    usage_counters: Dict[str, Any]
    implementation_status: str  # registered | phase1_foundation | implemented | disabled_by_policy
    test_status: str            # unit_tested | untested | blocked
    provider_status: str        # internal_ready | unconfigured | disabled_by_policy | connected


@dataclass
class AgentExecutionResult:
    """Truthful outcome of an AgentRuntime invocation."""

    run_id: str
    agent_id: str
    status: str  # completed | blocked | failed | unconfigured
    output: Dict[str, Any]
    error: Optional[str] = None


class AgentRuntime:
    """Shared execution engine for all 50 specialist agents."""

    def __init__(self, handlers: Optional[Dict[str, Callable[..., Dict[str, Any]]]] = None) -> None:
        self._handlers = handlers or {}

    def register_handler(self, agent_id: str, fn: Callable[..., Dict[str, Any]]) -> None:
        self._handlers[agent_id] = fn

    def validate_tool_access(self, contract: AgentContract, requested_tools: List[str]) -> List[str]:
        """Return disallowed tools if an agent attempts to call outside its allowlist."""
        allowed = set(contract.allowed_tools)
        return [tool for tool in requested_tools if tool not in allowed]

    def execute(
        self,
        db: Session,
        contract: AgentContract,
        tenant_id: str,
        payload: Dict[str, Any],
        requested_tools: Optional[List[str]] = None,
        campaign_id: Optional[str] = None,
        trigger_event: Optional[str] = None,
    ) -> AgentExecutionResult:
        """Execute an agent under compliance, budget, schema, and prompt-injection guards."""
        now = datetime.now(timezone.utc)

        run = AgentRun(
            tenant_id=tenant_id,
            agent_id=contract.id,
            campaign_id=campaign_id,
            status="running",
            trigger_event=trigger_event,
            prompt_version=contract.prompt_version,
            input_payload=payload,
            started_at=now,
        )
        db.add(run)
        db.flush()

        # 1. Policy check
        if contract.status == "DISABLED-BY-POLICY" or contract.implementation_status == "disabled_by_policy":
            run.status = "blocked"
            run.error_message = "Agent capability is DISABLED-BY-POLICY."
            run.completed_at = datetime.now(timezone.utc)
            db.commit()
            return AgentExecutionResult(
                run_id=run.id,
                agent_id=contract.id,
                status="blocked",
                output={},
                error=run.error_message,
            )

        # 2. Kill switch & budget check
        settings = db.query(TenantSetting).filter(TenantSetting.tenant_id == tenant_id).first()
        active_switches = get_active_kill_switches(
            db,
            tenant_id,
            channel=str(payload.get("channel")) if payload.get("channel") else None,
            campaign_id=campaign_id,
        )
        if ((settings and settings.global_kill_switch) or active_switches) and contract.department in {"outreach", "sales_calling"}:
            run.status = "blocked"
            run.error_message = "Execution blocked: Emergency kill switch is active."
            run.completed_at = datetime.now(timezone.utc)
            db.commit()
            return AgentExecutionResult(
                run_id=run.id,
                agent_id=contract.id,
                status="blocked",
                output={},
                error=run.error_message,
            )

        budget = check_budget_allowance(db, tenant_id)
        if not budget.allowed:
            run.status = "blocked"
            run.error_message = budget.reason
            run.completed_at = datetime.now(timezone.utc)
            db.commit()
            return AgentExecutionResult(
                run_id=run.id,
                agent_id=contract.id,
                status="blocked",
                output={},
                error=budget.reason,
            )

        # 3. Tool allowlist validation
        disallowed = self.validate_tool_access(contract, requested_tools or [])
        if disallowed:
            run.status = "blocked"
            run.error_message = f"Unauthorized tools requested: {', '.join(disallowed)}"
            run.completed_at = datetime.now(timezone.utc)
            db.add(
                AuditLog(
                    tenant_id=tenant_id,
                    actor_type="agent",
                    actor_id=contract.id,
                    action="tool_access_denied",
                    resource_type="agent_run",
                    resource_id=run.id,
                    details_json={"disallowed_tools": disallowed},
                )
            )
            db.commit()
            return AgentExecutionResult(
                run_id=run.id,
                agent_id=contract.id,
                status="blocked",
                output={},
                error=run.error_message,
            )

        # 4. Recursively sanitize all string values in payload against prompt injection
        injection_flags: List[str] = []

        def _sanitize_value(val: Any) -> Any:
            if isinstance(val, str):
                res = sanitize_untrusted_text(val)
                if res.injection_detected:
                    injection_flags.extend(res.matched_rules)
                return res.sanitized_text
            if isinstance(val, list):
                return [_sanitize_value(item) for item in val]
            if isinstance(val, dict):
                return {key: _sanitize_value(inner) for key, inner in val.items()}
            return val

        sanitized_payload: Dict[str, Any] = _sanitize_value(payload)

        if injection_flags:
            db.add(
                AuditLog(
                    tenant_id=tenant_id,
                    actor_type="system",
                    actor_id="agent_runtime",
                    action="prompt_injection_flagged",
                    resource_type="agent_run",
                    resource_id=run.id,
                    details_json={"agent_id": contract.id, "matched_rules": injection_flags},
                )
            )

        # 5. Required fields check from input_schema
        required = contract.input_schema.get("required", [])
        missing = [field for field in required if field not in payload or payload[field] in (None, "")]
        if missing:
            run.status = "failed"
            run.error_message = f"Missing required input fields: {', '.join(missing)}"
            run.completed_at = datetime.now(timezone.utc)
            db.commit()
            return AgentExecutionResult(
                run_id=run.id,
                agent_id=contract.id,
                status="failed",
                output={},
                error=run.error_message,
            )

        # 6. Execute registered handler or honestly report foundation/phase status
        handler = self._handlers.get(contract.id)
        if handler is None:
            knowledge_hits = retrieve_company_knowledge(
                db, tenant_id, query=str(payload.get("query") or contract.name), limit=2
            )
            run.status = "unconfigured"
            run.output_payload = {
                "status": contract.implementation_status,
                "provider_status": contract.provider_status,
                "knowledge_citations": [h["source_reference"] for h in knowledge_hits],
                "message": (
                    f"{contract.name} is registered in Phase 1 with schema & governance controls, "
                    "and will execute live workflows in its assigned department phase."
                ),
            }
            run.completed_at = datetime.now(timezone.utc)
            db.commit()
            return AgentExecutionResult(
                run_id=run.id,
                agent_id=contract.id,
                status="unconfigured",
                output=run.output_payload,
            )

        try:
            output = handler(db=db, tenant_id=tenant_id, payload=sanitized_payload, contract=contract)
            run.status = "completed"
            run.output_payload = output
            run.completed_at = datetime.now(timezone.utc)
            db.commit()
            return AgentExecutionResult(
                run_id=run.id,
                agent_id=contract.id,
                status="completed",
                output=output,
            )
        except Exception as exc:
            run.status = "failed"
            run.error_message = str(exc)
            run.completed_at = datetime.now(timezone.utc)
            db.commit()
            return AgentExecutionResult(
                run_id=run.id,
                agent_id=contract.id,
                status="failed",
                output={},
                error=str(exc),
            )
