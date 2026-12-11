"""Compliance Guard, Kill Switch, Human Approval Gate, Budget Governor, and Audit Logs."""

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.control.approval_gate import OPERATING_MODES, decide_approval_request
from app.control.budget_governor import check_budget_allowance
from app.control.compliance_guard import evaluate_can_send, get_effective_country_rules
from app.control.monitoring import write_audit_log
from app.core.dependencies import AuthContext, get_auth_context, get_tenant_db, require_owner
from app.models import ApprovalRequest, AuditLog, SuppressionEntry, TenantSetting, UsageMetering
from app.schemas.control import (
    ApprovalDecisionRequest,
    CanSendCheckRequest,
    SuppressionCreateRequest,
    TenantSettingsUpdate,
)

router = APIRouter(prefix="/control", tags=["control"])


@router.get("/settings")
def get_tenant_settings(
    ctx: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_tenant_db),
):
    """Return operating mode, kill switch, budget limits, and country compliance rules."""
    settings = db.query(TenantSetting).filter(TenantSetting.tenant_id == ctx.tenant_id).first()
    if settings is None:
        raise HTTPException(status_code=404, detail="Tenant settings not found.")
    return {
        "operating_mode": settings.operating_mode,
        "available_operating_modes": list(OPERATING_MODES),
        "global_kill_switch": settings.global_kill_switch,
        "daily_budget_usd": settings.daily_budget_usd,
        "monthly_budget_usd": settings.monthly_budget_usd,
        "default_country": settings.default_country,
        "default_timezone": settings.default_timezone,
        "pipeline_stages": settings.pipeline_stages,
        "effective_country_rules": get_effective_country_rules(settings),
    }


@router.patch("/settings")
def update_tenant_settings(
    payload: TenantSettingsUpdate,
    ctx: AuthContext = Depends(require_owner),
    db: Session = Depends(get_tenant_db),
):
    """Update operating mode, kill switch, budgets, or country compliance rules (owner only)."""
    settings = db.query(TenantSetting).filter(TenantSetting.tenant_id == ctx.tenant_id).first()
    if settings is None:
        raise HTTPException(status_code=404, detail="Tenant settings not found.")

    if payload.operating_mode is not None:
        if payload.operating_mode not in OPERATING_MODES:
            raise HTTPException(status_code=400, detail="Invalid operating mode.")
        settings.operating_mode = payload.operating_mode
    if payload.global_kill_switch is not None:
        settings.global_kill_switch = payload.global_kill_switch
    if payload.daily_budget_usd is not None:
        settings.daily_budget_usd = payload.daily_budget_usd
    if payload.monthly_budget_usd is not None:
        settings.monthly_budget_usd = payload.monthly_budget_usd
    if payload.default_country is not None:
        settings.default_country = payload.default_country.upper()
    if payload.default_timezone is not None:
        settings.default_timezone = payload.default_timezone
    if payload.compliance_rules is not None:
        settings.compliance_rules = payload.compliance_rules

    db.commit()
    db.refresh(settings)
    write_audit_log(
        db,
        ctx.tenant_id,
        "user",
        ctx.user.id,
        "tenant_settings_updated",
        "tenant_settings",
        settings.id,
        payload.model_dump(exclude_none=True),
    )
    return {
        "operating_mode": settings.operating_mode,
        "global_kill_switch": settings.global_kill_switch,
        "daily_budget_usd": settings.daily_budget_usd,
        "monthly_budget_usd": settings.monthly_budget_usd,
        "default_country": settings.default_country,
        "default_timezone": settings.default_timezone,
    }


@router.post("/can-send")
def check_can_send(
    payload: CanSendCheckRequest,
    ctx: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_tenant_db),
):
    """Run central Compliance Guard can_send evaluation."""
    decision = evaluate_can_send(
        db=db,
        tenant_id=ctx.tenant_id,
        channel=payload.channel,
        recipient_identifier=payload.recipient_identifier,
        contact_id=payload.contact_id,
        country_code=payload.country_code,
        recipient_timezone=payload.recipient_timezone,
        has_unsubscribe_mechanism=payload.has_unsubscribe_mechanism,
        has_approved_template=payload.has_approved_template,
    )
    db.commit()
    return {
        "allowed": decision.allowed,
        "reasons": decision.reasons,
        "country_code": decision.country_code,
        "checked_at": decision.checked_at.isoformat(),
    }


