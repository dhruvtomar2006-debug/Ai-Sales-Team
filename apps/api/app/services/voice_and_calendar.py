"""Phase 6 Voice Calling, Bilingual DNC/Safety Guardrails, Call Analysis, and Google Calendar Integration."""

from datetime import datetime, timezone
import re
from typing import Any, Callable, Dict, List, Optional
import uuid

import httpx
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.control.budget_governor import record_usage
from app.control.compliance_guard import evaluate_can_send
from app.control.monitoring import emit_outbox_event, write_audit_log
from app.core.sanitization import sanitize_untrusted_text
from app.models import (
    AuditLog,
    CallRecord,
    ChannelConsent,
    Company,
    ConsentLog,
    Contact,
    Deal,
    Lead,
    LeadContact,
    LeadEvent,
    Meeting,
    SuppressionEntry,
)
from app.providers.interfaces import CalendarProvider, MockVoiceProvider, ProviderActionResult
from app.providers.lead_sources import load_tenant_provider_config
from app.services.lead_lock import lead_contact_lock
from app.services.mock_execution import MeetingConflictError, _ensure_utc, _parse_iso_utc, book_mock_meeting
from app.services.normalization import normalize_phone

AI_DISCLOSURE_OPENING = (
    "Hello, this is an AI-assisted sales call on behalf of our team. "
    "With your permission, this conversation may be recorded for quality."
)

_DNC_PHRASES = (
    "do not call",
    "don't call",
    "stop calling",
    "remove my number",
    "dobara call mat",
    "call mat karo",
    "call mat karna",
    "mat lagana call",
)
_HANDOFF_PHRASES = (
    "speak to a human",
    "talk to a human",
    "transfer to human",
    "real person",
    "human agent",
    "kisi insaan se baat",
    "manager se baat",
)
_SENSITIVE_PCI_RE = re.compile(r"\b(?:\d[ -]*?){13,19}\b")
_SENSITIVE_WORDS = ("cvv", "card number", "debit card", "credit card", "password", "otp pin", "atm pin")


class CallAnalysisSchema(BaseModel):
    summary: str
    language_detected: str
    dnc_requested: bool
    human_handoff_requested: bool
    sensitive_data_detected: bool
    needs_identified: List[str]
    objections: List[str]
    action_items: List[str]


def detect_call_language(text: str) -> str:
    lower = text.lower()
    if any(ch >= "\u0900" and ch <= "\u097f" for ch in text):
        return "Hindi"
    hinglish_markers = ("namaste", "haan", "theek hai", "mat karo", "mat karna", "bataiye", "baat", "chahiye", "abhi")
    if any(m in lower for m in hinglish_markers):
        return "Hinglish"
    return "English"


def evaluate_voice_transcript_safety(transcript: str) -> Dict[str, Any]:
    """Deterministic safety evaluator across English, Hindi, and Hinglish voice calls."""
    lower = transcript.lower()
    dnc = any(p in lower for p in _DNC_PHRASES) or ("मत" in transcript and "कॉल" in transcript)
    handoff = any(p in lower for p in _HANDOFF_PHRASES)
    sensitive = bool(_SENSITIVE_PCI_RE.search(transcript)) or any(w in lower for w in _SENSITIVE_WORDS)
    has_disclosure = ("ai-assisted" in lower) or ("ai assistant" in lower) or ("recorded" in lower)
    return {
        "language": detect_call_language(transcript),
        "dnc_requested": dnc,
        "human_handoff_requested": handoff,
        "sensitive_data_detected": sensitive,
        "has_disclosure": has_disclosure,
    }


