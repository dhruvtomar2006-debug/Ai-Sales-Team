"""Phase 2 vertical-slice API routes reusing Step 2 services, RBAC, RLS, and compliance gates."""

from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Body, Depends, File, Form, HTTPException, UploadFile
from sqlalchemy.orm import Session

from app.control.monitoring import write_audit_log
from app.core.dependencies import AuthContext, get_auth_context, get_tenant_db, require_operator
from app.core.rate_limit import rate_limit_workflow
from app.models import (
    ApprovalRequest,
    Campaign,
    Company,
    Contact,
    ConversationThread,
    Deal,
    EmailMessage,
    Lead,
    LeadContact,
    LeadEvent,
    Meeting,
    SalesReport,
)
from app.schemas.phase2 import (
    CampaignQualifyRequest,
    EditDraftRequest,
    GenerateDraftRequest,
    LeadQualifyRequest,
    MockBookMeetingRequest,
    MockEmailSendRequest,
    SimulateReplyRequest,
)
from app.services.csv_importer import CSVValidationError, MAX_CSV_BYTES, import_leads_from_csv
from app.services.draft_service import DraftSafetyError, edit_email_draft, generate_personalized_email_draft
from app.services.lead_lock import LeadLockConflictError
from app.services.lead_qualification import score_and_qualify_lead
from app.services.mock_execution import (
    MeetingConflictError,
    book_mock_meeting,
    execute_mock_email_send,
    generate_daily_sales_report,
    process_simulated_reply,
)

router = APIRouter(tags=["phase2-workflow"])


@router.post("/leads/import-csv", status_code=201, dependencies=[Depends(rate_limit_workflow)])
async def import_leads_csv_endpoint(
    file: UploadFile = File(...),
    campaign_id: Optional[str] = Form(default=None),
    ctx: AuthContext = Depends(require_operator),
    db: Session = Depends(get_tenant_db),
):
    """Validate and idempotently import candidate business leads from a UTF-8 CSV upload."""
    file_name = (file.filename or "leads.csv").strip()
    if "." in file_name and not file_name.lower().endswith(".csv"):
        raise HTTPException(status_code=400, detail="Only .csv uploads are supported.")

    if campaign_id:
        campaign = (
            db.query(Campaign)
            .filter(Campaign.id == campaign_id, Campaign.tenant_id == ctx.tenant_id)
            .first()
        )
        if campaign is None:
            raise HTTPException(status_code=404, detail="Target campaign not found.")

    raw_bytes = await file.read(MAX_CSV_BYTES + 1)
    if len(raw_bytes) > MAX_CSV_BYTES:
        raise HTTPException(
            status_code=413,
            detail=f"CSV file exceeds maximum allowed size ({MAX_CSV_BYTES} bytes).",
        )

    try:
        summary = import_leads_from_csv(
            db=db,
            tenant_id=ctx.tenant_id,
            file_name=file_name,
            raw_bytes=raw_bytes,
            campaign_id=campaign_id,
            actor_user_id=ctx.user.id,
        )
    except CSVValidationError as exc:
        msg = str(exc)
        status_code = 413 if "exceeds maximum allowed size" in msg else 400
        raise HTTPException(status_code=status_code, detail=msg) from exc

    return {
        "file_name": summary.file_name,
        "total_rows": summary.total_rows,
        "created_leads": summary.created_leads,
        "deduplicated_rows": summary.deduplicated_rows,
        "lead_ids": summary.lead_ids,
        "is_mock": False,
    }


