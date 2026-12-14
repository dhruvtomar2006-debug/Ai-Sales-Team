"""Phase 5 Email Deliverability Wizard, Warm-up Caps, Sequences, Bounce Auto-Pause, and Webhook Verification."""

import hashlib
import hmac
import json
import re
from datetime import datetime, timezone
from typing import Any, Callable, Dict, List, Optional

import httpx
from sqlalchemy.orm import Session

from app.control.budget_governor import check_budget_allowance, record_usage
from app.control.compliance_guard import evaluate_can_send
from app.control.monitoring import emit_outbox_event, write_audit_log
from app.models import (
    AuditLog,
    Campaign,
    ChannelConsent,
    CompanyProfile,
    ConsentLog,
    Contact,
    ConversationThread,
    EmailMessage,
    EmailSequence,
    Lead,
    LeadEvent,
    ScheduledAction,
    SuppressionEntry,
    TenantSetting,
    WebhookEvent,
)
from app.providers.interfaces import ProviderActionResult
from app.providers.lead_sources import load_tenant_provider_config
from app.services.lead_lock import lead_contact_lock
from app.services.mock_execution import process_simulated_reply
from app.services.normalization import compute_email_content_sha256, normalize_domain, normalize_email

BOUNCE_PAUSE_THRESHOLD_PCT = 3.0
COMPLAINT_PAUSE_THRESHOLD_PCT = 0.1
_PIXEL_RE = re.compile(r"<img[^>]+(width=['\"]?1|height=['\"]?1|track|open)[^>]*>", re.IGNORECASE)


def calculate_warmup_daily_cap(warmup_day: int) -> int:
    """Gradual inbox warm-up schedule (Spec v2 §6.2)."""
    day = max(1, int(warmup_day))
    if day <= 3:
        return 5
    if day <= 7:
        return 10
    if day <= 14:
        return 20
    if day <= 21:
        return 35
    return 50


def check_domain_deliverability(
    db: Session,
    tenant_id: str,
    sending_domain: str,
    warmup_day: int = 1,
    dns_txt_lookup_fn: Optional[Callable[[str], List[str]]] = None,
) -> Dict[str, Any]:
    """Validate secondary sending domain rule, SPF/DKIM/DMARC readiness, and daily warm-up cap."""
    norm_domain = normalize_domain(raw_domain=sending_domain)
    if not norm_domain:
        raise ValueError("Sending domain must be a valid domain name (e.g. outreach.company.com).")

    profile = db.query(CompanyProfile).filter(CompanyProfile.tenant_id == tenant_id).first()
    primary_domain = normalize_domain(website=profile.website) if profile and profile.website else None
    is_secondary_domain = (primary_domain is None) or (norm_domain != primary_domain)

    warnings: List[str] = []
    if not is_secondary_domain:
        warnings.append(
            f"Sending domain '{norm_domain}' matches main company domain '{primary_domain}'. Use a dedicated secondary domain or subdomain."
        )

    checks = {
        "spf": {"status": "needs_dns_verification", "expected": f"v=spf1 include:_spf.{norm_domain} ~all"},
        "dkim": {"status": "needs_dns_verification", "expected": f"google._domainkey.{norm_domain} TXT v=DKIM1; k=rsa; ..."},
        "dmarc": {"status": "needs_dns_verification", "expected": f"_dmarc.{norm_domain} TXT v=DMARC1; p=quarantine; rua=mailto:dmarc@{norm_domain}"},
    }

    if dns_txt_lookup_fn is not None:
        root_txt = " ".join(dns_txt_lookup_fn(norm_domain))
        dkim_txt = " ".join(dns_txt_lookup_fn(f"google._domainkey.{norm_domain}"))
        dmarc_txt = " ".join(dns_txt_lookup_fn(f"_dmarc.{norm_domain}"))
        checks["spf"]["status"] = "pass" if "v=spf1" in root_txt.lower() else "missing"
        checks["dkim"]["status"] = "pass" if "v=dkim1" in dkim_txt.lower() else "missing"
        checks["dmarc"]["status"] = "pass" if "v=dmarc1" in dmarc_txt.lower() else "missing"

    daily_cap = calculate_warmup_daily_cap(warmup_day)
    now = datetime.now(timezone.utc)
    day_start = now.replace(hour=0, minute=0, second=0, microsecond=0)
    sent_today = (
        db.query(EmailMessage)
        .filter(
            EmailMessage.tenant_id == tenant_id,
            EmailMessage.direction == "outbound",
            EmailMessage.status.in_(["sent", "mock_sent"]),
            EmailMessage.sent_at >= day_start,
        )
        .count()
    )
    all_dns_pass = all(c["status"] == "pass" for c in checks.values())
    ready = bool(is_secondary_domain and all_dns_pass)

    write_audit_log(
        db, tenant_id, "system", "deliverability_wizard", "domain_deliverability_checked",
        "email_domain", norm_domain, {"ready": ready, "is_secondary_domain": is_secondary_domain},
    )
    return {
        "sending_domain": norm_domain,
        "primary_domain": primary_domain,
        "is_secondary_domain": is_secondary_domain,
        "checks": checks,
        "warmup_day": max(1, warmup_day),
        "daily_cap": daily_cap,
        "sent_today": sent_today,
        "ready": ready,
        "warnings": warnings,
    }


