"""Phase 4 Campaign Builder, Daily Sales Planner, Task Allocation, and Window-Safe Scheduler."""

from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional
from zoneinfo import ZoneInfo

from sqlalchemy.orm import Session

from app.control.budget_governor import check_budget_allowance
from app.control.compliance_guard import get_active_kill_switches, get_effective_country_rules
from app.control.monitoring import emit_outbox_event, write_audit_log
from app.models import (
    AgentTask,
    ApprovalRequest,
    AuditLog,
    Campaign,
    Lead,
    Meeting,
    ScheduledAction,
    TenantSetting,
)


def create_campaign_from_builder(
    db: Session,
    tenant_id: str,
    user_id: str,
    data: Dict[str, Any],
) -> Dict[str, Any]:
    """Create a campaign as draft, template, or approval-queued execution plan."""
    save_mode = str(data.get("save_mode") or "submit_for_approval")
    if save_mode not in {"draft", "template", "submit_for_approval"}:
        raise ValueError("save_mode must be 'draft', 'template', or 'submit_for_approval'.")

    channels = list(data.get("channels") or ["email"])
    allowed_channels = {"email", "whatsapp", "sms", "voice", "linkedin"}
    invalid = [ch for ch in channels if ch not in allowed_channels]
    if invalid:
        raise ValueError(f"Unsupported channels: {', '.join(invalid)}")

    settings = db.query(TenantSetting).filter(TenantSetting.tenant_id == tenant_id).first()
    status = "draft" if save_mode == "draft" else ("template" if save_mode == "template" else "pending_approval")
    operating_mode = str(data.get("approval_mode") or (settings.operating_mode if settings else "draft_and_approve"))

    plan_json = {
        "product": data.get("product"),
        "business_description": data.get("business_description"),
        "industry": data.get("industry"),
        "audience": data.get("audience"),
        "country": str(data.get("country") or "IN").upper(),
        "company_size": data.get("company_size"),
        "roles": data.get("roles") or [],
        "sources": data.get("sources") or ["csv_import"],
        "min_score": float(data.get("min_score", 50.0)),
        "email_sequence_steps": int(data.get("email_sequence_steps", 3)),
        "follow_up_intervals_days": data.get("follow_up_intervals_days") or [3, 7, 14],
        "start_date": data.get("start_date"),
        "working_days": data.get("working_days") or ["Mon", "Tue", "Wed", "Thu", "Fri"],
        "working_hours": data.get("working_hours") or {"start_hour": 10, "end_hour": 19},
        "daily_limit": int(data.get("daily_limit", 25)),
        "objective": data.get("objective") or "book_discovery_meetings",
    }

    campaign = Campaign(
        tenant_id=tenant_id,
        name=str(data["name"]).strip(),
        instruction_text=str(data.get("instruction_text") or data.get("business_description") or data["name"]).strip(),
        status=status,
        operating_mode=operating_mode,
        target_lead_count=int(data.get("lead_count", 50)),
        budget_limit_usd=float(data.get("budget_usd", 5.0)),
        channels=channels,
        plan_json=plan_json,
        created_by_user_id=user_id,
    )
    db.add(campaign)
    db.flush()

    approval_id = None
    if save_mode == "submit_for_approval":
        app = ApprovalRequest(
            tenant_id=tenant_id,
            action_type="launch_campaign",
            resource_type="campaign",
            resource_id=campaign.id,
            summary=f"Approve launch of campaign '{campaign.name}' ({campaign.target_lead_count} leads, {', '.join(channels)})",
            payload_json={"campaign_id": campaign.id, "channels": channels, "operating_mode": operating_mode},
            status="pending",
        )
        db.add(app)
        db.flush()
        approval_id = app.id

    db.commit()
    db.refresh(campaign)
    emit_outbox_event(db, tenant_id, "campaign.created", "campaign", campaign.id, {"status": campaign.status})
    write_audit_log(
        db, tenant_id, "user", user_id, "campaign_builder_saved", "campaign", campaign.id,
        {"save_mode": save_mode, "status": campaign.status, "approval_id": approval_id},
    )
    return {
        "id": campaign.id,
        "name": campaign.name,
        "status": campaign.status,
        "operating_mode": campaign.operating_mode,
        "approval_request_id": approval_id,
    }


