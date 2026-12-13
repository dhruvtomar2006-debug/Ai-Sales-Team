# Compliance Engine (`docs/COMPLIANCE.md`)

**Authoritative Spec:** [docs/SPEC.md](SPEC.md) §6 · **Implementation:** [compliance_guard.py](../apps/api/app/control/compliance_guard.py)

## Central `can_send` Gate
Every outbound communication action calls `can_send(db, tenant_id, channel, country_code, recipient_identifier, contact_id, campaign_id)` immediately before execution:
- Returns **`allow`**, **`deny`**, or **`needs_approval`** with deterministic `reasons`.
- **Fails closed:** blocks when any `global`, `tenant`, `channel`, or `campaign` kill switch is active; when the recipient is on `suppression_list`; when daily/monthly spending caps are exhausted; when consent (`channel_consents`) is missing for voice/WhatsApp/SMS; or when local country hours are violated.

## Multi-Scope Kill Switches
Supported scopes: `global`, `tenant`, `channel` (`email`, `voice`, `whatsapp`, `sms`), and `campaign`. Activating a kill switch updates `kill_switches`, syncs `tenant_settings.global_kill_switch` for global/tenant scope, cancels queued `scheduled_actions`, `agent_tasks`, and `outbox_events`, and writes an `AuditLog` entry.

## Versioned Country Starter Rules
All starter rules carry the legal disclaimer: *"Starter only: verify with a qualified lawyer before real outreach, rules change."*
- **IN (India):** Stricter default calling window `10:00–21:00 IST`, DND scrubbing, registered `140`-series promotional calling rules, DLT template registration for SMS/voice.
- **US (USA):** TCPA consent rules for automated/AI calls, NDNC check, `08:00–21:00` local time window, CAN-SPAM unsubscribe & physical address checks.
- **GB (UK):** PECR & UK GDPR rules, TPS screening, corporate vs. sole trader distinction.
- **AE (UAE):** Regulatory verification required prior to outreach (`default_allow_without_review = false`).