@router.get("/approvals")
def list_approvals(
    ctx: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_tenant_db),
):
    """List approval requests for the tenant."""
    items = (
        db.query(ApprovalRequest)
        .filter(ApprovalRequest.tenant_id == ctx.tenant_id)
        .order_by(ApprovalRequest.created_at.desc())
        .all()
    )
    return {
        "items": [
            {
                "id": a.id,
                "action_type": a.action_type,
                "resource_type": a.resource_type,
                "resource_id": a.resource_id,
                "summary": a.summary,
                "status": a.status,
                "requested_by_agent": a.requested_by_agent,
                "created_at": a.created_at.isoformat(),
            }
            for a in items
        ]
    }


@router.post("/approvals/{approval_id}/decide")
def decide_approval(
    approval_id: str,
    payload: ApprovalDecisionRequest,
    ctx: AuthContext = Depends(require_owner),
    db: Session = Depends(get_tenant_db),
):
    """Approve, reject, edit, pause, resume, cancel, or escalate an approval request."""
    try:
        req = decide_approval_request(
            db=db,
            tenant_id=ctx.tenant_id,
            approval_id=approval_id,
            decision=payload.decision,
            user_id=ctx.user.id,
            note=payload.note,
            edited_payload=payload.edited_payload,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    return {"id": req.id, "status": req.status, "decision_note": req.decision_note}


@router.get("/suppression")
def list_suppression(
    ctx: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_tenant_db),
):
    entries = db.query(SuppressionEntry).filter(SuppressionEntry.tenant_id == ctx.tenant_id).all()
    return {
        "items": [
            {"id": e.id, "channel": e.channel, "identifier": e.identifier, "reason": e.reason}
            for e in entries
        ]
    }


@router.post("/suppression", status_code=201)
def add_suppression(
    payload: SuppressionCreateRequest,
    ctx: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_tenant_db),
):
    normalized = payload.identifier.strip().lower()
    existing = (
        db.query(SuppressionEntry)
        .filter(
            SuppressionEntry.tenant_id == ctx.tenant_id,
            SuppressionEntry.channel == payload.channel,
            SuppressionEntry.identifier == normalized,
        )
        .first()
    )
    if existing is not None:
        raise HTTPException(status_code=409, detail="Recipient is already in suppression list for this channel.")
    entry = SuppressionEntry(
        tenant_id=ctx.tenant_id,
        channel=payload.channel,
        identifier=normalized,
        reason=payload.reason,
    )
    db.add(entry)
    db.commit()
    db.refresh(entry)
    write_audit_log(
        db, ctx.tenant_id, "user", ctx.user.id, "suppression_added", "suppression", entry.id,
        {"channel": payload.channel, "identifier": normalized},
    )
    return {"id": entry.id, "channel": entry.channel, "identifier": entry.identifier}


@router.get("/usage")
def get_usage_and_budget(
    ctx: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_tenant_db),
):
    """Return actual provider usage and budget status."""
    budget = check_budget_allowance(db, ctx.tenant_id)
    events = (
        db.query(UsageMetering)
        .filter(UsageMetering.tenant_id == ctx.tenant_id)
        .order_by(UsageMetering.created_at.desc())
        .limit(50)
        .all()
    )
    return {
        "budget": {
            "allowed": budget.allowed,
            "reason": budget.reason,
            "daily_spent_usd": budget.daily_spent_usd,
            "daily_limit_usd": budget.daily_limit_usd,
            "monthly_spent_usd": budget.monthly_spent_usd,
            "monthly_limit_usd": budget.monthly_limit_usd,
        },
        "recent_metering": [
            {
                "id": e.id,
                "provider_key": e.provider_key,
                "operation": e.operation,
                "units": e.units,
                "cost_usd": e.cost_usd,
                "is_measured": e.is_measured,
                "created_at": e.created_at.isoformat(),
            }
            for e in events
        ],
    }


@router.get("/audit-logs")
def list_audit_logs(
    ctx: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_tenant_db),
):
    logs = (
        db.query(AuditLog)
        .filter(AuditLog.tenant_id == ctx.tenant_id)
        .order_by(AuditLog.created_at.desc())
        .limit(100)
        .all()
    )
    return {
        "items": [
            {
                "id": l.id,
                "actor_type": l.actor_type,
                "actor_id": l.actor_id,
                "action": l.action,
                "resource_type": l.resource_type,
                "resource_id": l.resource_id,
                "details": l.details_json,
                "created_at": l.created_at.isoformat(),
            }
            for l in logs
        ]
    }