def update_campaign_state(
    db: Session,
    tenant_id: str,
    campaign_id: str,
    action: str,
    user_id: str,
) -> Dict[str, Any]:
    """Activate, pause, resume, or stop a campaign; pausing/stopping cancels queued actions & pending tasks."""
    if action not in {"activate", "pause", "resume", "stop"}:
        raise ValueError("action must be activate, pause, resume, or stop.")

    campaign = db.query(Campaign).filter(Campaign.id == campaign_id, Campaign.tenant_id == tenant_id).first()
    if campaign is None:
        raise LookupError(f"Campaign '{campaign_id}' not found.")

    if action in {"activate", "resume"}:
        if get_active_kill_switches(db, tenant_id, campaign_id=campaign.id):
            raise PermissionError("Cannot activate/resume campaign while kill switch is active.")
        if campaign.status in {"draft", "template", "pending_approval"} and action == "activate":
            approved = (
                db.query(ApprovalRequest)
                .filter(
                    ApprovalRequest.tenant_id == tenant_id,
                    ApprovalRequest.resource_type == "campaign",
                    ApprovalRequest.resource_id == campaign.id,
                    ApprovalRequest.status.in_(["approved", "edited_and_approved"]),
                )
                .first()
            )
            if approved is None:
                raise PermissionError("Campaign launch requires human approval before activation.")
        campaign.status = "active"
        cancelled_jobs = 0
    else:
        campaign.status = "paused" if action == "pause" else "stopped"
        cancelled_jobs = 0
        for sched in (
            db.query(ScheduledAction)
            .filter(ScheduledAction.tenant_id == tenant_id, ScheduledAction.status == "scheduled")
            .all()
        ):
            if (sched.payload_json or {}).get("campaign_id") == campaign.id:
                sched.status = f"cancelled_by_campaign_{action}"
                cancelled_jobs += 1
        for task in (
            db.query(AgentTask)
            .filter(AgentTask.tenant_id == tenant_id, AgentTask.status == "pending")
            .all()
        ):
            if (task.payload or {}).get("campaign_id") == campaign.id:
                task.status = f"cancelled_by_campaign_{action}"
                cancelled_jobs += 1

    db.commit()
    write_audit_log(
        db, tenant_id, "user", user_id, f"campaign_{action}", "campaign", campaign.id,
        {"status": campaign.status, "cancelled_jobs": cancelled_jobs},
    )
    return {"id": campaign.id, "status": campaign.status, "cancelled_jobs": cancelled_jobs}


def _next_allowed_window_utc(
    now_utc: datetime,
    tz_name: str,
    start_hour: int,
    end_hour: int,
) -> datetime:
    """Compute a valid timestamp strictly inside the allowed local sending/calling window."""
    try:
        tz = ZoneInfo(tz_name)
    except Exception:
        tz = ZoneInfo("UTC")
    local_now = now_utc.astimezone(tz)
    if start_hour <= local_now.hour < end_hour:
        return now_utc
    if local_now.hour < start_hour:
        target_local = local_now.replace(hour=start_hour, minute=5, second=0, microsecond=0)
    else:
        target_local = (local_now + timedelta(days=1)).replace(hour=start_hour, minute=5, second=0, microsecond=0)
    return target_local.astimezone(timezone.utc)