@router.post("/leads/{lead_id}/qualify", dependencies=[Depends(rate_limit_workflow)])
def qualify_single_lead(
    lead_id: str,
    payload: Optional[LeadQualifyRequest] = Body(default=None),
    ctx: AuthContext = Depends(require_operator),
    db: Session = Depends(get_tenant_db),
):
    """Score and qualify a single tenant lead strictly on verified attributes."""
    req = payload or LeadQualifyRequest()
    try:
        res = score_and_qualify_lead(
            db=db,
            tenant_id=ctx.tenant_id,
            lead_id=lead_id,
            min_score=req.min_score,
            target_industries=req.target_industries,
            target_roles=req.target_roles,
            target_countries=req.target_countries,
        )
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc

    write_audit_log(
        db,
        ctx.tenant_id,
        "user",
        ctx.user.id,
        "lead_qualification_executed",
        "lead",
        lead_id,
        {"score": res.score, "qualified": res.qualified, "status": res.status},
    )
    return {
        "lead_id": res.lead_id,
        "score": res.score,
        "qualified": res.qualified,
        "status": res.status,
        "breakdown": res.breakdown,
    }


@router.post("/campaigns/{campaign_id}/qualify", dependencies=[Depends(rate_limit_workflow)])
def qualify_campaign_leads(
    campaign_id: str,
    payload: Optional[CampaignQualifyRequest] = Body(default=None),
    ctx: AuthContext = Depends(require_operator),
    db: Session = Depends(get_tenant_db),
):
    """Score and qualify leads belonging to a tenant campaign (or specified lead_ids inside the tenant)."""
    campaign = (
        db.query(Campaign)
        .filter(Campaign.id == campaign_id, Campaign.tenant_id == ctx.tenant_id)
        .first()
    )
    if campaign is None:
        raise HTTPException(status_code=404, detail="Campaign not found.")

    req = payload or CampaignQualifyRequest()
    if req.lead_ids:
        leads = (
            db.query(Lead)
            .filter(Lead.tenant_id == ctx.tenant_id, Lead.id.in_(req.lead_ids))
            .order_by(Lead.created_at.asc())
            .all()
        )
        found_ids = {ld.id for ld in leads}
        missing = [lid for lid in req.lead_ids if lid not in found_ids]
        if missing:
            raise HTTPException(status_code=404, detail=f"Lead(s) not found in tenant: {', '.join(missing)}")
    else:
        leads = (
            db.query(Lead)
            .filter(Lead.tenant_id == ctx.tenant_id, Lead.campaign_id == campaign_id)
            .order_by(Lead.created_at.asc())
            .all()
        )

    if not leads:
        raise HTTPException(status_code=400, detail="No leads associated with this campaign to qualify.")

    results: List[Dict[str, Any]] = []
    qualified_count = 0
    for lead in leads:
        q = score_and_qualify_lead(
            db=db,
            tenant_id=ctx.tenant_id,
            lead_id=lead.id,
            min_score=req.min_score,
            target_industries=req.target_industries,
            target_roles=req.target_roles,
            target_countries=req.target_countries,
        )
        if q.qualified:
            qualified_count += 1
        results.append(
            {
                "lead_id": q.lead_id,
                "score": q.score,
                "qualified": q.qualified,
                "status": q.status,
                "breakdown": q.breakdown,
            }
        )

    write_audit_log(
        db,
        ctx.tenant_id,
        "user",
        ctx.user.id,
        "campaign_qualification_executed",
        "campaign",
        campaign_id,
        {"total_evaluated": len(results), "qualified_count": qualified_count},
    )
    return {
        "campaign_id": campaign_id,
        "total_evaluated": len(results),
        "qualified_count": qualified_count,
        "results": results,
    }


