"""Phase 7 Full CRM Operations: External CRM Sync, Task Management, Deal Stage Validator, Handover, Quality Audit & Revenue Intelligence."""

from datetime import datetime, timezone
from typing import Any, Callable, Dict, List, Optional
import uuid

import httpx
from sqlalchemy.orm import Session

from app.control.approval_gate import create_approval_request
from app.control.monitoring import emit_outbox_event, write_audit_log
from app.models import (
    ApprovalRequest,
    Company,
    Contact,
    Deal,
    Lead,
    LeadEvent,
    Meeting,
    ProviderHealth,
    SalesTask,
    TenantSetting,
)
from app.providers.interfaces import ProviderActionResult
from app.providers.lead_sources import load_tenant_provider_config

STAGE_WEIGHTS: Dict[str, float] = {
    "New": 0.05,
    "Researched": 0.10,
    "Qualified": 0.15,
    "Contacted": 0.20,
    "Replied": 0.30,
    "Interested": 0.45,
    "Meeting Booked": 0.60,
    "Proposal Sent": 0.75,
    "Negotiation": 0.85,
    "Won": 1.00,
    "Lost": 0.00,
}

DEFAULT_PIPELINE_STAGES: List[str] = list(STAGE_WEIGHTS.keys())


def create_sales_task(
    db: Session,
    tenant_id: str,
    title: str,
    description: Optional[str] = None,
    lead_id: Optional[str] = None,
    assignee_type: str = "human",
    assignee_id: Optional[str] = None,
    priority: str = "medium",
    due_at: Optional[datetime] = None,
    actor_user_id: Optional[str] = None,
) -> Dict[str, Any]:
    """Create a persistent CRM task (Agent #45 Task Management)."""
    if lead_id:
        lead = db.query(Lead).filter(Lead.id == lead_id, Lead.tenant_id == tenant_id).first()
        if lead is None:
            raise LookupError(f"Lead '{lead_id}' not found.")

    task = SalesTask(
        tenant_id=tenant_id,
        lead_id=lead_id,
        title=title.strip(),
        description=description.strip() if description else None,
        assignee_type=assignee_type,
        assignee_id=assignee_id,
        priority=priority,
        status="pending",
        due_at=due_at,
    )
    db.add(task)
    db.flush()
    if lead_id:
        db.add(
            LeadEvent(
                tenant_id=tenant_id,
                lead_id=lead_id,
                event_type="task.created",
                actor_type="user" if actor_user_id else "agent",
                actor_id=actor_user_id or "task_management",
                summary=f"Created task: {task.title} ({task.priority})",
                metadata_json={"task_id": task.id},
            )
        )
    db.commit()
    db.refresh(task)
    write_audit_log(
        db, tenant_id, "user" if actor_user_id else "agent", actor_user_id or "task_management",
        "sales_task_created", "task", task.id, {"priority": task.priority},
    )
    return _serialize_task(task)


def update_sales_task_status(
    db: Session,
    tenant_id: str,
    task_id: str,
    status: str,
    actor_user_id: str,
) -> Dict[str, Any]:
    """Update a CRM task status cleanly."""
    task = db.query(SalesTask).filter(SalesTask.id == task_id, SalesTask.tenant_id == tenant_id).first()
    if task is None:
        raise LookupError(f"Task '{task_id}' not found.")
    task.status = status
    db.commit()
    db.refresh(task)
    write_audit_log(db, tenant_id, "user", actor_user_id, "sales_task_updated", "task", task.id, {"status": status})
    return _serialize_task(task)


def escalate_overdue_tasks(
    db: Session,
    tenant_id: str,
    now_utc: Optional[datetime] = None,
    actor_user_id: Optional[str] = None,
) -> Dict[str, Any]:
    """Detect overdue tasks past due_at and escalate them cleanly."""
    now = now_utc or datetime.now(timezone.utc)
    open_tasks = (
        db.query(SalesTask)
        .filter(SalesTask.tenant_id == tenant_id, SalesTask.status.in_(["pending", "in_progress"]))
        .all()
    )
    escalated_ids: List[str] = []
    for t in open_tasks:
        if t.due_at is not None:
            due = t.due_at if t.due_at.tzinfo else t.due_at.replace(tzinfo=timezone.utc)
            if due < now:
                t.status = "escalated_overdue"
                escalated_ids.append(t.id)
                emit_outbox_event(
                    db,
                    tenant_id,
                    event_type="task.overdue_escalated",
                    aggregate_type="task",
                    aggregate_id=t.id,
                    payload={"task_id": t.id, "title": t.title, "due_at": due.isoformat()},
                )
    db.commit()
    if escalated_ids:
        write_audit_log(
            db, tenant_id, "user" if actor_user_id else "agent", actor_user_id or "task_management",
            "overdue_tasks_escalated", "task_batch", tenant_id, {"count": len(escalated_ids)},
        )
    return {"escalated_count": len(escalated_ids), "escalated_task_ids": escalated_ids}


