"""Workspace read/create routes backed by real tenant DB rows (zero fabricated data)."""

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.agents.registry import ALL_50_AGENTS
from app.control.monitoring import emit_outbox_event, write_audit_log
from app.core.dependencies import AuthContext, get_auth_context, get_tenant_db, require_manager_or_owner
from app.models import (
    ApprovalRequest,
    CallRecord,
    Campaign,
    ChannelMessage,
    Company,
    CompanyProfile,
    Contact,
    ConversationThread,
    Deal,
    EmailMessage,
    Lead,
    Meeting,
    SalesReport,
    SalesTask,
    TenantSetting,
)
from app.schemas.control import CampaignCreateRequest

router = APIRouter(prefix="/workspace", tags=["workspace"])


@router.get("/overview")
def get_overview(
    ctx: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_tenant_db),
):
    """Return strictly real database counts for Overview Dashboard (never fabricated)."""
    settings = db.query(TenantSetting).filter(TenantSetting.tenant_id == ctx.tenant_id).first()
    profile = db.query(CompanyProfile).filter(CompanyProfile.tenant_id == ctx.tenant_id).first()
    return {
        "company_onboarded": profile is not None,
        "operating_mode": settings.operating_mode if settings else "draft_and_approve",
        "global_kill_switch": settings.global_kill_switch if settings else False,
        "agents_registered": len(ALL_50_AGENTS),
        "departments_count": 4,
        "counts": {
            "campaigns": db.query(Campaign).filter(Campaign.tenant_id == ctx.tenant_id).count(),
            "leads": db.query(Lead).filter(Lead.tenant_id == ctx.tenant_id).count(),
            "companies": db.query(Company).filter(Company.tenant_id == ctx.tenant_id).count(),
            "contacts": db.query(Contact).filter(Contact.tenant_id == ctx.tenant_id).count(),
            "deals": db.query(Deal).filter(Deal.tenant_id == ctx.tenant_id).count(),
            "meetings": db.query(Meeting).filter(Meeting.tenant_id == ctx.tenant_id).count(),
            "calls": db.query(CallRecord).filter(CallRecord.tenant_id == ctx.tenant_id).count(),
            "pending_approvals": (
                db.query(ApprovalRequest)
                .filter(ApprovalRequest.tenant_id == ctx.tenant_id, ApprovalRequest.status == "pending")
                .count()
            ),
            "tasks": db.query(SalesTask).filter(SalesTask.tenant_id == ctx.tenant_id).count(),
        },
    }


@router.get("/campaigns")
def list_campaigns(ctx: AuthContext = Depends(get_auth_context), db: Session = Depends(get_tenant_db)):
    rows = db.query(Campaign).filter(Campaign.tenant_id == ctx.tenant_id).order_by(Campaign.created_at.desc()).all()
    return {
        "items": [
            {
                "id": c.id,
                "name": c.name,
                "instruction_text": c.instruction_text,
                "status": c.status,
                "operating_mode": c.operating_mode,
                "target_lead_count": c.target_lead_count,
                "budget_limit_usd": c.budget_limit_usd,
                "channels": c.channels,
                "plan_json": c.plan_json,
                "created_at": c.created_at.isoformat(),
            }
            for c in rows
        ]
    }