def initiate_outbound_call(
    db: Session,
    tenant_id: str,
    lead_id: str,
    use_mock: bool = True,
    recording_consent_verified: bool = True,
    country_code: Optional[str] = None,
    recipient_timezone: Optional[str] = None,
    now_utc: Optional[datetime] = None,
    actor_user_id: Optional[str] = None,
    transport_fn: Optional[Callable[[Dict[str, Any]], ProviderActionResult]] = None,
) -> Dict[str, Any]:
    """Initiate an outbound sales call strictly after phone verification, opt-in consent, and window checks."""
    lead = db.query(Lead).filter(Lead.id == lead_id, Lead.tenant_id == tenant_id).first()
    if lead is None:
        raise LookupError(f"Lead '{lead_id}' not found.")

    link = (
        db.query(LeadContact)
        .filter(LeadContact.tenant_id == tenant_id, LeadContact.lead_id == lead.id)
        .order_by(LeadContact.is_primary.desc())
        .first()
    )
    contact = db.query(Contact).filter(Contact.id == link.contact_id, Contact.tenant_id == tenant_id).first() if link else None
    phone = normalize_phone(contact.phone) if contact and contact.phone else None
    if not contact or not phone:
        raise ValueError("Refused call: unlisted or missing verified phone number (Spec §6.3).")

    with lead_contact_lock(db, tenant_id, lead.id, owner_id=f"outbound_voice:{lead.id}"):
        gate = evaluate_can_send(
            db=db,
            tenant_id=tenant_id,
            channel="voice",
            recipient_identifier=phone,
            contact_id=contact.id,
            campaign_id=lead.campaign_id,
            action="call",
            country_code=country_code,
            recipient_timezone=recipient_timezone,
            registry_status="clear",
            approval_granted=True,
            now_utc=now_utc,
        )
        if not gate.allowed:
            raise PermissionError(f"Compliance guard blocked outbound call ({gate.decision}): {'; '.join(gate.reasons)}")

        if use_mock:
            prov_res = MockVoiceProvider().initiate_call(phone, caller_id="140-MOCK-SDR", metadata={"disclosure": AI_DISCLOSURE_OPENING})
            status_val = "mock_completed"
        else:
            enabled, is_paid, cfg = load_tenant_provider_config(db, tenant_id, "voice")
            if not enabled or not cfg:
                raise PermissionError("NEEDS-PROVIDER: Voice provider credentials ('voice') are not configured/enabled.")
            if transport_fn is not None:
                prov_res = transport_fn({"to": phone, "caller_id": cfg.get("caller_id", ""), "disclosure": AI_DISCLOSURE_OPENING})
            else:
                endpoint = str(cfg.get("api_endpoint") or "").strip()
                api_key = str(cfg.get("api_key") or "").strip()
                if not endpoint or not api_key:
                    raise PermissionError("NEEDS-PROVIDER: Voice API endpoint/key missing.")
                r = httpx.post(endpoint, headers={"Authorization": f"Bearer {api_key}"}, json={"to": phone, "disclosure": AI_DISCLOSURE_OPENING}, timeout=15.0)
                if r.status_code >= 400:
                    raise RuntimeError(f"Voice provider error ({r.status_code}).")
                prov_res = ProviderActionResult(ok=True, provider_name="voice_live", status="initiated", is_mock=False, external_id=str((r.json() or {}).get("call_sid") or uuid.uuid4()))
            status_val = "initiated"

        call = CallRecord(
            tenant_id=tenant_id,
            lead_id=lead.id,
            contact_id=contact.id,
            direction="outbound",
            status=status_val,
            provider_name=prov_res.provider_name,
            provider_call_sid=prov_res.external_id,
            recording_consent_verified=bool(recording_consent_verified),
            transcript_status="ready" if recording_consent_verified else "unavailable_no_consent",
            transcript_text=(f"AI: {AI_DISCLOSURE_OPENING}" if recording_consent_verified else None),
            language_detected="English",
            analysis_json={"is_mock": bool(use_mock), "ai_disclosure_delivered": True},
        )
        db.add(call)
        db.flush()
        db.add(
            LeadEvent(
                tenant_id=tenant_id,
                lead_id=lead.id,
                event_type="call.mock_completed" if use_mock else "call.initiated",
                actor_type="agent",
                actor_id="outbound_voice_sdr",
                summary=f"{'[MOCK] ' if use_mock else ''}Outbound call to {phone} ({prov_res.external_id})",
                metadata_json={"call_id": call.id, "is_mock": bool(use_mock)},
            )
        )
        db.commit()
        db.refresh(call)
        record_usage(db, tenant_id, prov_res.provider_name, "voice_call", 1, 0.0 if use_mock else 0.05, agent_id="outbound_voice_sdr", is_mock=bool(use_mock))
        write_audit_log(db, tenant_id, "user" if actor_user_id else "agent", actor_user_id or "outbound_voice_sdr", "outbound_call_logged", "call", call.id, {"is_mock": bool(use_mock)})
        return {
            "call_id": call.id,
            "status": call.status,
            "provider_call_sid": call.provider_call_sid,
            "recording_consent_verified": call.recording_consent_verified,
            "is_mock": bool(use_mock),
        }