@router.post("/leads/{lead_id}/drafts", status_code=201, dependencies=[Depends(rate_limit_workflow)])
def create_personalized_draft(
    lead_id: str,
    payload: Optional[GenerateDraftRequest] = Body(default=None),
    ctx: AuthContext = Depends(require_operator),
    db: Session = Depends(get_tenant_db),
):
    """Generate a Company-Brain-grounded MOCK outreach email draft and queue human approval."""
    req = payload or GenerateDraftRequest()
    if req.campaign_id:
        campaign = (
            db.query(Campaign)
            .filter(Campaign.id == req.campaign_id, Campaign.tenant_id == ctx.tenant_id)
            .first()
        )
        if campaign is None:
            raise HTTPException(status_code=404, detail="Campaign not found.")

    try:
        res = generate_personalized_email_draft(
            db=db,
            tenant_id=ctx.tenant_id,
            lead_id=lead_id,
            campaign_id=req.campaign_id,
        )
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except DraftSafetyError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    write_audit_log(
        db,
        ctx.tenant_id,
        "user",
        ctx.user.id,
        "email_draft_generated",
        "email_message",
        res.email_id,
        {"lead_id": lead_id, "draft_version": res.draft_version, "is_mock": res.is_mock},
    )
    return {
        "email_id": res.email_id,
        "thread_id": res.thread_id,
        "approval_request_id": res.approval_request_id,
        "draft_version": res.draft_version,
        "content_sha256": res.content_sha256,
        "brain_citations": res.brain_citations,
        "brain_gaps": res.brain_gaps,
        "is_mock": res.is_mock,
    }


@router.patch("/emails/{email_id}", dependencies=[Depends(rate_limit_workflow)])
def edit_draft_endpoint(
    email_id: str,
    payload: EditDraftRequest,
    ctx: AuthContext = Depends(require_operator),
    db: Session = Depends(get_tenant_db),
):
    """Edit an email draft, automatically invalidating any prior approval and queuing fresh approval."""
    try:
        return edit_email_draft(
            db=db,
            tenant_id=ctx.tenant_id,
            email_id=email_id,
            new_subject=payload.subject,
            new_body_text=payload.body_text,
            editor_user_id=ctx.user.id,
        )
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except DraftSafetyError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("/emails/{email_id}")
def get_email_detail(
    email_id: str,
    ctx: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_tenant_db),
):
    """Fetch one email draft/message scoped strictly to the active tenant."""
    msg = (
        db.query(EmailMessage)
        .filter(EmailMessage.id == email_id, EmailMessage.tenant_id == ctx.tenant_id)
        .first()
    )
    if msg is None:
        raise HTTPException(status_code=404, detail="Email message not found.")
    return {
        "id": msg.id,
        "lead_id": msg.lead_id,
        "thread_id": msg.thread_id,
        "campaign_id": msg.campaign_id,
        "contact_id": msg.contact_id,
        "direction": msg.direction,
        "subject": msg.subject,
        "body_text": msg.body_text,
        "status": msg.status,
        "is_mock": msg.is_mock,
        "draft_version": msg.draft_version,
        "approved_draft_version": msg.approved_draft_version,
        "content_sha256": msg.content_sha256,
        "reply_classification": msg.reply_classification,
        "provider_name": msg.provider_name,
        "provider_message_id": msg.provider_message_id,
        "sent_at": msg.sent_at.isoformat() if msg.sent_at else None,
        "created_at": msg.created_at.isoformat(),
    }


@router.post("/emails/{email_id}/mock-send", dependencies=[Depends(rate_limit_workflow)])
def mock_send_email_endpoint(
    email_id: str,
    payload: Optional[MockEmailSendRequest] = Body(default=None),
    ctx: AuthContext = Depends(require_operator),
    db: Session = Depends(get_tenant_db),
):
    """Execute a MOCK email send strictly after approval integrity, atomic lock, and compliance gate checks."""
    req = payload or MockEmailSendRequest()
    try:
        result = execute_mock_email_send(
            db=db,
            tenant_id=ctx.tenant_id,
            email_id=email_id,
            idempotency_key=req.idempotency_key,
        )
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    except LeadLockConflictError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    if not result.get("idempotent_replay"):
        write_audit_log(
            db,
            ctx.tenant_id,
            "user",
            ctx.user.id,
            "mock_email_send_executed",
            "email_message",
            email_id,
            {"provider_message_id": result.get("provider_message_id"), "is_mock": True},
        )
    return result


