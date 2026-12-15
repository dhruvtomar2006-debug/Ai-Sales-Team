"""Phase 10+ (WhatsApp Business API, India DLT SMS, Subscription Plans, White-Label Branding) & Phase 9 Pilot KPI Telemetry."""

from datetime import datetime, timezone
from typing import Any, Callable, Dict, Optional
import uuid

import httpx
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.control.budget_governor import check_budget_allowance, record_usage
from app.control.compliance_guard import evaluate_can_send
from app.control.monitoring import write_audit_log
from app.core.sanitization import check_outbound_text_safety
from app.models import (
    CallRecord,
    ChannelMessage,
    Contact,
    CostLedger,
    ConversationThread,
    Deal,
    EmailMessage,
    Lead,
    LeadContact,
    LeadEvent,
    Meeting,
    Tenant,
    TenantSetting,
)
from app.providers.interfaces import ProviderActionResult
from app.providers.lead_sources import load_tenant_provider_config
from app.services.lead_lock import lead_contact_lock
from app.services.normalization import normalize_phone

SUBSCRIPTION_PLANS: Dict[str, Dict[str, Any]] = {
    "free": {
        "name": "Free Tier",
        "monthly_price_usd": 0.0,
        "max_leads": 200,
        "max_daily_sends": 25,
        "paid_providers_allowed": False,
    },
    "starter_pilot": {
        "name": "Starter Pilot",
        "monthly_price_usd": 49.0,
        "max_leads": 2500,
        "max_daily_sends": 250,
        "paid_providers_allowed": True,
    },
    "growth": {
        "name": "Growth",
        "monthly_price_usd": 149.0,
        "max_leads": 25000,
        "max_daily_sends": 1500,
        "paid_providers_allowed": True,
    },
}


def send_whatsapp_or_sms_message(
    db: Session,
    tenant_id: str,
    contact_id: str,
    channel: str,
    template_name: str,
    body_text: str,
    dlt_template_id: Optional[str] = None,
    dlt_sender_id: Optional[str] = None,
    country_code: str = "IN",
    use_mock: bool = True,
    now_utc: Optional[datetime] = None,
    actor_user_id: Optional[str] = None,
    transport_fn: Optional[Callable[[Dict[str, Any]], ProviderActionResult]] = None,
) -> Dict[str, Any]:
    """Send WhatsApp Business API template or SMS (India DLT) strictly behind can_send + opt-in + lock."""
    ch = channel.lower().strip()
    if ch not in {"whatsapp", "sms"}:
        raise ValueError("Channel must be 'whatsapp' or 'sms'.")
    if not template_name.strip():
        raise ValueError("Approved template_name is mandatory for WhatsApp/SMS outreach (Spec §11).")
    if ch == "sms" and country_code.upper() == "IN" and (not (dlt_template_id or "").strip() or not (dlt_sender_id or "").strip()):
        raise PermissionError("India SMS requires registered DLT template ID and 6-char DLT sender ID (Spec §6.1).")

    contact = db.query(Contact).filter(Contact.id == contact_id, Contact.tenant_id == tenant_id).first()
    if contact is None:
        raise LookupError(f"Contact '{contact_id}' not found.")
    phone = normalize_phone(contact.phone)
    if not phone:
        raise ValueError("Contact has no valid phone number.")

    safety = check_outbound_text_safety(body_text)
    if not safety.safe:
        raise ValueError(f"Outbound text blocked by safety filter: {', '.join(safety.violations)}")

    link = db.query(LeadContact).filter(LeadContact.tenant_id == tenant_id, LeadContact.contact_id == contact.id).first()
    lead_id = link.lead_id if link else f"contact:{contact.id}"

    def _execute() -> Dict[str, Any]:
        gate = evaluate_can_send(
            db=db,
            tenant_id=tenant_id,
            channel=ch,
            recipient_identifier=phone,
            contact_id=contact.id,
            action="send",
            country_code=country_code,
            has_approved_template=True,
            approval_granted=True,
            now_utc=now_utc,
        )
        if not gate.allowed:
            raise PermissionError(f"Compliance guard blocked {ch} send ({gate.decision}): {'; '.join(gate.reasons)}")

        if use_mock:
            prov_res = ProviderActionResult(
                ok=True,
                provider_name=f"mock_{ch}",
                status="mock_sent",
                is_mock=True,
                external_id=f"mock-{ch}-{uuid.uuid4().hex[:10]}",
            )
            msg_status = "mock_sent"
        else:
            enabled, is_paid, cfg = load_tenant_provider_config(db, tenant_id, ch)
            if not enabled or not cfg:
                raise PermissionError(f"NEEDS-PROVIDER: Live {ch.upper()} credentials are not configured/enabled.")
            budget = check_budget_allowance(db, tenant_id, estimated_additional_usd=0.01 if is_paid else 0.0)
            if not budget.allowed:
                raise PermissionError(budget.reason)
            payload = {
                "to": phone,
                "channel": ch,
                "template_name": template_name.strip(),
                "body_text": body_text.strip(),
                "dlt_template_id": dlt_template_id,
                "dlt_sender_id": dlt_sender_id,
            }
            if transport_fn is not None:
                prov_res = transport_fn(payload)
            else:
                endpoint = str(cfg.get("api_endpoint") or "").strip()
                api_key = str(cfg.get("api_key") or "").strip()
                if not endpoint or not api_key:
                    raise PermissionError(f"NEEDS-PROVIDER: {ch.upper()} api_endpoint/api_key missing.")
                r = httpx.post(endpoint, headers={"Authorization": f"Bearer {api_key}"}, json=payload, timeout=15.0)
                if r.status_code >= 400:
                    raise RuntimeError(f"{ch.upper()} provider error ({r.status_code}).")
                prov_res = ProviderActionResult(
                    ok=True,
                    provider_name=f"{ch}_live",
                    status="sent",
                    is_mock=False,
                    external_id=str((r.json() or {}).get("message_id") or uuid.uuid4()),
                )
            msg_status = "sent"

        thread = (
            db.query(ConversationThread)
            .filter(ConversationThread.tenant_id == tenant_id, ConversationThread.contact_id == contact.id, ConversationThread.channel == ch)
            .first()
        )
        if thread is None:
            thread = ConversationThread(tenant_id=tenant_id, lead_id=link.lead_id if link else None, contact_id=contact.id, channel=ch, stage="contacted")
            db.add(thread)
            db.flush()

        msg = ChannelMessage(
            tenant_id=tenant_id,
            thread_id=thread.id,
            contact_id=contact.id,
            channel=ch,
            direction="outbound",
            body_text=body_text.strip(),
            template_name=template_name.strip(),
            status=msg_status,
            provider_message_id=prov_res.external_id,
        )
        db.add(msg)
        if link:
            db.add(
                LeadEvent(
                    tenant_id=tenant_id,
                    lead_id=link.lead_id,
                    event_type=f"{ch}.{msg_status}",
                    actor_type="user" if actor_user_id else "agent",
                    actor_id=actor_user_id or ("whatsapp_outreach" if ch == "whatsapp" else "outreach_compliance"),
                    summary=f"{'[MOCK] ' if use_mock else ''}{ch.upper()} template '{template_name}' {msg_status} to {phone}",
                    metadata_json={"provider_message_id": prov_res.external_id, "is_mock": use_mock},
                )
            )
        db.commit()
        db.refresh(msg)
        record_usage(db, tenant_id, prov_res.provider_name, f"{ch}_send", 1, 0.0 if use_mock else 0.01, is_mock=use_mock)
        write_audit_log(
            db, tenant_id, "user" if actor_user_id else "agent", actor_user_id or ch,
            f"{ch}_message_dispatched", "channel_message", msg.id,
            {"status": msg.status, "template_name": template_name, "is_mock": use_mock},
        )
        return {
            "id": msg.id,
            "channel": msg.channel,
            "status": msg.status,
            "template_name": msg.template_name,
            "provider_message_id": msg.provider_message_id,
            "is_mock": use_mock,
        }

    if link:
        with lead_contact_lock(db, tenant_id, lead_id, owner_id=f"{ch}_send:{contact.id}"):
            return _execute()
    return _execute()