@router.post("/campaigns", status_code=201)
def create_campaign_draft(
    payload: CampaignCreateRequest,
    ctx: AuthContext = Depends(require_manager_or_owner),
    db: Session = Depends(get_tenant_db),
):
    allowed_channels = {"email", "whatsapp", "sms", "voice", "linkedin"}
    invalid_channels = [ch for ch in payload.channels if ch not in allowed_channels]
    if invalid_channels:
        raise HTTPException(status_code=400, detail=f"Unsupported channel(s): {', '.join(invalid_channels)}")
    settings = db.query(TenantSetting).filter(TenantSetting.tenant_id == ctx.tenant_id).first()
    campaign = Campaign(
        tenant_id=ctx.tenant_id,
        name=payload.name,
        instruction_text=payload.instruction_text,
        status="pending_approval",
        operating_mode=settings.operating_mode if settings else "draft_and_approve",
        target_lead_count=payload.target_lead_count,
        budget_limit_usd=payload.budget_limit_usd,
        channels=payload.channels,
        plan_json=payload.plan_json,
        created_by_user_id=ctx.user.id,
    )
    db.add(campaign)
    db.flush()
    approval = ApprovalRequest(
        tenant_id=ctx.tenant_id,
        action_type="launch_campaign",
        resource_type="campaign",
        resource_id=campaign.id,
        summary=f"Approve launch of campaign '{campaign.name}' ({campaign.target_lead_count} leads)",
        payload_json={"campaign_id": campaign.id, "channels": campaign.channels},
        status="pending",
    )
    db.add(approval)
    db.commit()
    db.refresh(campaign)
    emit_outbox_event(db, ctx.tenant_id, "campaign.created", "campaign", campaign.id, {"name": campaign.name})
    write_audit_log(db, ctx.tenant_id, "user", ctx.user.id, "campaign_draft_created", "campaign", campaign.id)
    return {"id": campaign.id, "status": campaign.status, "approval_request_id": approval.id}


@router.get("/leads")
def list_leads(ctx: AuthContext = Depends(get_auth_context), db: Session = Depends(get_tenant_db)):
    rows = db.query(Lead).filter(Lead.tenant_id == ctx.tenant_id).order_by(Lead.created_at.desc()).all()
    return {
        "items": [
            {
                "id": r.id,
                "campaign_id": r.campaign_id,
                "company_id": r.company_id,
                "status": r.status,
                "qualification_score": r.qualification_score,
                "score_breakdown": r.score_breakdown,
                "source_provider": r.source_provider,
                "source_url": r.source_url,
                "data_quality_status": r.data_quality_status,
            }
            for r in rows
        ]
    }


@router.get("/companies")
def list_companies(ctx: AuthContext = Depends(get_auth_context), db: Session = Depends(get_tenant_db)):
    rows = db.query(Company).filter(Company.tenant_id == ctx.tenant_id).order_by(Company.created_at.desc()).all()
    return {
        "items": [
            {
                "id": r.id,
                "name": r.name,
                "domain": r.domain,
                "industry": r.industry,
                "country": r.country,
                "source_provider": r.source_provider,
                "data_quality_status": r.data_quality_status,
            }
            for r in rows
        ]
    }


@router.get("/contacts")
def list_contacts(ctx: AuthContext = Depends(get_auth_context), db: Session = Depends(get_tenant_db)):
    rows = db.query(Contact).filter(Contact.tenant_id == ctx.tenant_id).order_by(Contact.created_at.desc()).all()
    return {
        "items": [
            {
                "id": r.id,
                "full_name": r.full_name,
                "title": r.title,
                "email": r.email,
                "email_verification_status": r.email_verification_status,
                "source_provider": r.source_provider,
            }
            for r in rows
        ]
    }


@router.get("/inbox")
def list_inbox(ctx: AuthContext = Depends(get_auth_context), db: Session = Depends(get_tenant_db)):
    threads = db.query(ConversationThread).filter(ConversationThread.tenant_id == ctx.tenant_id).all()
    return {
        "items": [
            {
                "id": t.id,
                "channel": t.channel,
                "stage": t.stage,
                "last_classification": t.last_classification,
                "assigned_to_human": t.assigned_to_human,
            }
            for t in threads
        ]
    }


@router.get("/emails")
def list_emails(ctx: AuthContext = Depends(get_auth_context), db: Session = Depends(get_tenant_db)):
    rows = db.query(EmailMessage).filter(EmailMessage.tenant_id == ctx.tenant_id).order_by(EmailMessage.created_at.desc()).all()
    return {
        "items": [
            {
                "id": r.id,
                "lead_id": r.lead_id,
                "thread_id": r.thread_id,
                "subject": r.subject,
                "status": r.status,
                "direction": r.direction,
                "is_mock": r.is_mock,
                "draft_version": r.draft_version,
                "approved_draft_version": r.approved_draft_version,
                "reply_classification": r.reply_classification,
            }
            for r in rows
        ]
    }


