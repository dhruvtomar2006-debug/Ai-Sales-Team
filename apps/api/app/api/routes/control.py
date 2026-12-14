"""Compliance Guard, Kill Switch, Human Approval Gate, Budget Governor, and Audit Logs."""

from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.control.approval_gate import OPERATING_MODES, decide_approval_request
from app.control.budget_governor import check_budget_allowance
from app.control.compliance_guard import evaluate_can_send, get_effective_country_rules
from app.control.monitoring import write_audit_log
from app.control.outbox_worker import poll_outbox_once
from app.services.lead_lock import LeadLockConflictError
from app.services.mock_execution import execute_mock_email_send
from app.core.dependencies import (
    AuthContext,
    get_auth_context,
    get_tenant_db,
    require_manager_or_owner,
    require_operator,
    require_owner,
)
from app.models import (
    AgentTask,
    ApprovalRequest,
    AuditLog,
    KillSwitch,
    OutboxEvent,
    ScheduledAction,
    SuppressionEntry,
    TenantSetting,
    UsageMetering,
)
from app.schemas.control import (
    ApprovalDecisionRequest,
    CanSendCheckRequest,
    KillSwitchCreateRequest,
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
        campaign_id=payload.campaign_id,
        action=payload.action,
        country_code=payload.country_code,
        recipient_timezone=payload.recipient_timezone,
        has_unsubscribe_mechanism=payload.has_unsubscribe_mechanism,
        has_approved_template=payload.has_approved_template,
        registry_status=payload.registry_status,
        attempt_count_today=payload.attempt_count_today,
        approval_granted=payload.approval_granted,
        estimated_cost_usd=payload.estimated_cost_usd,
    )
    db.commit()
    return {
        "decision": decision.decision,
        "allowed": decision.allowed,
        "reasons": decision.reasons,
        "country_code": decision.country_code,
        "rule_version": decision.rule_version,
        "checked_at": decision.checked_at.isoformat(),
    }


@router.get("/kill-switches")
def list_kill_switches(
    ctx: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_tenant_db),
):
    rows = (
        db.query(KillSwitch)
        .filter(KillSwitch.tenant_id == ctx.tenant_id)
        .order_by(KillSwitch.created_at.desc())
        .all()
    )
    return {
        "items": [
            {
                "id": k.id,
                "scope_type": k.scope_type,
                "scope_id": k.scope_id,
                "is_active": k.is_active,
                "reason": k.reason,
                "created_at": k.created_at.isoformat(),
            }
            for k in rows
        ]
    }


@router.post("/kill-switches", status_code=201)
def activate_kill_switch(
    payload: KillSwitchCreateRequest,
    ctx: AuthContext = Depends(require_manager_or_owner),
    db: Session = Depends(get_tenant_db),
):
    """Activate global, tenant, channel, or campaign kill switch and cancel queued jobs."""
    if payload.scope_type in {"global", "tenant"} and ctx.role != "owner":
        raise HTTPException(status_code=403, detail="Only owner can activate global or tenant-wide kill switches.")
    if payload.scope_type in {"channel", "campaign"} and not payload.scope_id:
        raise HTTPException(status_code=400, detail=f"scope_id is required for '{payload.scope_type}' kill switch.")

    ks = KillSwitch(
        tenant_id=ctx.tenant_id,
        scope_type=payload.scope_type,
        scope_id=payload.scope_id,
        is_active=True,
        reason=payload.reason,
        activated_by_user_id=ctx.user.id,
    )
    db.add(ks)

    # Sync legacy boolean when global/tenant kill switch activates
    if payload.scope_type in {"global", "tenant"}:
        settings = db.query(TenantSetting).filter(TenantSetting.tenant_id == ctx.tenant_id).first()
        if settings:
            settings.global_kill_switch = True

    # Stop already-queued scheduled actions, agent tasks, and pending outbox events
    cancelled_jobs = 0
    for sched in db.query(ScheduledAction).filter(ScheduledAction.tenant_id == ctx.tenant_id, ScheduledAction.status == "scheduled").all():
        if payload.scope_type in {"global", "tenant"} or (
            payload.scope_type == "channel" and sched.payload_json.get("channel") == payload.scope_id
        ) or (
            payload.scope_type == "campaign" and sched.payload_json.get("campaign_id") == payload.scope_id
        ):
            sched.status = "cancelled_by_kill_switch"
            cancelled_jobs += 1

    for task in db.query(AgentTask).filter(AgentTask.tenant_id == ctx.tenant_id, AgentTask.status == "pending").all():
        if payload.scope_type in {"global", "tenant"} or (
            payload.scope_type == "channel" and task.payload.get("channel") == payload.scope_id
        ) or (
            payload.scope_type == "campaign" and task.payload.get("campaign_id") == payload.scope_id
        ):
            task.status = "cancelled_by_kill_switch"
            cancelled_jobs += 1

    for evt in db.query(OutboxEvent).filter(OutboxEvent.tenant_id == ctx.tenant_id, OutboxEvent.status == "pending").all():
        if payload.scope_type in {"global", "tenant"} or (
            payload.scope_type == "channel" and evt.payload_json.get("channel") == payload.scope_id
        ) or (
            payload.scope_type == "campaign" and (evt.aggregate_id == payload.scope_id or evt.payload_json.get("campaign_id") == payload.scope_id)
        ):
            evt.status = "cancelled_by_kill_switch"
            cancelled_jobs += 1

    db.commit()
    db.refresh(ks)
    write_audit_log(
        db,
        ctx.tenant_id,
        "user",
        ctx.user.id,
        "kill_switch_activated",
        "kill_switch",
        ks.id,
        {"scope_type": ks.scope_type, "scope_id": ks.scope_id, "cancelled_jobs": cancelled_jobs},
    )
    return {"id": ks.id, "scope_type": ks.scope_type, "scope_id": ks.scope_id, "is_active": True, "cancelled_jobs": cancelled_jobs}