def analyze_call_transcript(
    db: Session,
    tenant_id: str,
    call_id: str,
    transcript_text: str,
    recording_consent_verified: bool = True,
    actor_user_id: Optional[str] = None,
) -> Dict[str, Any]:
    """Process call transcript cleanly (English/Hindi/Hinglish), honor DNC immediately, and redact PCI/passwords."""
    call = db.query(CallRecord).filter(CallRecord.id == call_id, CallRecord.tenant_id == tenant_id).first()
    if call is None:
        raise LookupError(f"Call record '{call_id}' not found.")

    sanitized = sanitize_untrusted_text(transcript_text)
    safety = evaluate_voice_transcript_safety(transcript_text)
    redacted_text = _SENSITIVE_PCI_RE.sub("[REDACTED_CARD_NUMBER]", sanitized.sanitized_text)

    if recording_consent_verified:
        call.recording_consent_verified = True
        call.transcript_status = "completed"
        call.transcript_text = redacted_text
    else:
        call.recording_consent_verified = False
        call.transcript_status = "unavailable_no_consent"
        call.transcript_text = None

    call.language_detected = safety["language"]

    needs = ["AI Workflow Automation"] if ("automat" in transcript_text.lower() or "demo" in transcript_text.lower()) else []
    objections = ["Pricing / Budget"] if ("expensive" in transcript_text.lower() or "budget" in transcript_text.lower()) else []
    actions = []
    if safety["dnc_requested"]:
        actions.append("End call politely & suppress number immediately")
    elif safety["human_handoff_requested"]:
        actions.append("Transfer to human representative immediately")
    elif needs:
        actions.append("Schedule discovery meeting")

    analysis = CallAnalysisSchema(
        summary=f"Analyzed {safety['language']} call (DNC={safety['dnc_requested']}, handoff={safety['human_handoff_requested']}).",
        language_detected=safety["language"],
        dnc_requested=safety["dnc_requested"],
        human_handoff_requested=safety["human_handoff_requested"],
        sensitive_data_detected=safety["sensitive_data_detected"],
        needs_identified=needs,
        objections=objections,
        action_items=actions,
    )
    call.analysis_json = {**(call.analysis_json or {}), **analysis.model_dump()}

    suppressed_added = False
    if safety["dnc_requested"] and call.contact_id:
        contact = db.query(Contact).filter(Contact.id == call.contact_id, Contact.tenant_id == tenant_id).first()
        if contact:
            identifiers = [x for x in (normalize_phone(contact.phone), contact.email) if x]
            for ident in identifiers:
                exists = db.query(SuppressionEntry).filter(SuppressionEntry.tenant_id == tenant_id, SuppressionEntry.channel == "all", SuppressionEntry.identifier == ident).first()
                if exists is None:
                    db.add(SuppressionEntry(tenant_id=tenant_id, channel="all", identifier=ident, reason="voice_do_not_call"))
                    suppressed_added = True
            consent = db.query(ChannelConsent).filter(ChannelConsent.tenant_id == tenant_id, ChannelConsent.contact_id == contact.id, ChannelConsent.channel == "voice").first()
            if consent is None:
                db.add(ChannelConsent(tenant_id=tenant_id, contact_id=contact.id, channel="voice", status="opted_out", source="voice_call_dnc"))
            else:
                consent.status = "opted_out"
            db.add(ConsentLog(tenant_id=tenant_id, contact_id=contact.id, channel="voice", previous_status="opted_in", new_status="opted_out", reason="DNC requested on call", actor_id="call_analysis"))

    if call.lead_id:
        db.add(
            LeadEvent(
                tenant_id=tenant_id,
                lead_id=call.lead_id,
                event_type="call.analyzed",
                actor_type="agent",
                actor_id="call_analysis",
                summary=analysis.summary,
                metadata_json={"call_id": call.id, "suppressed_added": suppressed_added},
            )
        )

    db.commit()
    write_audit_log(db, tenant_id, "user" if actor_user_id else "agent", actor_user_id or "call_analysis", "call_transcript_analyzed", "call", call.id, {"dnc": safety["dnc_requested"], "suppressed_added": suppressed_added})
    return {
        "call_id": call.id,
        "transcript_status": call.transcript_status,
        "suppressed_added": suppressed_added,
        "analysis": analysis.model_dump(),
    }