def transition_deal_stage(
    db: Session,
    tenant_id: str,
    deal_id: str,
    target_stage: str,
    actor_user_id: str,
    value_usd: Optional[float] = None,
    outcome_reason: Optional[str] = None,
    approval_request_id: Optional[str] = None,
    reopen: bool = False,
) -> Dict[str, Any]:
    """Validate deal pipeline transitions (Agent #43), enforce owner Sales Closing approval on Won (#38), and build Handover (#50)."""
    deal = db.query(Deal).filter(Deal.id == deal_id, Deal.tenant_id == tenant_id).first()
    if deal is None:
        raise LookupError(f"Deal '{deal_id}' not found.")

    settings = db.query(TenantSetting).filter(TenantSetting.tenant_id == tenant_id).first()
    allowed_stages = (settings.pipeline_stages if settings and settings.pipeline_stages else DEFAULT_PIPELINE_STAGES)
    if target_stage not in allowed_stages:
        raise ValueError(f"Invalid deal stage '{target_stage}'. Allowed: {', '.join(allowed_stages)}")

    if deal.stage in {"Won", "Lost"} and target_stage not in {deal.stage} and not reopen:
        raise ValueError(f"Cannot reopen closed deal from '{deal.stage}' to '{target_stage}' without reopen=true.")

    if value_usd is not None:
        deal.value_usd = float(value_usd)
    if outcome_reason is not None:
        deal.outcome_reason = outcome_reason.strip()

    # Spec §3 #38 Sales Closing ALWAYS requires human approval before marking Won
    if target_stage == "Won":
        approved_req = None
        if approval_request_id:
            approved_req = (
                db.query(ApprovalRequest)
                .filter(
                    ApprovalRequest.id == approval_request_id,
                    ApprovalRequest.tenant_id == tenant_id,
                    ApprovalRequest.action_type == "deal_closing_won",
                    ApprovalRequest.status == "approved",
                )
                .first()
            )
        if approved_req is None:
            existing_approved = (
                db.query(ApprovalRequest)
                .filter(
                    ApprovalRequest.tenant_id == tenant_id,
                    ApprovalRequest.action_type == "deal_closing_won",
                    ApprovalRequest.resource_id == deal.id,
                    ApprovalRequest.status == "approved",
                )
                .first()
            )
            approved_req = existing_approved

        if approved_req is None:
            pending = (
                db.query(ApprovalRequest)
                .filter(
                    ApprovalRequest.tenant_id == tenant_id,
                    ApprovalRequest.action_type == "deal_closing_won",
                    ApprovalRequest.resource_id == deal.id,
                    ApprovalRequest.status == "pending",
                )
                .first()
            )
            if pending is None:
                pending = create_approval_request(
                    db=db,
                    tenant_id=tenant_id,
                    action_type="deal_closing_won",
                    resource_type="deal",
                    resource_id=deal.id,
                    summary=f"Approve Sales Closing (Won) for deal '{deal.title}'",
                    payload={
                        "deal_id": deal.id,
                        "title": deal.title,
                        "value_usd": deal.value_usd,
                        "is_mock": deal.is_mock,
                        "requested_by_user_id": actor_user_id,
                    },
                    requested_by_agent="sales_closing",
                )
            return {
                "status": "needs_approval",
                "deal_id": deal.id,
                "current_stage": deal.stage,
                "requested_stage": "Won",
                "approval_request_id": pending.id,
                "message": "Sales Closing requires human approval before finalizing Won stage.",
            }

    prev_stage = deal.stage
    deal.stage = target_stage
    if target_stage == "Won":
        deal.outcome = "won"
    elif target_stage == "Lost":
        deal.outcome = "lost"
    else:
        deal.outcome = "open"

    if deal.lead_id:
        lead = db.query(Lead).filter(Lead.id == deal.lead_id, Lead.tenant_id == tenant_id).first()
        if lead and target_stage in {"Won", "Lost"}:
            lead.status = target_stage.lower()
        db.add(
            LeadEvent(
                tenant_id=tenant_id,
                lead_id=deal.lead_id,
                event_type=f"deal.stage_{target_stage.lower().replace(' ', '_')}",
                actor_type="user",
                actor_id=actor_user_id,
                summary=f"Deal '{deal.title}' transitioned {prev_stage} -> {target_stage}",
                metadata_json={"deal_id": deal.id, "value_usd": deal.value_usd, "is_mock": deal.is_mock},
            )
        )

    handover_packet = None
    if target_stage == "Won":
        handover_packet = _generate_customer_handover_packet(db, tenant_id, deal, actor_user_id)

    db.commit()
    db.refresh(deal)
    write_audit_log(
        db, tenant_id, "user", actor_user_id, "deal_stage_transitioned", "deal", deal.id,
        {"from": prev_stage, "to": target_stage, "is_mock": deal.is_mock},
    )
    return {
        "status": "transitioned",
        "deal_id": deal.id,
        "previous_stage": prev_stage,
        "stage": deal.stage,
        "outcome": deal.outcome,
        "value_usd": deal.value_usd,
        "is_mock": deal.is_mock,
        "handover_packet": handover_packet,
    }