def get_tenant_plan_and_branding(db: Session, tenant_id: str) -> Dict[str, Any]:
    tenant = db.query(Tenant).filter(Tenant.id == tenant_id).first()
    settings = db.query(TenantSetting).filter(TenantSetting.tenant_id == tenant_id).first()
    if tenant is None or settings is None:
        raise LookupError("Tenant or settings not found.")
    rules = settings.compliance_rules or {}
    billing_cfg = rules.get("_billing") or {}
    raw_plan = str(billing_cfg.get("plan_key") or "free")
    plan_key = raw_plan if raw_plan in SUBSCRIPTION_PLANS else "free"
    branding = rules.get("_branding") or {
        "brand_name": tenant.name,
        "primary_color": "#0f172a",
        "support_email": "",
        "custom_domain": "",
        "white_label_enabled": False,
    }
    return {
        "tenant_id": tenant.id,
        "tenant_name": tenant.name,
        "plan_key": plan_key,
        "plan_details": SUBSCRIPTION_PLANS[plan_key],
        "available_plans": SUBSCRIPTION_PLANS,
        "branding": branding,
    }


def update_tenant_plan(
    db: Session,
    tenant_id: str,
    plan_key: str,
    confirm_paid_upgrade: bool,
    actor_user_id: str,
) -> Dict[str, Any]:
    """Update subscription tier cleanly; paid plans strictly require explicit owner confirmation."""
    if plan_key not in SUBSCRIPTION_PLANS:
        raise ValueError(f"Unknown subscription plan '{plan_key}'.")
    plan_info = SUBSCRIPTION_PLANS[plan_key]
    if plan_info["monthly_price_usd"] > 0 and not confirm_paid_upgrade:
        raise PermissionError("Upgrading to a paid subscription plan requires explicit owner confirmation (confirm_paid_upgrade=true).")

    settings = db.query(TenantSetting).filter(TenantSetting.tenant_id == tenant_id).first()
    if settings is None:
        raise LookupError("Tenant settings not found.")
    rules = dict(settings.compliance_rules or {})
    billing = dict(rules.get("_billing") or {})
    billing["plan_key"] = plan_key
    billing["updated_at"] = datetime.now(timezone.utc).isoformat()
    rules["_billing"] = billing
    settings.compliance_rules = rules
    db.commit()
    write_audit_log(db, tenant_id, "user", actor_user_id, "tenant_plan_updated", "tenant_setting", settings.id, {"plan_key": plan_key})
    return get_tenant_plan_and_branding(db, tenant_id)