@router.delete("/kill-switches/{switch_id}")
def deactivate_kill_switch(
    switch_id: str,
    ctx: AuthContext = Depends(require_owner),
    db: Session = Depends(get_tenant_db),
):
    ks = db.query(KillSwitch).filter(KillSwitch.id == switch_id, KillSwitch.tenant_id == ctx.tenant_id).first()
    if ks is None:
        raise HTTPException(status_code=404, detail="Kill switch not found.")
    ks.is_active = False
    ks.deactivated_at = datetime.now(timezone.utc)
    if ks.scope_type in {"global", "tenant"}:
        other_active = (
            db.query(KillSwitch)
            .filter(
                KillSwitch.tenant_id == ctx.tenant_id,
                KillSwitch.id != ks.id,
                KillSwitch.scope_type.in_(["global", "tenant"]),
                KillSwitch.is_active.is_(True),
            )
            .first()
        )
        if other_active is None:
            settings = db.query(TenantSetting).filter(TenantSetting.tenant_id == ctx.tenant_id).first()
            if settings:
                settings.global_kill_switch = False
    db.commit()
    write_audit_log(db, ctx.tenant_id, "user", ctx.user.id, "kill_switch_deactivated", "kill_switch", ks.id)
    return {"id": ks.id, "is_active": False}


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
    ctx: AuthContext = Depends(require_manager_or_owner),
    db: Session = Depends(get_tenant_db),
):
    """Approve, reject, edit, pause, resume, cancel, or escalate an approval request."""
    req_row = (
        db.query(ApprovalRequest)
        .filter(ApprovalRequest.id == approval_id, ApprovalRequest.tenant_id == ctx.tenant_id)
        .first()
    )
    if req_row is None:
        raise HTTPException(status_code=404, detail="Approval request not found.")
    owner_only_actions = {
        "increase_spend_limit",
        "enable_paid_provider",
        "compliance_policy_change",
        "high_value_deal",
        "contractual_commitment",
        "discount_or_special_offer",
        "pricing_exception",
        "sales_closing",
    }
    if req_row.action_type in owner_only_actions and ctx.role != "owner":
        raise HTTPException(status_code=403, detail="Only owner may decide commercial, policy, or spend approvals.")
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

    mock_execution = None
    if (
        payload.execute_mock
        and req.resource_type == "email_message"
        and req.status in {"approved", "edited_and_approved"}
    ):
        try:
            mock_execution = execute_mock_email_send(
                db=db,
                tenant_id=ctx.tenant_id,
                email_id=req.resource_id,
                idempotency_key=payload.idempotency_key,
            )
        except PermissionError as exc:
            raise HTTPException(status_code=403, detail=str(exc)) from exc
        except LeadLockConflictError as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        except LookupError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc

    resp = {"id": req.id, "status": req.status, "decision_note": req.decision_note}
    if mock_execution is not None:
        resp["mock_execution"] = mock_execution
    return resp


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
    ctx: AuthContext = Depends(require_operator),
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


@router.get("/outbox")
def list_outbox_events(
    ctx: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_tenant_db),
):
    rows = (
        db.query(OutboxEvent)
        .filter(OutboxEvent.tenant_id == ctx.tenant_id)
        .order_by(OutboxEvent.created_at.desc())
        .limit(50)
        .all()
    )
    return {
        "items": [
            {
                "id": e.id,
                "event_type": e.event_type,
                "aggregate_type": e.aggregate_type,
                "aggregate_id": e.aggregate_id,
                "status": e.status,
                "created_at": e.created_at.isoformat(),
            }
            for e in rows
        ]
    }


@router.post("/outbox/poll")
def trigger_outbox_poll(
    ctx: AuthContext = Depends(require_manager_or_owner),
    db: Session = Depends(get_tenant_db),
):
    """Run one deterministic outbox polling cycle for the active tenant."""
    return poll_outbox_once(db, tenant_id=ctx.tenant_id)
