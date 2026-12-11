"""Compliance Guard: central can_send permission gate, country rules, and global kill switch."""

from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional
from zoneinfo import ZoneInfo

from sqlalchemy.orm import Session

from app.models import AuditLog, ChannelConsent, SuppressionEntry, TenantSetting

DEFAULT_COUNTRY_RULES: Dict[str, Dict[str, Any]] = {
    "IN": {
        "name": "India",
        "requires_dlt_for_sms": True,
        "requires_140_series_telemarketing": True,
        "calling_window_local": {"start_hour": 9, "end_hour": 21},
        "requires_recording_disclosure": True,
        "whatsapp_requires_opt_in_and_template": True,
        "master_spec_v2_pending": True,
    },
    "US": {
        "name": "United States",
        "can_spam_unsubscribe_required": True,
        "tcpa_calling_window_local": {"start_hour": 8, "end_hour": 21},
        "requires_recording_disclosure": True,
        "whatsapp_requires_opt_in_and_template": True,
        "master_spec_v2_pending": True,
    },
    "UK": {
        "name": "United Kingdom",
        "pecr_gdpr_lawful_basis_required": True,
        "calling_window_local": {"start_hour": 8, "end_hour": 21},
        "requires_recording_disclosure": True,
        "whatsapp_requires_opt_in_and_template": True,
        "master_spec_v2_pending": True,
    },
    "UAE": {
        "name": "United Arab Emirates",
        "telemarketing_window_local": {"start_hour": 9, "end_hour": 18},
        "requires_recording_disclosure": True,
        "whatsapp_requires_opt_in_and_template": True,
        "master_spec_v2_pending": True,
    },
}


@dataclass(frozen=True)
class CanSendDecision:
    """Explicit result returned by the central can_send gate."""

    allowed: bool
    reasons: List[str]
    country_code: str
    checked_at: datetime


def get_effective_country_rules(settings: TenantSetting) -> Dict[str, Any]:
    """Merge configurable tenant overrides onto starter country rules."""
    merged = {k: dict(v) for k, v in DEFAULT_COUNTRY_RULES.items()}
    for code, override in (settings.compliance_rules or {}).items():
        if isinstance(override, dict):
            merged.setdefault(code, {}).update(override)
    return merged


def evaluate_can_send(
    db: Session,
    tenant_id: str,
    channel: str,
    recipient_identifier: str,
    contact_id: Optional[str] = None,
    country_code: Optional[str] = None,
    recipient_timezone: Optional[str] = None,
    has_unsubscribe_mechanism: bool = True,
    has_approved_template: bool = False,
    now_utc: Optional[datetime] = None,
) -> CanSendDecision:
    """Central compliance permission gate invoked before every outbound action."""
    now = now_utc or datetime.now(timezone.utc)
    reasons: List[str] = []

    settings = db.query(TenantSetting).filter(TenantSetting.tenant_id == tenant_id).first()
    if settings is None:
        return CanSendDecision(
            allowed=False,
            reasons=["Tenant compliance settings not initialized."],
            country_code=country_code or "IN",
            checked_at=now,
        )

    effective_country = (country_code or settings.default_country or "IN").upper()
    rules = get_effective_country_rules(settings).get(effective_country, {})

    # 1. Global emergency kill switch
    if settings.global_kill_switch:
        reasons.append("Global emergency kill switch is active.")

    # 2. Operating mode check
    if settings.operating_mode in {"simulation_only", "draft_only"}:
        reasons.append(f"Operating mode '{settings.operating_mode}' prohibits external sending.")

    # 3. Suppression list check
    normalized_id = recipient_identifier.strip().lower()
    suppressed = (
        db.query(SuppressionEntry)
        .filter(
            SuppressionEntry.tenant_id == tenant_id,
            SuppressionEntry.identifier == normalized_id,
            SuppressionEntry.channel.in_([channel, "all"]),
        )
        .first()
    )
    if suppressed is not None:
        reasons.append(f"Recipient is on suppression list ({suppressed.reason}).")

    # 4. Channel consent check
    if contact_id:
        consent = (
            db.query(ChannelConsent)
            .filter(
                ChannelConsent.tenant_id == tenant_id,
                ChannelConsent.contact_id == contact_id,
                ChannelConsent.channel == channel,
            )
            .first()
        )
        if consent and consent.status == "opted_out":
            reasons.append(f"Contact opted out of '{channel}' communication.")
        elif channel in {"whatsapp", "sms", "voice"} and (not consent or consent.status != "opted_in"):
            reasons.append(f"Channel '{channel}' requires explicit opt-in consent.")
    elif channel in {"whatsapp", "sms", "voice"}:
        reasons.append(f"Channel '{channel}' requires a verified contact_id with explicit opt-in consent.")

    # 5. Channel-specific compliance checks
    if channel == "email" and not has_unsubscribe_mechanism:
        reasons.append("Email outreach requires a valid unsubscribe / opt-out mechanism.")
    if channel == "whatsapp" and rules.get("whatsapp_requires_opt_in_and_template") and not has_approved_template:
        reasons.append("WhatsApp outreach requires a provider-approved template.")
    if channel == "sms" and effective_country == "IN" and rules.get("requires_dlt_for_sms") and not has_approved_template:
        reasons.append("India SMS requires DLT-registered template and header.")

    # 6. Calling / outreach local timezone window check
    if channel in {"voice", "sms", "whatsapp"}:
        tz_name = recipient_timezone or settings.default_timezone or "UTC"
        try:
            local_hour = now.astimezone(ZoneInfo(tz_name)).hour
        except Exception:
            local_hour = now.hour
            reasons.append(f"Invalid recipient timezone '{tz_name}'; blocked for safety.")
        window = (
            rules.get("calling_window_local")
            or rules.get("tcpa_calling_window_local")
            or rules.get("telemarketing_window_local")
            or {"start_hour": 9, "end_hour": 20}
        )
        if not (window["start_hour"] <= local_hour < window["end_hour"]):
            reasons.append(
                f"Local time ({local_hour:02d}:00 in {tz_name}) outside allowed {effective_country} window "
                f"({window['start_hour']:02d}:00-{window['end_hour']:02d}:00)."
            )

    allowed = len(reasons) == 0
    db.add(
        AuditLog(
            tenant_id=tenant_id,
            actor_type="system",
            actor_id="compliance_guard",
            action="can_send_check",
            resource_type=channel,
            resource_id=normalized_id,
            details_json={"allowed": allowed, "reasons": reasons, "country": effective_country},
        )
    )
    db.flush()
    return CanSendDecision(
        allowed=allowed,
        reasons=reasons,
        country_code=effective_country,
        checked_at=now,
    )
