"""Compliance Guard: 3-state can_send gate, versioned country starter rules, and multi-scope kill switches."""

from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional
from zoneinfo import ZoneInfo

from sqlalchemy.orm import Session

from app.control.budget_governor import check_budget_allowance
from app.models import AuditLog, ChannelConsent, KillSwitch, SuppressionEntry, TenantSetting

STARTER_DISCLAIMER = "starter only: verify with a qualified lawyer before real outreach, rules change"

DEFAULT_COUNTRY_RULES: Dict[str, Dict[str, Any]] = {
    "IN": {
        "name": "India",
        "version": "2026.12.1",
        "last_verified": "2026-12-11",
        "disclaimer": STARTER_DISCLAIMER,
        "requires_dlt_for_sms": True,
        "requires_dlt_for_voice_templates": True,
        "requires_140_series_telemarketing": True,
        "requires_dnd_scrubbing": True,
        "calling_window_local": {"start_hour": 10, "end_hour": 21},  # Stricter default per Master Spec v2 §6.1
        "requires_recording_disclosure": True,
        "disclosure_text": "Hello, this is an AI-assisted sales call on behalf of our company. This call may be recorded with your consent.",
        "whatsapp_requires_opt_in_and_template": True,
        "attempt_limits": {"max_attempts_per_lead_per_day": 2, "max_attempts_per_campaign": 5},
    },
    "US": {
        "name": "United States",
        "version": "2026.12.1",
        "last_verified": "2026-12-11",
        "disclaimer": STARTER_DISCLAIMER,
        "can_spam_unsubscribe_required": True,
        "requires_tcpa_consent_for_ai_voice": True,
        "requires_ndnc_scrubbing": True,
        "calling_window_local": {"start_hour": 8, "end_hour": 21},
        "requires_recording_disclosure": True,
        "disclosure_text": "This is an automated AI-assisted sales call. With your consent, this call may be recorded.",
        "whatsapp_requires_opt_in_and_template": True,
        "attempt_limits": {"max_attempts_per_lead_per_day": 2, "max_attempts_per_campaign": 5},
    },
    "UK": {
        "name": "United Kingdom",
        "version": "2026.12.1",
        "last_verified": "2026-12-11",
        "disclaimer": STARTER_DISCLAIMER,
        "pecr_gdpr_lawful_basis_required": True,
        "requires_tps_screening": True,
        "calling_window_local": {"start_hour": 8, "end_hour": 21},
        "requires_recording_disclosure": True,
        "disclosure_text": "This is an AI-assisted call. Please confirm if you consent to recording.",
        "whatsapp_requires_opt_in_and_template": True,
        "attempt_limits": {"max_attempts_per_lead_per_day": 2, "max_attempts_per_campaign": 5},
    },
    "UAE": {
        "name": "United Arab Emirates",
        "version": "2026.12.1",
        "last_verified": "2026-12-11",
        "disclaimer": STARTER_DISCLAIMER,
        "requires_tdra_verification": True,
        "calling_window_local": {"start_hour": 9, "end_hour": 18},
        "requires_recording_disclosure": True,
        "disclosure_text": "This is an AI-assisted call. Recording requires your prior consent.",
        "whatsapp_requires_opt_in_and_template": True,
        "attempt_limits": {"max_attempts_per_lead_per_day": 1, "max_attempts_per_campaign": 3},
    },
}


@dataclass(frozen=True)
class CanSendDecision:
    """Explicit 3-state result returned by the central can_send gate."""

    decision: str  # allow | deny | needs_approval
    allowed: bool  # True strictly when decision == "allow"
    reasons: List[str]
    country_code: str
    rule_version: str
    checked_at: datetime


def _merge_stricter_window(base: Dict[str, int], override: Dict[str, int]) -> Dict[str, int]:
    """Apply the stricter calling window when tenant overrides differ from starter defaults."""
    return {
        "start_hour": max(int(base.get("start_hour", 10)), int(override.get("start_hour", 10))),
        "end_hour": min(int(base.get("end_hour", 21)), int(override.get("end_hour", 21))),
    }