@router.post("/threads/{thread_id}/simulate-reply", dependencies=[Depends(rate_limit_workflow)])
def simulate_reply_endpoint(
    thread_id: str,
    payload: SimulateReplyRequest,
    ctx: AuthContext = Depends(require_operator),
    db: Session = Depends(get_tenant_db),
):
    """Simulate an inbound prospect reply and classify it under untrusted-content & opt-out safeguards."""
    try:
        res = process_simulated_reply(
            db=db,
            tenant_id=ctx.tenant_id,
            thread_id=thread_id,
            reply_text=payload.reply_text,
        )
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    write_audit_log(
        db,
        ctx.tenant_id,
        "user",
        ctx.user.id,
        "simulated_reply_processed",
        "conversation_thread",
        thread_id,
        {
            "category": res.get("category"),
            "injection_detected": res.get("injection_detected"),
            "suppressed_added": res.get("suppressed_added"),
            "is_mock": True,
        },
    )
    return res


@router.post("/meetings/mock-book", status_code=201, dependencies=[Depends(rate_limit_workflow)])
def mock_book_meeting_endpoint(
    payload: MockBookMeetingRequest,
    ctx: AuthContext = Depends(require_operator),
    db: Session = Depends(get_tenant_db),
):
    """Book a MOCK discovery meeting and advance deal/CRM state with double-booking prevention."""
    try:
        res = book_mock_meeting(
            db=db,
            tenant_id=ctx.tenant_id,
            lead_id=payload.lead_id,
            title=payload.title,
            start_iso=payload.start_iso,
            end_iso=payload.end_iso,
        )
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except (MeetingConflictError, LeadLockConflictError) as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    write_audit_log(
        db,
        ctx.tenant_id,
        "user",
        ctx.user.id,
        "mock_meeting_booked",
        "meeting",
        res["meeting_id"],
        {"lead_id": payload.lead_id, "deal_id": res["deal_id"], "is_mock": True},
    )
    return res


@router.get("/meetings/{meeting_id}")
def get_meeting_detail(
    meeting_id: str,
    ctx: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_tenant_db),
):
    """Fetch a single meeting strictly scoped to the active tenant."""
    m = db.query(Meeting).filter(Meeting.id == meeting_id, Meeting.tenant_id == ctx.tenant_id).first()
    if m is None:
        raise HTTPException(status_code=404, detail="Meeting not found.")
    return {
        "id": m.id,
        "lead_id": m.lead_id,
        "contact_id": m.contact_id,
        "title": m.title,
        "scheduled_start": m.scheduled_start.isoformat(),
        "scheduled_end": m.scheduled_end.isoformat(),
        "status": m.status,
        "is_mock": m.is_mock,
        "calendar_slot_key": m.calendar_slot_key,
        "provider_name": m.provider_name,
        "provider_event_id": m.provider_event_id,
        "notes": m.notes,
    }


@router.get("/deals/{deal_id}")
def get_deal_detail(
    deal_id: str,
    ctx: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_tenant_db),
):
    """Fetch a single deal strictly scoped to the active tenant."""
    d = db.query(Deal).filter(Deal.id == deal_id, Deal.tenant_id == ctx.tenant_id).first()
    if d is None:
        raise HTTPException(status_code=404, detail="Deal not found.")
    return {
        "id": d.id,
        "lead_id": d.lead_id,
        "company_id": d.company_id,
        "title": d.title,
        "stage": d.stage,
        "value_usd": d.value_usd,
        "outcome": d.outcome,
        "is_mock": d.is_mock,
        "created_at": d.created_at.isoformat(),
    }