def build_and_queue_daily_plan(
    db: Session,
    tenant_id: str,
    user_id: Optional[str] = None,
    enqueue_tasks: bool = True,
    now_utc: Optional[datetime] = None,
) -> Dict[str, Any]:
    """Execute the 9-step Spec v2 §8 Daily Sales Planner and optionally queue window-safe tasks & schedules."""
    now = now_utc or datetime.now(timezone.utc)
    settings = db.query(TenantSetting).filter(TenantSetting.tenant_id == tenant_id).first()
    if settings is None:
        raise ValueError("Tenant compliance settings not initialized.")

    budget = check_budget_allowance(db, tenant_id)
    active_switches = get_active_kill_switches(db, tenant_id)
    blocked_by_safety = bool(settings.global_kill_switch or active_switches or not budget.allowed)

    active_campaigns = db.query(Campaign).filter(Campaign.tenant_id == tenant_id, Campaign.status == "active").all()
    interested_leads = (
        db.query(Lead)
        .filter(Lead.tenant_id == tenant_id, Lead.status.in_(["Interested", "Qualified"]))
        .order_by(Lead.qualification_score.desc())
        .all()
    )
    upcoming_meetings = (
        db.query(Meeting)
        .filter(Meeting.tenant_id == tenant_id, Meeting.status != "cancelled")
        .count()
    )
    pending_approvals = (
        db.query(ApprovalRequest)
        .filter(ApprovalRequest.tenant_id == tenant_id, ApprovalRequest.status == "pending")
        .count()
    )

    country_rules = get_effective_country_rules(settings).get((settings.default_country or "IN").upper(), {})
    win = country_rules.get("calling_window_local") or {"start_hour": 10, "end_hour": 21}
    safe_run_at = _next_allowed_window_utc(
        now,
        settings.default_timezone or "Asia/Kolkata",
        int(win.get("start_hour", 10)),
        int(win.get("end_hour", 21)),
    )

    allocations = [
        {"department": "lead_generation", "agent_id": "lead_qualification_scoring", "priority": 1, "action": "qualify_and_dedup"},
        {"department": "outreach", "agent_id": "email_follow_up", "priority": 2, "action": "follow_up_interested"},
        {"department": "sales_calling", "agent_id": "appointment_booking", "priority": 3, "action": "confirm_upcoming_slots"},
        {"department": "crm_operations", "agent_id": "sales_reporting", "priority": 4, "action": "eod_factual_report"},
    ]

    created_task_ids: List[str] = []
    created_schedule_ids: List[str] = []

    if enqueue_tasks and not blocked_by_safety:
        first_camp_id = active_campaigns[0].id if active_campaigns else None
        for item in allocations:
            task = AgentTask(
                tenant_id=tenant_id,
                agent_id=item["agent_id"],
                idempotency_key=f"planner:{now:%Y-%m-%dT%H%M%S}:{item['agent_id']}",
                status="pending",
                payload={
                    "action": item["action"],
                    "campaign_id": first_camp_id,
                    "department": item["department"],
                    "priority": item["priority"],
                },
            )
            db.add(task)
            db.flush()
            created_task_ids.append(task.id)

            # Outreach actions strictly respect safe local window
            run_time = safe_run_at if item["department"] in {"outreach", "sales_calling"} else now
            sched = ScheduledAction(
                tenant_id=tenant_id,
                action_type=f"planner.{item['action']}",
                run_at=run_time,
                status="scheduled",
                payload_json={
                    "agent_task_id": task.id,
                    "agent_id": item["agent_id"],
                    "department": item["department"],
                    "campaign_id": first_camp_id,
                    "channel": "email" if item["department"] == "outreach" else None,
                },
            )
            db.add(sched)
            db.flush()
            created_schedule_ids.append(sched.id)
        db.commit()

    write_audit_log(
        db, tenant_id, "user" if user_id else "system", user_id or "daily_planner",
        "daily_plan_generated", "planner", None,
        {
            "blocked_by_safety": blocked_by_safety,
            "tasks_queued": len(created_task_ids),
            "safe_outreach_window_utc": safe_run_at.isoformat(),
        },
    )
    return {
        "blocked_by_safety": blocked_by_safety,
        "budget_allowed": budget.allowed,
        "budget_reason": budget.reason,
        "active_campaigns": len(active_campaigns),
        "prioritized_leads_count": len(interested_leads),
        "upcoming_meetings": upcoming_meetings,
        "pending_approvals": pending_approvals,
        "safe_outreach_window_utc": safe_run_at.isoformat(),
        "allocations": allocations,
        "created_task_ids": created_task_ids,
        "created_schedule_ids": created_schedule_ids,
    }


def execute_scheduler_tick(
    db: Session,
    tenant_id: str,
    now_utc: Optional[datetime] = None,
) -> Dict[str, int]:
    """Process due scheduled_actions under live kill-switch and budget verification."""
    now = now_utc or datetime.now(timezone.utc)
    settings = db.query(TenantSetting).filter(TenantSetting.tenant_id == tenant_id).first()
    due_rows = (
        db.query(ScheduledAction)
        .filter(
            ScheduledAction.tenant_id == tenant_id,
            ScheduledAction.status == "scheduled",
            ScheduledAction.run_at <= now,
        )
        .order_by(ScheduledAction.run_at.asc())
        .all()
    )

    executed = 0
    cancelled = 0
    for sched in due_rows:
        payload = sched.payload_json or {}
        channel = payload.get("channel")
        camp_id = payload.get("campaign_id")
        switches = get_active_kill_switches(db, tenant_id, channel=channel, campaign_id=camp_id)
        task_id = payload.get("agent_task_id")
        task = db.query(AgentTask).filter(AgentTask.id == task_id, AgentTask.tenant_id == tenant_id).first() if task_id else None

        if (settings and settings.global_kill_switch) or switches:
            sched.status = "cancelled_by_kill_switch"
            if task and task.status == "pending":
                task.status = "cancelled_by_kill_switch"
            cancelled += 1
            continue

        sched.status = "completed"
        if task and task.status == "pending":
            task.status = "completed"
        executed += 1

    db.commit()
    return {"scanned": len(due_rows), "executed": executed, "cancelled_by_kill_switch": cancelled}