def _generate_customer_handover_packet(db: Session, tenant_id: str, deal: Deal, actor_user_id: str) -> Dict[str, Any]:
    """Agent #50 Customer Handover: assemble requirements, commitments, and CS notification only after confirmed Won."""
    company = db.query(Company).filter(Company.id == deal.company_id, Company.tenant_id == tenant_id).first() if deal.company_id else None
    lead = db.query(Lead).filter(Lead.id == deal.lead_id, Lead.tenant_id == tenant_id).first() if deal.lead_id else None
    recent_events = (
        db.query(LeadEvent)
        .filter(LeadEvent.tenant_id == tenant_id, LeadEvent.lead_id == deal.lead_id)
        .order_by(LeadEvent.created_at.desc())
        .limit(10)
        .all()
        if deal.lead_id
        else []
    )
    packet = {
        "deal_id": deal.id,
        "deal_title": deal.title,
        "company_name": company.name if company else None,
        "value_usd": deal.value_usd,
        "outcome_reason": deal.outcome_reason or "Approved Won deal closing",
        "is_mock": deal.is_mock,
        "timeline_highlights": [e.summary for e in recent_events],
        "lead_status": lead.status if lead else None,
        "generated_at": datetime.now(timezone.utc).isoformat(),
    }
    task = SalesTask(
        tenant_id=tenant_id,
        lead_id=deal.lead_id,
        title=f"Customer Handover: {deal.title}",
        description=f"Owner/CS onboarding handover packet prepared (is_mock={deal.is_mock}).",
        assignee_type="human",
        assignee_id=actor_user_id,
        priority="high",
        status="pending",
    )
    db.add(task)
    emit_outbox_event(
        db,
        tenant_id,
        event_type="handover.completed",
        aggregate_type="deal",
        aggregate_id=deal.id,
        payload=packet,
    )
    return packet


def get_deal_handover_packet(db: Session, tenant_id: str, deal_id: str) -> Dict[str, Any]:
    deal = db.query(Deal).filter(Deal.id == deal_id, Deal.tenant_id == tenant_id).first()
    if deal is None:
        raise LookupError(f"Deal '{deal_id}' not found.")
    if deal.stage != "Won":
        raise PermissionError("Customer Handover packet is only available after confirmed deal Won stage (Agent #50).")
    company = db.query(Company).filter(Company.id == deal.company_id, Company.tenant_id == tenant_id).first() if deal.company_id else None
    return {
        "deal_id": deal.id,
        "title": deal.title,
        "stage": deal.stage,
        "company_name": company.name if company else None,
        "value_usd": deal.value_usd,
        "is_mock": deal.is_mock,
        "outcome_reason": deal.outcome_reason,
    }