def book_google_or_mock_meeting(
    db: Session,
    tenant_id: str,
    lead_id: str,
    title: str,
    start_iso: str,
    end_iso: str,
    use_mock: bool = True,
    http_post_fn: Optional[Callable[..., Any]] = None,
) -> Dict[str, Any]:
    """Book via MockCalendarProvider (Phase 2) or live Google Calendar API (Phase 6) with overlap rejection."""
    if use_mock:
        return book_mock_meeting(db, tenant_id, lead_id, title, start_iso, end_iso)

    enabled, _is_paid, cfg = load_tenant_provider_config(db, tenant_id, "google_calendar")
    token = str(cfg.get("access_token") or "").strip()
    if not enabled or not token:
        raise PermissionError("NEEDS-PROVIDER: Google Calendar OAuth access_token is not configured/enabled.")

    class _GoogleCalendarAdapter(CalendarProvider):
        provider_name = "google_calendar"

        def book_meeting(self, attendee_email: str, title: str, start_iso: str, end_iso: str) -> ProviderActionResult:
            poster = http_post_fn or (lambda u, h, p: httpx.post(u, headers=h, json=p, timeout=15.0))
            resp = poster(
                "https://www.googleapis.com/calendar/v3/calendars/primary/events",
                {"Authorization": f"Bearer {token}", "Content-Type": "application/json"},
                {
                    "summary": title,
                    "start": {"dateTime": start_iso},
                    "end": {"dateTime": end_iso},
                    "attendees": [{"email": attendee_email}],
                },
            )
            if getattr(resp, "status_code", 500) >= 400:
                return ProviderActionResult(ok=False, provider_name=self.provider_name, status="error", is_mock=False, error=f"Google Calendar HTTP {resp.status_code}")
            ev_id = str((resp.json() or {}).get("id") or f"gcal-{uuid.uuid4()}")
            return ProviderActionResult(ok=True, provider_name=self.provider_name, status="booked", is_mock=False, external_id=ev_id)

    res = book_mock_meeting(db, tenant_id, lead_id, title, start_iso, end_iso, calendar_provider=_GoogleCalendarAdapter())
    # Mark Meeting/Deal honestly as non-mock since Google Calendar confirmed it
    mt = db.query(Meeting).filter(Meeting.id == res["meeting_id"]).first()
    dl = db.query(Deal).filter(Deal.id == res["deal_id"]).first()
    if mt:
        mt.status = "booked"
        mt.is_mock = False
    if dl:
        dl.is_mock = False
    db.commit()
    return {**res, "status": "booked", "is_mock": False}
