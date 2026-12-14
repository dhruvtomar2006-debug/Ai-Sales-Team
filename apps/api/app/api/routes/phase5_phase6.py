"""Phase 5 (Deliverability, Sequences, Webhooks, Human Takeover) & Phase 6 (Voice, Transcripts, Calendar) APIs."""

from fastapi import APIRouter, Body, Depends, Header, HTTPException, Request
from sqlalchemy.orm import Session

from app.core.dependencies import (
    AuthContext,
    get_auth_context,
    get_tenant_db,
    require_manager_or_owner,
    require_operator,
)
from app.core.rate_limit import rate_limit_workflow
from app.models import CallRecord, EmailSequence
from app.providers.lead_sources import load_tenant_provider_config
from app.schemas.phase5_phase6 import (
    CallTranscriptAnalyzeRequest,
    DeliverabilityCheckRequest,
    EmailSendLiveOrMockRequest,
    EmailSequenceCreateRequest,
    HumanTakeoverRequest,
    MeetingBookRequest,
    OutboundCallRequest,
)
from app.services.email_deliverability import (
    check_domain_deliverability,
    create_email_sequence,
    process_email_webhook,
    send_email_via_configured_provider,
    toggle_thread_human_takeover,
    verify_webhook_hmac,
)
from app.services.lead_lock import LeadLockConflictError
from app.services.mock_execution import MeetingConflictError
from app.services.voice_and_calendar import (
    analyze_call_transcript,
    book_google_or_mock_meeting,
    initiate_outbound_call,
)

router = APIRouter(tags=["phase5-phase6"])


@router.post("/email/deliverability/check", dependencies=[Depends(rate_limit_workflow)])
def check_deliverability_endpoint(
    payload: DeliverabilityCheckRequest,
    ctx: AuthContext = Depends(require_operator),
    db: Session = Depends(get_tenant_db),
):
    """Check secondary domain separation, SPF/DKIM/DMARC readiness, and warm-up cap."""
    try:
        return check_domain_deliverability(
            db=db,
            tenant_id=ctx.tenant_id,
            sending_domain=payload.sending_domain,
            warmup_day=payload.warmup_day,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/emails/{email_id}/send", dependencies=[Depends(rate_limit_workflow)])
def send_email_live_or_mock_endpoint(
    email_id: str,
    payload: EmailSendLiveOrMockRequest = Body(default_factory=EmailSendLiveOrMockRequest),
    ctx: AuthContext = Depends(require_operator),
    db: Session = Depends(get_tenant_db),
):
    """Send approved email via configured live SMTP/API provider or explicit mock adapter."""
    try:
        return send_email_via_configured_provider(
            db=db,
            tenant_id=ctx.tenant_id,
            email_id=email_id,
            use_mock=payload.use_mock,
            warmup_day=payload.warmup_day,
            idempotency_key=payload.idempotency_key,
        )
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    except LeadLockConflictError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except RuntimeError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc


@router.post("/email/sequences", status_code=201, dependencies=[Depends(rate_limit_workflow)])
def create_sequence_endpoint(
    payload: EmailSequenceCreateRequest,
    ctx: AuthContext = Depends(require_manager_or_owner),
    db: Session = Depends(get_tenant_db),
):
    try:
        seq = create_email_sequence(
            db=db,
            tenant_id=ctx.tenant_id,
            campaign_id=payload.campaign_id,
            name=payload.name,
            steps=payload.steps,
            user_id=ctx.user.id,
        )
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    return {"id": seq.id, "campaign_id": seq.campaign_id, "name": seq.name, "steps_count": len(seq.steps_json), "is_active": seq.is_active}


@router.get("/email/sequences")
def list_sequences_endpoint(
    ctx: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_tenant_db),
):
    rows = db.query(EmailSequence).filter(EmailSequence.tenant_id == ctx.tenant_id).order_by(EmailSequence.created_at.desc()).all()
    return {
        "items": [
            {"id": s.id, "campaign_id": s.campaign_id, "name": s.name, "steps": s.steps_json, "is_active": s.is_active}
            for s in rows
        ]
    }