def sync_external_crm(
    db: Session,
    tenant_id: str,
    use_mock: bool = True,
    provider_key: str = "crm",
    actor_user_id: Optional[str] = None,
    http_post_fn: Optional[Callable[[str, Dict[str, str], Dict[str, Any]], Any]] = None,
) -> Dict[str, Any]:
    """Agents #39 & #40: Push internal CRM leads/deals to configured external CRM or MockCRMProvider."""
    leads = db.query(Lead).filter(Lead.tenant_id == tenant_id).order_by(Lead.updated_at.desc()).limit(50).all()
    deals = db.query(Deal).filter(Deal.tenant_id == tenant_id).order_by(Deal.updated_at.desc()).limit(50).all()

    if use_mock:
        prov = ProviderActionResult(
            ok=True,
            provider_name="mock_crm",
            status="mock_synced",
            is_mock=True,
            external_id=f"mock-crm-batch-{uuid.uuid4().hex[:8]}",
        )
    else:
        enabled, _paid, cfg = load_tenant_provider_config(db, tenant_id, provider_key)
        endpoint = str(cfg.get("api_endpoint") or "").strip()
        api_key = str(cfg.get("api_key") or "").strip()
        if not enabled or not endpoint or not api_key:
            raise PermissionError(f"NEEDS-PROVIDER: External CRM credentials ('{provider_key}') are not configured/enabled.")
        payload = {
            "leads": [{"id": l.id, "status": l.status, "qualification_score": l.qualification_score} for l in leads],
            "deals": [{"id": d.id, "title": d.title, "stage": d.stage, "value_usd": d.value_usd} for d in deals],
        }
        poster = http_post_fn or (lambda u, h, p: httpx.post(u, headers=h, json=p, timeout=15.0))
        resp = poster(endpoint, {"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"}, payload)
        if getattr(resp, "status_code", 500) >= 400:
            raise RuntimeError(f"External CRM API failed with HTTP {resp.status_code}.")
        prov = ProviderActionResult(
            ok=True,
            provider_name=provider_key,
            status="synced",
            is_mock=False,
            external_id=str((resp.json() or {}).get("sync_id") or f"crm-{uuid.uuid4().hex[:8]}"),
        )

    health = db.query(ProviderHealth).filter(ProviderHealth.tenant_id == tenant_id, ProviderHealth.provider_key == prov.provider_name).first()
    if health is None:
        health = ProviderHealth(tenant_id=tenant_id, provider_key=prov.provider_name, status="mocked" if use_mock else "connected", detail=prov.status)
        db.add(health)
    else:
        health.status = "mocked" if use_mock else "connected"
        health.last_checked_at = datetime.now(timezone.utc)
        health.detail = prov.status
    db.commit()
    write_audit_log(
        db, tenant_id, "user" if actor_user_id else "agent", actor_user_id or "lead_synchronization",
        "external_crm_synced", "crm", prov.external_id or provider_key, {"is_mock": use_mock, "leads": len(leads), "deals": len(deals)},
    )
    return {
        "provider": prov.provider_name,
        "status": prov.status,
        "sync_id": prov.external_id,
        "leads_synced": len(leads),
        "deals_synced": len(deals),
        "is_mock": prov.is_mock,
    }


def audit_crm_data_quality(
    db: Session,
    tenant_id: str,
    create_cleanup_tasks: bool = False,
    actor_user_id: Optional[str] = None,
) -> Dict[str, Any]:
    """Agent #47 CRM Data Quality: detect incomplete, unverified, or stale CRM records without fabricating missing values."""
    companies = db.query(Company).filter(Company.tenant_id == tenant_id).all()
    contacts = db.query(Contact).filter(Contact.tenant_id == tenant_id).all()
    deals = db.query(Deal).filter(Deal.tenant_id == tenant_id).all()

    issues: List[Dict[str, Any]] = []
    for c in companies:
        if not c.domain:
            issues.append({"entity": "company", "id": c.id, "issue": "missing_domain", "detail": f"Company '{c.name}' has no normalized domain."})
    for ct in contacts:
        if not ct.email and not ct.phone:
            issues.append({"entity": "contact", "id": ct.id, "issue": "missing_contact_channels", "detail": "Contact has neither email nor phone."})
        elif ct.email and ct.email_verification_status in {"unknown", "invalid"}:
            issues.append({"entity": "contact", "id": ct.id, "issue": f"email_{ct.email_verification_status}", "detail": f"Email status is {ct.email_verification_status}."})
    for d in deals:
        if d.stage not in {"New", "Lost"} and d.value_usd is None:
            issues.append({"entity": "deal", "id": d.id, "issue": "missing_deal_value", "detail": f"Deal '{d.title}' in '{d.stage}' has no assigned value."})

    created_tasks = 0
    if create_cleanup_tasks and issues:
        for iss in issues[:5]:
            db.add(
                SalesTask(
                    tenant_id=tenant_id,
                    title=f"CRM Cleanup: {iss['issue']}",
                    description=iss["detail"],
                    assignee_type="human",
                    priority="low",
                    status="pending",
                )
            )
            created_tasks += 1
        db.commit()

    write_audit_log(
        db, tenant_id, "user" if actor_user_id else "agent", actor_user_id or "crm_data_quality",
        "crm_data_quality_audited", "crm", tenant_id, {"issue_count": len(issues)},
    )
    return {
        "total_companies": len(companies),
        "total_contacts": len(contacts),
        "total_deals": len(deals),
        "issue_count": len(issues),
        "issues": issues[:50],
        "cleanup_tasks_created": created_tasks,
    }