@router.get("/messages")
def list_messages(ctx: AuthContext = Depends(get_auth_context), db: Session = Depends(get_tenant_db)):
    rows = db.query(ChannelMessage).filter(ChannelMessage.tenant_id == ctx.tenant_id).all()
    return {"items": [{"id": r.id, "channel": r.channel, "status": r.status, "direction": r.direction} for r in rows]}


@router.get("/calls")
def list_calls(ctx: AuthContext = Depends(get_auth_context), db: Session = Depends(get_tenant_db)):
    rows = db.query(CallRecord).filter(CallRecord.tenant_id == ctx.tenant_id).order_by(CallRecord.created_at.desc()).all()
    return {
        "items": [
            {
                "id": r.id,
                "lead_id": r.lead_id,
                "direction": r.direction,
                "status": r.status,
                "provider_call_sid": r.provider_call_sid,
                "recording_consent_verified": r.recording_consent_verified,
                "transcript_status": r.transcript_status,
                "language_detected": r.language_detected,
                "analysis": r.analysis_json,
            }
            for r in rows
        ]
    }


@router.get("/meetings")
def list_meetings(ctx: AuthContext = Depends(get_auth_context), db: Session = Depends(get_tenant_db)):
    rows = db.query(Meeting).filter(Meeting.tenant_id == ctx.tenant_id).order_by(Meeting.scheduled_start.desc()).all()
    return {
        "items": [
            {
                "id": r.id,
                "lead_id": r.lead_id,
                "title": r.title,
                "status": r.status,
                "is_mock": r.is_mock,
                "scheduled_start": r.scheduled_start.isoformat(),
                "scheduled_end": r.scheduled_end.isoformat(),
            }
            for r in rows
        ]
    }


@router.get("/deals")
def list_deals(ctx: AuthContext = Depends(get_auth_context), db: Session = Depends(get_tenant_db)):
    rows = db.query(Deal).filter(Deal.tenant_id == ctx.tenant_id).order_by(Deal.created_at.desc()).all()
    return {
        "items": [
            {
                "id": r.id,
                "lead_id": r.lead_id,
                "title": r.title,
                "stage": r.stage,
                "value_usd": r.value_usd,
                "outcome": r.outcome,
                "is_mock": r.is_mock,
            }
            for r in rows
        ]
    }


@router.get("/tasks")
def list_tasks(ctx: AuthContext = Depends(get_auth_context), db: Session = Depends(get_tenant_db)):
    rows = db.query(SalesTask).filter(SalesTask.tenant_id == ctx.tenant_id).order_by(SalesTask.created_at.desc()).all()
    return {
        "items": [
            {
                "id": r.id,
                "lead_id": r.lead_id,
                "title": r.title,
                "description": r.description,
                "assignee_type": r.assignee_type,
                "assignee_id": r.assignee_id,
                "status": r.status,
                "priority": r.priority,
                "due_at": r.due_at.isoformat() if r.due_at else None,
                "created_at": r.created_at.isoformat() if r.created_at else None,
            }
            for r in rows
        ]
    }


@router.get("/reports")
def list_reports(ctx: AuthContext = Depends(get_auth_context), db: Session = Depends(get_tenant_db)):
    rows = db.query(SalesReport).filter(SalesReport.tenant_id == ctx.tenant_id).order_by(SalesReport.created_at.desc()).all()
    return {
        "items": [
            {
                "id": r.id,
                "report_period": r.report_period,
                "period_start": r.period_start.isoformat(),
                "period_end": r.period_end.isoformat(),
                "actual_metrics": r.actual_metrics,
                "mock_metrics": r.mock_metrics,
                "estimated_metrics": r.estimated_metrics,
                "unavailable_metrics": r.unavailable_metrics,
                "created_at": r.created_at.isoformat(),
            }
            for r in rows
        ]
    }