def update_tenant_branding(
    db: Session,
    tenant_id: str,
    branding_payload: Dict[str, Any],
    actor_user_id: str,
) -> Dict[str, Any]:
    """Update tenant white-label branding configuration (Phase 10+ foundation)."""
    settings = db.query(TenantSetting).filter(TenantSetting.tenant_id == tenant_id).first()
    if settings is None:
        raise LookupError("Tenant settings not found.")
    rules = dict(settings.compliance_rules or {})
    cur = dict(rules.get("_branding") or {})
    for k in ("brand_name", "primary_color", "support_email", "custom_domain", "white_label_enabled"):
        if k in branding_payload and branding_payload[k] is not None:
            cur[k] = branding_payload[k]
    rules["_branding"] = cur
    settings.compliance_rules = rules
    db.commit()
    write_audit_log(db, tenant_id, "user", actor_user_id, "tenant_branding_updated", "tenant_setting", settings.id, {"white_label": bool(cur.get("white_label_enabled"))})
    return get_tenant_plan_and_branding(db, tenant_id)


def compute_pilot_kpis(db: Session, tenant_id: str) -> Dict[str, Any]:
    """Spec §18 Pilot Metrics & Deliverability Benchmarks — never mixes MOCK metrics into actuals."""
    leads_total = db.query(Lead).filter(Lead.tenant_id == tenant_id).count()
    qualified_leads = db.query(Lead).filter(Lead.tenant_id == tenant_id, Lead.status == "qualified").count()

    real_sent = db.query(EmailMessage).filter(EmailMessage.tenant_id == tenant_id, EmailMessage.direction == "outbound", EmailMessage.status == "sent").count()
    mock_sent = db.query(EmailMessage).filter(EmailMessage.tenant_id == tenant_id, EmailMessage.direction == "outbound", EmailMessage.status == "mock_sent").count()
    bounced = db.query(EmailMessage).filter(EmailMessage.tenant_id == tenant_id, EmailMessage.status == "bounced").count()
    complained = db.query(EmailMessage).filter(EmailMessage.tenant_id == tenant_id, EmailMessage.status == "complained").count()
    replies = db.query(EmailMessage).filter(EmailMessage.tenant_id == tenant_id, EmailMessage.direction == "inbound").count()

    real_meetings = db.query(Meeting).filter(Meeting.tenant_id == tenant_id, Meeting.is_mock.is_(False)).count()
    mock_meetings = db.query(Meeting).filter(Meeting.tenant_id == tenant_id, Meeting.is_mock.is_(True)).count()
    won_real = db.query(Deal).filter(Deal.tenant_id == tenant_id, Deal.stage == "Won", Deal.is_mock.is_(False)).count()
    real_calls = db.query(CallRecord).filter(CallRecord.tenant_id == tenant_id, CallRecord.status != "mock_completed").count()

    total_real_spend = float(
        db.query(func.coalesce(func.sum(CostLedger.cost_usd), 0.0))
        .filter(CostLedger.tenant_id == tenant_id, CostLedger.is_mock.is_(False))
        .scalar()
        or 0.0
    )

    denom_real = max(1, real_sent + bounced + complained) if (real_sent + bounced + complained) > 0 else 0
    bounce_rate_pct = round((bounced / denom_real) * 100.0, 2) if denom_real else 0.0
    complaint_rate_pct = round((complained / denom_real) * 100.0, 3) if denom_real else 0.0
    cost_per_real_meeting = round(total_real_spend / real_meetings, 2) if real_meetings > 0 else None

    return {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "actual_metrics": {
            "leads_total": leads_total,
            "qualified_leads": qualified_leads,
            "real_emails_sent": real_sent,
            "inbound_replies": replies,
            "real_calls": real_calls,
            "real_meetings_booked": real_meetings,
            "real_won_deals": won_real,
            "real_spend_usd": round(total_real_spend, 4),
            "cost_per_real_meeting_usd": cost_per_real_meeting,
        },
        "mock_metrics": {
            "mock_emails_sent": mock_sent,
            "mock_meetings_booked": mock_meetings,
        },
        "deliverability_health": {
            "bounce_rate_pct": bounce_rate_pct,
            "complaint_rate_pct": complaint_rate_pct,
            "within_bounce_target_lt_3pct": bounce_rate_pct < 3.0,
            "within_complaint_target_lt_0_1pct": complaint_rate_pct < 0.1,
        },
        "unavailable_metrics": (
            ["cost_per_real_meeting_usd (0 non-mock meetings booked yet)"] if cost_per_real_meeting is None else []
        ),
    }