def send_email_via_configured_provider(
    db: Session,
    tenant_id: str,
    email_id: str,
    use_mock: bool = False,
    warmup_day: int = 1,
    idempotency_key: Optional[str] = None,
    transport_fn: Optional[Callable[[Dict[str, Any]], ProviderActionResult]] = None,
) -> Dict[str, Any]:
    """Execute real (configured) or mock email send enforcing warm-up caps, no pixels, List-Unsubscribe & can_send."""
    if use_mock:
        from app.services.mock_execution import execute_mock_email_send
        return execute_mock_email_send(db=db, tenant_id=tenant_id, email_id=email_id, idempotency_key=idempotency_key)

    email_msg = db.query(EmailMessage).filter(EmailMessage.id == email_id, EmailMessage.tenant_id == tenant_id).first()
    if email_msg is None:
        raise LookupError(f"Email message '{email_id}' not found.")
    eff_key = idempotency_key or f"real-send:{email_msg.id}:v{email_msg.draft_version}"
    existing = db.query(EmailMessage).filter(EmailMessage.tenant_id == tenant_id, EmailMessage.idempotency_key == eff_key).first()
    if existing is not None and existing.status == "sent":
        return {
            "idempotent_replay": True,
            "email_id": existing.id,
            "status": existing.status,
            "provider_message_id": existing.provider_message_id,
            "is_mock": False,
        }

    actual_hash = compute_email_content_sha256(email_msg.subject, email_msg.body_text)
    if email_msg.approved_draft_version is None or email_msg.approved_draft_version != email_msg.draft_version:
        raise PermissionError("Email draft requires fresh human approval before live send.")
    if email_msg.content_sha256 != actual_hash:
        raise PermissionError("Email content digest mismatch; approval invalidated.")
    if _PIXEL_RE.search(email_msg.body_text):
        raise ValueError("Tracking pixels are prohibited by Spec §6.2 deliverability policy.")

    enabled, is_paid, cfg = load_tenant_provider_config(db, tenant_id, "email_smtp")
    if not enabled or not cfg:
        raise PermissionError("NEEDS-PROVIDER: Live email provider credentials ('email_smtp') are not configured/enabled.")

    cap = calculate_warmup_daily_cap(warmup_day)
    day_start = datetime.now(timezone.utc).replace(hour=0, minute=0, second=0, microsecond=0)
    sent_today = (
        db.query(EmailMessage)
        .filter(EmailMessage.tenant_id == tenant_id, EmailMessage.direction == "outbound", EmailMessage.status == "sent", EmailMessage.sent_at >= day_start)
        .count()
    )
    if sent_today >= cap:
        raise PermissionError(f"Warm-up daily inbox cap reached ({sent_today}/{cap}).")

    contact = db.query(Contact).filter(Contact.id == email_msg.contact_id, Contact.tenant_id == tenant_id).first() if email_msg.contact_id else None
    if contact is None or not contact.email:
        raise ValueError("Recipient email is missing.")
    if contact.email_verification_status in {"unknown", "invalid"}:
        raise PermissionError(f"Email address verification status '{contact.email_verification_status}' blocks live sending.")

    est_cost = float(cfg.get("cost_per_email_usd", 0.001)) if is_paid else 0.0
    budget = check_budget_allowance(db, tenant_id, estimated_additional_usd=est_cost)
    if not budget.allowed:
        raise PermissionError(budget.reason)

    def _run() -> Dict[str, Any]:
        gate = evaluate_can_send(
            db=db, tenant_id=tenant_id, channel="email", recipient_identifier=contact.email,
            contact_id=contact.id, campaign_id=email_msg.campaign_id, action="send",
            has_unsubscribe_mechanism=("unsubscribe" in email_msg.body_text.lower()),
            approval_granted=True, estimated_cost_usd=est_cost,
        )
        if not gate.allowed:
            raise PermissionError(f"Compliance guard denied live send ({gate.decision}): {'; '.join(gate.reasons)}")

        unsub_url = f"https://{cfg.get('sending_domain', 'unsubscribe.example.com')}/unsubscribe/{contact.id}"
        payload = {
            "to": contact.email,
            "from": cfg.get("from_email") or f"outreach@{cfg.get('sending_domain', 'example.com')}",
            "subject": email_msg.subject,
            "body_text": email_msg.body_text,
            "headers": {"List-Unsubscribe": f"<{unsub_url}>"},
        }
        if transport_fn is not None:
            res = transport_fn(payload)
        else:
            api_endpoint = str(cfg.get("api_endpoint") or "").strip()
            api_key = str(cfg.get("api_key") or "").strip()
            if not api_endpoint or not api_key:
                raise PermissionError("NEEDS-PROVIDER: Live email transport api_endpoint/api_key missing.")
            http_resp = httpx.post(
                api_endpoint,
                headers={"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"},
                json=payload,
                timeout=15.0,
            )
            if http_resp.status_code >= 400:
                raise RuntimeError(f"Live email provider failed ({http_resp.status_code}).")
            ext_id = str((http_resp.json() or {}).get("id") or f"live-{email_msg.id}")
            res = ProviderActionResult(ok=True, provider_name="email_smtp", status="accepted", is_mock=False, external_id=ext_id)

        if not res.ok:
            raise RuntimeError(res.error or "Email send failed.")

        email_msg.status = "sent"
        email_msg.is_mock = False
        email_msg.idempotency_key = eff_key
        email_msg.provider_name = res.provider_name
        email_msg.provider_message_id = res.external_id
        email_msg.sent_at = datetime.now(timezone.utc)
        db.commit()
        record_usage(db, tenant_id, res.provider_name, "live_email_send", 1, est_cost, agent_id="email_outreach", is_mock=False)
        emit_outbox_event(db, tenant_id, "email.sent", "email_message", email_msg.id, {"is_mock": False, "provider_message_id": res.external_id})
        return {
            "idempotent_replay": False,
            "email_id": email_msg.id,
            "status": "sent",
            "provider_message_id": res.external_id,
            "is_mock": False,
        }

    if email_msg.lead_id:
        with lead_contact_lock(db, tenant_id, email_msg.lead_id, owner_id=f"live_email:{email_msg.id}"):
            return _run()
    return _run()