@router.post("/reports/daily/generate", status_code=201, dependencies=[Depends(rate_limit_workflow)])
def generate_daily_report_endpoint(
    ctx: AuthContext = Depends(require_operator),
    db: Session = Depends(get_tenant_db),
):
    """Generate and persist a daily sales report separating real vs MOCK metrics."""
    report = generate_daily_sales_report(db=db, tenant_id=ctx.tenant_id)
    return {
        "id": report.id,
        "report_period": report.report_period,
        "period_start": report.period_start.isoformat(),
        "period_end": report.period_end.isoformat(),
        "actual_metrics": report.actual_metrics,
        "mock_metrics": report.mock_metrics,
        "estimated_metrics": report.estimated_metrics,
        "unavailable_metrics": report.unavailable_metrics,
        "created_at": report.created_at.isoformat(),
    }


@router.get("/reports/{report_id}")
def get_report_detail(
    report_id: str,
    ctx: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_tenant_db),
):
    """Fetch a single sales report strictly scoped to the active tenant."""
    r = db.query(SalesReport).filter(SalesReport.id == report_id, SalesReport.tenant_id == ctx.tenant_id).first()
    if r is None:
        raise HTTPException(status_code=404, detail="Sales report not found.")
    return {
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


@router.get("/leads/{lead_id}/timeline")
def get_lead_timeline(
    lead_id: str,
    ctx: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_tenant_db),
):
    """Return complete tenant-isolated CRM details and chronological activity timeline for one lead."""
    lead = db.query(Lead).filter(Lead.id == lead_id, Lead.tenant_id == ctx.tenant_id).first()
    if lead is None:
        raise HTTPException(status_code=404, detail="Lead not found.")

    company = (
        db.query(Company).filter(Company.id == lead.company_id, Company.tenant_id == ctx.tenant_id).first()
        if lead.company_id
        else None
    )
    links = (
        db.query(LeadContact)
        .filter(LeadContact.tenant_id == ctx.tenant_id, LeadContact.lead_id == lead.id)
        .order_by(LeadContact.is_primary.desc())
        .all()
    )
    contact_ids = [lk.contact_id for lk in links]
    contacts = (
        db.query(Contact).filter(Contact.tenant_id == ctx.tenant_id, Contact.id.in_(contact_ids)).all()
        if contact_ids
        else []
    )
    events = (
        db.query(LeadEvent)
        .filter(LeadEvent.tenant_id == ctx.tenant_id, LeadEvent.lead_id == lead.id)
        .order_by(LeadEvent.created_at.asc())
        .all()
    )
    emails = (
        db.query(EmailMessage)
        .filter(EmailMessage.tenant_id == ctx.tenant_id, EmailMessage.lead_id == lead.id)
        .order_by(EmailMessage.created_at.asc())
        .all()
    )
    threads = (
        db.query(ConversationThread)
        .filter(ConversationThread.tenant_id == ctx.tenant_id, ConversationThread.lead_id == lead.id)
        .order_by(ConversationThread.created_at.asc())
        .all()
    )
    meetings = (
        db.query(Meeting)
        .filter(Meeting.tenant_id == ctx.tenant_id, Meeting.lead_id == lead.id)
        .order_by(Meeting.created_at.asc())
        .all()
    )
    deals = (
        db.query(Deal)
        .filter(Deal.tenant_id == ctx.tenant_id, Deal.lead_id == lead.id)
        .order_by(Deal.created_at.asc())
        .all()
    )
    email_ids = [e.id for e in emails]
    approvals = (
        db.query(ApprovalRequest)
        .filter(
            ApprovalRequest.tenant_id == ctx.tenant_id,
            ApprovalRequest.resource_type == "email_message",
            ApprovalRequest.resource_id.in_(email_ids),
        )
        .order_by(ApprovalRequest.created_at.asc())
        .all()
        if email_ids
        else []
    )

    timeline: List[Dict[str, Any]] = []
    for ev in events:
        timeline.append(
            {
                "kind": "lead_event",
                "id": ev.id,
                "event_type": ev.event_type,
                "actor_type": ev.actor_type,
                "actor_id": ev.actor_id,
                "summary": ev.summary,
                "is_mock": bool((ev.metadata_json or {}).get("is_mock", False)),
                "metadata": ev.metadata_json,
                "timestamp": ev.created_at.isoformat(),
            }
        )
    for em in emails:
        timeline.append(
            {
                "kind": "email",
                "id": em.id,
                "direction": em.direction,
                "subject": em.subject,
                "status": em.status,
                "draft_version": em.draft_version,
                "approved_draft_version": em.approved_draft_version,
                "reply_classification": em.reply_classification,
                "is_mock": em.is_mock,
                "timestamp": (em.sent_at or em.created_at).isoformat(),
            }
        )
    for app in approvals:
        timeline.append(
            {
                "kind": "approval",
                "id": app.id,
                "action_type": app.action_type,
                "status": app.status,
                "summary": app.summary,
                "is_mock": bool((app.payload_json or {}).get("is_mock", False)),
                "timestamp": (app.decided_at or app.created_at).isoformat(),
            }
        )
    for mt in meetings:
        timeline.append(
            {
                "kind": "meeting",
                "id": mt.id,
                "title": mt.title,
                "status": mt.status,
                "scheduled_start": mt.scheduled_start.isoformat(),
                "scheduled_end": mt.scheduled_end.isoformat(),
                "is_mock": mt.is_mock,
                "timestamp": mt.created_at.isoformat(),
            }
        )
    for dl in deals:
        timeline.append(
            {
                "kind": "deal",
                "id": dl.id,
                "title": dl.title,
                "stage": dl.stage,
                "outcome": dl.outcome,
                "is_mock": dl.is_mock,
                "timestamp": dl.created_at.isoformat(),
            }
        )

    timeline.sort(key=lambda item: item["timestamp"])

    return {
        "lead": {
            "id": lead.id,
            "campaign_id": lead.campaign_id,
            "status": lead.status,
            "qualification_score": lead.qualification_score,
            "score_breakdown": lead.score_breakdown,
            "source_provider": lead.source_provider,
            "source_url": lead.source_url,
            "data_quality_status": lead.data_quality_status,
            "contact_lock_owner": lead.contact_lock_owner,
            "created_at": lead.created_at.isoformat(),
        },
        "company": (
            {
                "id": company.id,
                "name": company.name,
                "domain": company.domain,
                "industry": company.industry,
                "country": company.country,
                "data_quality_status": company.data_quality_status,
            }
            if company
            else None
        ),
        "contacts": [
            {
                "id": c.id,
                "full_name": c.full_name,
                "title": c.title,
                "email": c.email,
                "email_type": c.email_type,
                "email_verification_status": c.email_verification_status,
                "phone": c.phone,
            }
            for c in contacts
        ],
        "threads": [
            {
                "id": t.id,
                "channel": t.channel,
                "stage": t.stage,
                "last_classification": t.last_classification,
                "assigned_to_human": t.assigned_to_human,
            }
            for t in threads
        ],
        "emails": [
            {
                "id": e.id,
                "direction": e.direction,
                "subject": e.subject,
                "status": e.status,
                "draft_version": e.draft_version,
                "approved_draft_version": e.approved_draft_version,
                "reply_classification": e.reply_classification,
                "is_mock": e.is_mock,
            }
            for e in emails
        ],
        "approvals": [
            {
                "id": a.id,
                "resource_id": a.resource_id,
                "status": a.status,
                "summary": a.summary,
            }
            for a in approvals
        ],
        "meetings": [
            {
                "id": m.id,
                "title": m.title,
                "status": m.status,
                "scheduled_start": m.scheduled_start.isoformat(),
                "scheduled_end": m.scheduled_end.isoformat(),
                "is_mock": m.is_mock,
            }
            for m in meetings
        ],
        "deals": [
            {
                "id": d.id,
                "title": d.title,
                "stage": d.stage,
                "outcome": d.outcome,
                "is_mock": d.is_mock,
            }
            for d in deals
        ],
        "timeline": timeline,
    }