@router.post("/threads/{thread_id}/takeover", dependencies=[Depends(rate_limit_workflow)])
def thread_human_takeover_endpoint(
    thread_id: str,
    payload: HumanTakeoverRequest,
    ctx: AuthContext = Depends(require_operator),
    db: Session = Depends(get_tenant_db),
):
    """Pause or resume automated follow-ups on a conversation thread via human takeover."""
    try:
        return toggle_thread_human_takeover(
            db=db,
            tenant_id=ctx.tenant_id,
            thread_id=thread_id,
            enabled=payload.enabled,
            user_id=ctx.user.id,
        )
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.post("/webhooks/email/{provider_key}", dependencies=[Depends(rate_limit_workflow)])
async def email_webhook_endpoint(
    provider_key: str,
    request: Request,
    x_webhook_signature: str = Header(default=""),
    ctx: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_tenant_db),
):
    """Receive HMAC-signed, replay-protected reply, bounce, and complaint email webhooks."""
    raw_body = await request.body()
    payload = await request.json()
    _enabled, _paid, cfg = load_tenant_provider_config(db, ctx.tenant_id, provider_key)
    secret = str(cfg.get("webhook_secret") or "").strip()
    if not secret:
        raise HTTPException(status_code=403, detail="Webhook secret is not configured for this provider (fail closed).")
    if not verify_webhook_hmac(raw_body, x_webhook_signature, secret):
        raise HTTPException(status_code=401, detail="Invalid webhook HMAC signature.")

    external_event_id = str(payload.get("event_id") or "")
    event_type = str(payload.get("event_type") or "")
    if not external_event_id or event_type not in {"reply", "bounce", "complaint"}:
        raise HTTPException(status_code=400, detail="event_id and valid event_type (reply|bounce|complaint) are required.")

    try:
        return process_email_webhook(
            db=db,
            tenant_id=ctx.tenant_id,
            provider_key=provider_key,
            external_event_id=external_event_id,
            event_type=event_type,
            payload=payload,
            signature_verified=True,
        )
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc


@router.post("/calls/outbound", status_code=201, dependencies=[Depends(rate_limit_workflow)])
def outbound_call_endpoint(
    payload: OutboundCallRequest,
    ctx: AuthContext = Depends(require_operator),
    db: Session = Depends(get_tenant_db),
):
    """Initiate outbound voice SDR call after consent, calling window, and phone verification checks."""
    try:
        return initiate_outbound_call(
            db=db,
            tenant_id=ctx.tenant_id,
            lead_id=payload.lead_id,
            use_mock=payload.use_mock,
            recording_consent_verified=payload.recording_consent_verified,
            country_code=payload.country_code,
            recipient_timezone=payload.recipient_timezone,
            actor_user_id=ctx.user.id,
        )
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    except LeadLockConflictError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/calls/{call_id}/analyze", dependencies=[Depends(rate_limit_workflow)])
def analyze_call_endpoint(
    call_id: str,
    payload: CallTranscriptAnalyzeRequest,
    ctx: AuthContext = Depends(require_operator),
    db: Session = Depends(get_tenant_db),
):
    """Analyze call transcript across English/Hindi/Hinglish, enforce DNC suppression, and redact sensitive PCI."""
    try:
        return analyze_call_transcript(
            db=db,
            tenant_id=ctx.tenant_id,
            call_id=call_id,
            transcript_text=payload.transcript_text,
            recording_consent_verified=payload.recording_consent_verified,
            actor_user_id=ctx.user.id,
        )
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.get("/calls/{call_id}")
def get_call_detail(
    call_id: str,
    ctx: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_tenant_db),
):
    row = db.query(CallRecord).filter(CallRecord.id == call_id, CallRecord.tenant_id == ctx.tenant_id).first()
    if row is None:
        raise HTTPException(status_code=404, detail="Call record not found.")
    return {
        "id": row.id,
        "lead_id": row.lead_id,
        "contact_id": row.contact_id,
        "direction": row.direction,
        "status": row.status,
        "provider_name": row.provider_name,
        "provider_call_sid": row.provider_call_sid,
        "recording_consent_verified": row.recording_consent_verified,
        "transcript_status": row.transcript_status,
        "transcript_text": row.transcript_text,
        "language_detected": row.language_detected,
        "analysis": row.analysis_json,
    }


@router.post("/meetings/book", status_code=201, dependencies=[Depends(rate_limit_workflow)])
def book_calendar_meeting_endpoint(
    payload: MeetingBookRequest,
    ctx: AuthContext = Depends(require_operator),
    db: Session = Depends(get_tenant_db),
):
    """Book a meeting via MockCalendarProvider or configured Google Calendar OAuth integration."""
    try:
        return book_google_or_mock_meeting(
            db=db,
            tenant_id=ctx.tenant_id,
            lead_id=payload.lead_id,
            title=payload.title,
            start_iso=payload.start_iso,
            end_iso=payload.end_iso,
            use_mock=payload.use_mock,
        )
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    except (MeetingConflictError, LeadLockConflictError) as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