def verify_webhook_hmac(raw_body: bytes, signature_header: str, secret: str) -> bool:
    """Verify HMAC-SHA256 webhook signature cleanly in constant time."""
    if not secret or not signature_header:
        return False
    expected = hmac.new(secret.encode("utf-8"), raw_body, hashlib.sha256).hexdigest()
    provided = signature_header.replace("sha256=", "").strip()
    return hmac.compare_digest(expected, provided)


def process_email_webhook(
    db: Session,
    tenant_id: str,
    provider_key: str,
    external_event_id: str,
    event_type: str,
    payload: Dict[str, Any],
    signature_verified: bool,
) -> Dict[str, Any]:
    """Process email reply/bounce/complaint webhooks with replay protection & bounce/complaint auto-pause."""
    if not signature_verified:
        raise PermissionError("Invalid or missing webhook signature.")

    existing = (
        db.query(WebhookEvent)
        .filter(
            WebhookEvent.tenant_id == tenant_id,
            WebhookEvent.provider_key == provider_key,
            WebhookEvent.external_event_id == external_event_id,
        )
        .first()
    )
    if existing is not None:
        return {"idempotent_replay": True, "event_id": existing.id, "event_type": event_type}

    evt = WebhookEvent(
        tenant_id=tenant_id,
        provider_key=provider_key,
        external_event_id=external_event_id,
        signature_verified=True,
        payload_json=payload,
        processed=True,
    )
    db.add(evt)
    db.flush()

    campaign_id = payload.get("campaign_id")
    recipient_email = normalize_email(payload.get("email"))
    auto_paused = False

    if event_type == "reply":
        thread_id = payload.get("thread_id")
        reply_text = str(payload.get("text") or "")
        if thread_id:
            db.commit()
            res = process_simulated_reply(db, tenant_id, str(thread_id), reply_text)
            return {"idempotent_replay": False, "event_id": evt.id, "event_type": "reply", "classification": res}

    elif event_type in {"bounce", "complaint"}:
        email_msg_id = payload.get("email_message_id")
        if email_msg_id:
            em = db.query(EmailMessage).filter(EmailMessage.id == email_msg_id, EmailMessage.tenant_id == tenant_id).first()
            if em:
                em.status = "bounced" if event_type == "bounce" else "complained"
                campaign_id = campaign_id or em.campaign_id

        if recipient_email:
            sup = (
                db.query(SuppressionEntry)
                .filter(SuppressionEntry.tenant_id == tenant_id, SuppressionEntry.channel == "all", SuppressionEntry.identifier == recipient_email)
                .first()
            )
            if sup is None:
                db.add(SuppressionEntry(tenant_id=tenant_id, channel="all", identifier=recipient_email, reason=f"webhook_{event_type}"))

        if campaign_id:
            camp_msgs = db.query(EmailMessage).filter(EmailMessage.tenant_id == tenant_id, EmailMessage.campaign_id == campaign_id, EmailMessage.direction == "outbound").all()
            total_attempted = max(1, sum(1 for m in camp_msgs if m.status in {"sent", "mock_sent", "bounced", "complained"}))
            bounced_cnt = sum(1 for m in camp_msgs if m.status == "bounced") + (1 if event_type == "bounce" and not email_msg_id else 0)
            complained_cnt = sum(1 for m in camp_msgs if m.status == "complained") + (1 if event_type == "complaint" and not email_msg_id else 0)
            bounce_rate = (bounced_cnt / total_attempted) * 100.0
            complaint_rate = (complained_cnt / total_attempted) * 100.0
            if bounce_rate > BOUNCE_PAUSE_THRESHOLD_PCT or complaint_rate > COMPLAINT_PAUSE_THRESHOLD_PCT:
                camp = db.query(Campaign).filter(Campaign.id == campaign_id, Campaign.tenant_id == tenant_id).first()
                if camp:
                    camp.status = "paused_deliverability_guard"
                    auto_paused = True
                    db.add(
                        AuditLog(
                            tenant_id=tenant_id,
                            actor_type="system",
                            actor_id="deliverability_guard",
                            action="campaign_auto_paused_threshold",
                            resource_type="campaign",
                            resource_id=camp.id,
                            details_json={"bounce_rate_pct": round(bounce_rate, 2), "complaint_rate_pct": round(complaint_rate, 2)},
                        )
                    )

    db.commit()
    return {
        "idempotent_replay": False,
        "event_id": evt.id,
        "event_type": event_type,
        "auto_paused_campaign": auto_paused,
    }