def get_effective_country_rules(settings: TenantSetting) -> Dict[str, Any]:
    """Merge configurable tenant overrides onto versioned starter rules (enforcing stricter windows)."""
    merged = {k: dict(v) for k, v in DEFAULT_COUNTRY_RULES.items()}
    for code, override in (settings.compliance_rules or {}).items():
        if isinstance(override, dict):
            target = merged.setdefault(code.upper(), {})
            for ok, ov in override.items():
                if ok == "calling_window_local" and isinstance(ov, dict) and isinstance(target.get(ok), dict):
                    target[ok] = _merge_stricter_window(target[ok], ov)
                else:
                    target[ok] = ov
    return merged


def get_active_kill_switches(
    db: Session,
    tenant_id: str,
    channel: Optional[str] = None,
    campaign_id: Optional[str] = None,
) -> List[KillSwitch]:
    """Return all active kill switches affecting this tenant, channel, or campaign."""
    active_rows = (
        db.query(KillSwitch)
        .filter(KillSwitch.tenant_id == tenant_id, KillSwitch.is_active.is_(True))
        .all()
    )
    # Also check any cross-tenant global kill switches
    global_rows = (
        db.query(KillSwitch)
        .filter(KillSwitch.scope_type == "global", KillSwitch.is_active.is_(True))
        .all()
    )
    seen = set()
    matching: List[KillSwitch] = []
    for ks in active_rows + global_rows:
        if ks.id in seen:
            continue
        seen.add(ks.id)
        if ks.scope_type in {"global", "tenant"}:
            matching.append(ks)
        elif ks.scope_type == "channel" and channel and ks.scope_id == channel:
            matching.append(ks)
        elif ks.scope_type == "campaign" and campaign_id and ks.scope_id == campaign_id:
            matching.append(ks)
    return matching


