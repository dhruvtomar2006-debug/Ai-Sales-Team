# Integrations & Provider Adapters (`docs/INTEGRATIONS.md`)

**Authoritative Spec:** [docs/SPEC.md](SPEC.md) §11 & §15

## Supported Provider Interfaces (`apps/api/app/providers/interfaces.py`)
Every external capability uses a uniform adapter interface with explicit health status tracking (`connected`, `mocked`, `disconnected`, `rate-limited`, `disabled_by_policy`):

- **LLM (`LLMProvider`):** `MockLLMProvider` (`mocked`) and `GeminiLLMProvider` (`disconnected` until `GEMINI_API_KEY` is configured with `LLM_PROVIDER=gemini`).
- **Email (`EmailProvider`):** `MockEmailProvider` (`mocked`) until Phase 5 SMTP / Workspace / sending domain wizard.
- **Email Verifier:** Mock adapter (`mocked`) until Phase 3 provider verification.
- **Voice (`VoiceProvider`):** `MockVoiceProvider` (`mocked`) until Phase 6 real telephony adapter.
- **Calendar (`CalendarProvider`):** `MockCalendarProvider` (`mocked`) until Phase 6 Google Calendar integration.
- **Lead Sources (Apollo / Google Places):** `disconnected` (`NEEDS-PROVIDER`) until Phase 3 credentials + quota caps.
- **WhatsApp / SMS / External CRM:** `disconnected` (`NEEDS-PROVIDER`) until Phases 7 & 10+.
- **Social Scraping / Automation (LinkedIn, Instagram, Facebook):** `disabled_by_policy` (`403` blocked on credential storage; manual CSV export/drafts only).

**Phase 1 Rule:** No live outbound email, voice call, SMS, or WhatsApp sends exist in Phase 1. Paid providers require `confirm_paid_tier=true` by an `owner`.