def compute_revenue_intelligence(db: Session, tenant_id: str) -> Dict[str, Any]:
    """Agent #49 Revenue Intelligence: report real closed revenue separately from MOCK deals and labeled forecasts."""
    deals = db.query(Deal).filter(Deal.tenant_id == tenant_id).all()
    leads_total = db.query(Lead).filter(Lead.tenant_id == tenant_id).count()
    meetings_total = db.query(Meeting).filter(Meeting.tenant_id == tenant_id).count()

    actual_closed = 0.0
    mock_closed = 0.0
    real_pipeline_unweighted = 0.0
    real_weighted_forecast = 0.0
    mock_weighted_forecast = 0.0
    stage_breakdown: Dict[str, Dict[str, Any]] = {}

    for d in deals:
        val = float(d.value_usd or 0.0)
        weight = STAGE_WEIGHTS.get(d.stage, 0.1)
        st = stage_breakdown.setdefault(d.stage, {"count": 0, "real_count": 0, "mock_count": 0, "total_value_usd": 0.0})
        st["count"] += 1
        st["total_value_usd"] = round(st["total_value_usd"] + val, 2)
        if d.is_mock:
            st["mock_count"] += 1
            if d.stage == "Won":
                mock_closed += val
            elif d.stage != "Lost":
                mock_weighted_forecast += val * weight
        else:
            st["real_count"] += 1
            if d.stage == "Won":
                actual_closed += val
            elif d.stage != "Lost":
                real_pipeline_unweighted += val
                real_weighted_forecast += val * weight

    unavailable: List[str] = []
    if not any((not d.is_mock) for d in deals):
        unavailable.append("real_closed_revenue (no non-mock deals exist yet)")

    return {
        "actual_metrics": {
            "actual_closed_revenue_usd": round(actual_closed, 2),
            "real_pipeline_value_usd": round(real_pipeline_unweighted, 2),
            "total_leads": leads_total,
            "total_meetings": meetings_total,
            "real_deals_count": sum(1 for d in deals if not d.is_mock),
        },
        "mock_metrics": {
            "mock_closed_revenue_usd": round(mock_closed, 2),
            "mock_weighted_forecast_usd": round(mock_weighted_forecast, 2),
            "mock_deals_count": sum(1 for d in deals if d.is_mock),
        },
        "labeled_forecast": {
            "real_weighted_forecast_usd": round(real_weighted_forecast, 2),
            "assumptions": "Deterministic stage probability weights applied to open deals only; unavailable values default to $0.00.",
            "stage_weights": STAGE_WEIGHTS,
        },
        "stage_breakdown": stage_breakdown,
        "unavailable_metrics": unavailable,
    }


def _serialize_task(t: SalesTask) -> Dict[str, Any]:
    return {
        "id": t.id,
        "lead_id": t.lead_id,
        "title": t.title,
        "description": t.description,
        "assignee_type": t.assignee_type,
        "assignee_id": t.assignee_id,
        "priority": t.priority,
        "status": t.status,
        "due_at": t.due_at.isoformat() if t.due_at else None,
        "created_at": t.created_at.isoformat() if t.created_at else None,
    }