def evaluate_can_send(
    db: Session,
    tenant_id: str,
    channel: str,
    recipient_identifier: str,
    contact_id: Optional[str] = None,
    campaign_id: Optional[str] = None,
    action: str = "send",
    country_code: Optional[str] = None,
    recipient_timezone: Optional[str] = None,
    has_unsubscribe_mechanism: bool = True,
    has_approved_template: bool = False,
    registry_status: str = "clear",
    attempt_count_today: int = 0,
    approval_granted: bool = False,
    estimated_cost_usd: float = 0.0,
    now_utc: Optional[datetime] = None,
) -> CanSendDecision:
    """Central compliance gate returning allow | deny | needs_approval (fails closed)."""
    now = now_utc or datetime.now(timezone.utc)
    deny_reasons: List[str] = []
    approval_reasons: List[str] = []

    settings = db.query(TenantSetting).filter(TenantSetting.tenant_id == tenant_id).first()
    if settings is None:
        return CanSendDecision(
            decision="deny",
            allowed=False,
            reasons=["Tenant compliance settings not initialized (fail closed)."],
            country_code=(country_code or "IN").upper(),
            rule_version="unknown",
            checked_at=now,
        )

    effective_country = (country_code or settings.default_country or "IN").upper()
    rules = get_effective_country_rules(settings).get(effective_country, {})
    rule_version = str(rules.get("version", "custom"))

    # 1. Kill switch checks (legacy tenant flag + multi-scope kill_switches)
    if settings.global_kill_switch:
        deny_reasons.append("Global emergency kill switch is active.")
    for ks in get_active_kill_switches(db, tenant_id, channel=channel, campaign_id=campaign_id):
        deny_reasons.append(f"Kill switch active ({ks.scope_type}:{ks.scope_id or 'all'} — {ks.reason}).")

    # 2. Operating mode checks
    if settings.operating_mode in {"simulation_only", "research_only", "draft_only"}:
        deny_reasons.append(f"Operating mode '{settings.operating_mode}' prohibits external sending.")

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
        deny_reasons.append(f"Recipient is on suppression list ({suppressed.reason}).")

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
            deny_reasons.append(f"Contact opted out of '{channel}' communication.")
        elif channel in {"whatsapp", "sms", "voice"} and (not consent or consent.status != "opted_in"):
            deny_reasons.append(f"Channel '{channel}' requires explicit opt-in consent.")
    elif channel in {"whatsapp", "sms", "voice"}:
        deny_reasons.append(f"Channel '{channel}' requires a verified contact_id with explicit opt-in consent.")

    # 5. Registry checks (DND / NDNC / TPS / TDRA)
    if registry_status in {"blocked", "dnd_listed", "ndnc_listed", "tps_listed", "unverified"}:
        deny_reasons.append(f"Registry check failed ({registry_status}).")
    elif channel in {"voice", "sms"} and registry_status != "clear":
        deny_reasons.append(f"Registry check status '{registry_status}' is not clear for '{channel}'.")

    # 6. Channel-specific statutory requirements
    if channel == "email" and not has_unsubscribe_mechanism:
        deny_reasons.append("Email outreach requires an unsubscribe link and List-Unsubscribe mechanism.")
    if channel == "whatsapp" and rules.get("whatsapp_requires_opt_in_and_template") and not has_approved_template:
        deny_reasons.append("WhatsApp outreach requires a provider-approved template.")
    if channel == "sms" and effective_country == "IN" and rules.get("requires_dlt_for_sms") and not has_approved_template:
        deny_reasons.append("India SMS requires DLT-registered template and header.")

    # 7. Attempt limits
    max_per_day = int((rules.get("attempt_limits") or {}).get("max_attempts_per_lead_per_day", 2))
    if attempt_count_today >= max_per_day:
        deny_reasons.append(f"Daily attempt limit reached ({attempt_count_today}/{max_per_day}).")

    # 8. Budget check
    budget = check_budget_allowance(db, tenant_id, estimated_additional_usd=estimated_cost_usd)
    if not budget.allowed:
        deny_reasons.append(budget.reason)

    # 9. Local timezone window check for voice/SMS/WhatsApp
    if channel in {"voice", "sms", "whatsapp"}:
        tz_name = recipient_timezone or settings.default_timezone or "UTC"
        try:
            local_hour = now.astimezone(ZoneInfo(tz_name)).hour
            window = rules.get("calling_window_local") or {"start_hour": 10, "end_hour": 20}
            if not (int(window["start_hour"]) <= local_hour < int(window["end_hour"])):
                deny_reasons.append(
                    f"Local time ({local_hour:02d}:00 in {tz_name}) outside allowed {effective_country} window "
                    f"({int(window['start_hour']):02d}:00-{int(window['end_hour']):02d}:00)."
                )
        except Exception:
            deny_reasons.append(f"Invalid recipient timezone '{tz_name}'; blocked for safety (fail closed).")

    # 10. Approval gate requirement (when no hard compliance denial exists)
    always_escalate_actions = {
        "first_outreach_send",
        "voice_campaign_activation",
        "discount_or_special_offer",
        "pricing_exception",
        "contractual_commitment",
        "high_value_deal",
        "sales_closing",
    }
    if not deny_reasons and not approval_granted:
        if settings.operating_mode == "draft_and_approve":
            approval_reasons.append("Tenant operating mode is 'draft_and_approve'; human approval required before execution.")
        elif action in always_escalate_actions:
            approval_reasons.append(f"Action '{action}' requires explicit human approval.")

    if deny_reasons:
        decision = "deny"
        reasons = deny_reasons
    elif approval_reasons:
        decision = "needs_approval"
        reasons = approval_reasons
    else:
        decision = "allow"
        reasons = ["All compliance, consent, window, budget, and approval checks passed."]

    db.add(
        AuditLog(
            tenant_id=tenant_id,
            actor_type="system",
            actor_id="compliance_guard",
            action="can_send_check",
            resource_type=channel,
            resource_id=normalized_id,
            details_json={
                "decision": decision,
                "reasons": reasons,
                "country": effective_country,
                "rule_version": rule_version,
                "campaign_id": campaign_id,
            },
        )
    )
    db.flush()
    return CanSendDecision(
        decision=decision,
        allowed=(decision == "allow"),
        reasons=reasons,
        country_code=effective_country,
        rule_version=rule_version,
        checked_at=now,
    )
