"""Departments, Department Managers, and 50-agent registry + AgentRuntime inspection endpoints."""

from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from app.agents.handlers import register_phase2_handlers
from app.agents.registry import AGENT_BY_ID, ALL_50_AGENTS, DEPARTMENT_MANAGERS, DEPARTMENTS
from app.core.dependencies import AuthContext, get_auth_context, get_tenant_db, require_operator
from app.models import AgentRun
from app.runtime.agent_runtime import AgentRuntime
from app.schemas.control import AgentExecuteRequest

router = APIRouter(tags=["agents"])
_runtime = register_phase2_handlers(AgentRuntime())


@router.get("/departments")
def list_departments(_ctx: AuthContext = Depends(get_auth_context)):
    """Return all 4 departments, their 4 Department Managers, and real agent status counts."""
    summaries = []
    for dept in DEPARTMENTS:
        members = [a for a in ALL_50_AGENTS if a.department == dept["id"]]
        manager = next((m for m in DEPARTMENT_MANAGERS if m["department"] == dept["id"]), None)
        summaries.append(
            {
                **dept,
                "manager": manager,
                "registered_count": len(members),
                "status_breakdown": {
                    "ACTIVE": sum(1 for m in members if m.status == "ACTIVE"),
                    "MOCK-ONLY": sum(1 for m in members if m.status == "MOCK-ONLY"),
                    "NEEDS-PROVIDER": sum(1 for m in members if m.status == "NEEDS-PROVIDER"),
                    "DISABLED-BY-POLICY": sum(1 for m in members if m.status == "DISABLED-BY-POLICY"),
                },
                "agents": [
                    {
                        "agent_number": m.agent_number,
                        "id": m.id,
                        "name": m.name,
                        "status": m.status,
                        "prompt_version": m.prompt_version,
                        "implementation_status": m.implementation_status,
                        "test_status": m.test_status,
                        "provider_status": m.provider_status,
                    }
                    for m in members
                ],
            }
        )
    return {
        "total_departments": len(summaries),
        "total_department_managers": len(DEPARTMENT_MANAGERS),
        "total_agents": len(ALL_50_AGENTS),
        "departments": summaries,
    }


@router.get("/agents")
def list_agents(
    department: Optional[str] = Query(default=None),
    status: Optional[str] = Query(default=None),
    _ctx: AuthContext = Depends(get_auth_context),
):
    """List all 50 specialist agents with Spec v2 statuses and honest readiness tracking."""
    items = [
        a
        for a in ALL_50_AGENTS
        if (department is None or a.department == department)
        and (status is None or a.status == status)
    ]
    return {
        "total": len(items),
        "items": [
            {
                "agent_number": a.agent_number,
                "id": a.id,
                "name": a.name,
                "department": a.department,
                "status": a.status,
                "model": a.model,
                "prompt_version": a.prompt_version,
                "responsibilities": a.responsibilities,
                "allowed_tools": a.allowed_tools,
                "trigger_events": a.trigger_events,
                "emitted_events": a.emitted_events,
                "dependencies": a.dependencies,
                "required_integrations": a.required_integrations,
                "permission_requirements": a.permission_requirements,
                "approval_requirements": a.approval_requirements,
                "execution_limits": a.execution_limits,
                "rate_limit": a.rate_limit,
                "usage_counters": a.usage_counters,
                "implementation_status": a.implementation_status,
                "test_status": a.test_status,
                "provider_status": a.provider_status,
            }
            for a in items
        ],
    }


@router.get("/agents/{agent_id}")
def get_agent_detail(agent_id: str, _ctx: AuthContext = Depends(get_auth_context)):
    """Return full contract schema for one specialist agent."""
    contract = AGENT_BY_ID.get(agent_id)
    if contract is None:
        raise HTTPException(status_code=404, detail="Specialist agent not found.")
    return contract.__dict__


@router.post("/agents/{agent_id}/execute")
def execute_agent(
    agent_id: str,
    payload: AgentExecuteRequest,
    ctx: AuthContext = Depends(require_operator),
    db: Session = Depends(get_tenant_db),
):
    """Execute an agent through the guarded AgentRuntime."""
    contract = AGENT_BY_ID.get(agent_id)
    if contract is None:
        raise HTTPException(status_code=404, detail="Specialist agent not found.")
    result = _runtime.execute(
        db=db,
        contract=contract,
        tenant_id=ctx.tenant_id,
        payload=payload.payload,
        requested_tools=payload.requested_tools,
        campaign_id=payload.campaign_id,
        trigger_event=payload.trigger_event,
    )
    return {
        "run_id": result.run_id,
        "agent_id": result.agent_id,
        "status": result.status,
        "output": result.output,
        "error": result.error,
    }


@router.get("/agent-runs")
def list_agent_runs(
    ctx: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_tenant_db),
):
    """List recent agent execution runs for the active tenant."""
    runs = (
        db.query(AgentRun)
        .filter(AgentRun.tenant_id == ctx.tenant_id)
        .order_by(AgentRun.created_at.desc())
        .limit(50)
        .all()
    )
    return {
        "items": [
            {
                "id": r.id,
                "agent_id": r.agent_id,
                "status": r.status,
                "prompt_version": r.prompt_version,
                "tokens_used": r.tokens_used,
                "cost_usd": r.cost_usd,
                "error_message": r.error_message,
                "created_at": r.created_at.isoformat(),
            }
            for r in runs
        ]
    }