def create_email_sequence(
    db: Session,
    tenant_id: str,
    campaign_id: str,
    name: str,
    steps: List[Dict[str, Any]],
    user_id: str,
) -> EmailSequence:
    camp = db.query(Campaign).filter(Campaign.id == campaign_id, Campaign.tenant_id == tenant_id).first()
    if camp is None:
        raise LookupError("Campaign not found.")
    seq = EmailSequence(tenant_id=tenant_id, campaign_id=campaign_id, name=name.strip(), steps_json=steps, is_active=True)
    db.add(seq)
    db.commit()
    db.refresh(seq)
    write_audit_log(db, tenant_id, "user", user_id, "email_sequence_created", "email_sequence", seq.id, {"steps": len(steps)})
    return seq


def toggle_thread_human_takeover(
    db: Session,
    tenant_id: str,
    thread_id: str,
    enabled: bool,
    user_id: str,
) -> Dict[str, Any]:
    """Pause or resume automated follow-ups on a conversation thread via human takeover."""
    thread = db.query(ConversationThread).filter(ConversationThread.id == thread_id, ConversationThread.tenant_id == tenant_id).first()
    if thread is None:
        raise LookupError("ConversationThread not found.")
    thread.assigned_to_human = enabled
    cancelled = 0
    if enabled and thread.lead_id:
        for sched in db.query(ScheduledAction).filter(ScheduledAction.tenant_id == tenant_id, ScheduledAction.status == "scheduled").all():
            if (sched.payload_json or {}).get("lead_id") == thread.lead_id:
                sched.status = "cancelled_by_human_takeover"
                cancelled += 1
    db.commit()
    write_audit_log(db, tenant_id, "user", user_id, "thread_human_takeover", "conversation_thread", thread.id, {"enabled": enabled, "cancelled": cancelled})
    return {"thread_id": thread.id, "assigned_to_human": thread.assigned_to_human, "cancelled_scheduled": cancelled}
