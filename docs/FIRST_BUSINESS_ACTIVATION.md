# First Real Business Activation Guide — Website Development Services (Hyderabad → India)

This guide documents the Step 1 Production Readiness Audit, Step 2 Provider Activation Checklist, Steps 3–4 Website Development Business Configuration, and safe go-live procedure for the owner's internal website development & automation agency.

---

## 1. Step 1 — Production Readiness Audit Summary

- **Repository & Tags:** `main` branch verified cleanly (`phase-1-done` through `phase-10-done` present locally and on `origin/main`).
- **Database & RLS:** Migrations `0001`–`0005` verified; all `39` tenant-scoped PostgreSQL tables enforce `FORCE ROW LEVEL SECURITY` under non-superuser `app_user`; `pg_dump` / scratch-restore parity verified via [scripts/backup_restore_verify.py](../scripts/backup_restore_verify.py).
- **Secret Hygiene:** Only `.env.example` is tracked in Git; `.env`, `.env.*`, `.env.local`, `*.pem`, and `*.key` are gitignored.
- **Identified Production Security Blockers (Must Complete Before Public Cutover):**
  1. **Replace placeholder secrets in `.env`:** `JWT_SECRET_KEY`, `CREDENTIALS_ENCRYPTION_KEY`, `POSTGRES_ADMIN_PASSWORD`, `APP_DB_PASSWORD` MUST be rotated to high-entropy secrets, and `DEBUG=false` must be set in production (`validate_auth_configuration()` enforces `AUTH_PROVIDER=supabase` in `APP_ENV=production`, but operators must rotate secret values).
  2. **Align frontend & backend auth provider:** `.env.example` sets `AUTH_PROVIDER=supabase` on the backend while `NEXT_PUBLIC_AUTH_PROVIDER=local_jwt` on the frontend. For production, set BOTH to `supabase` alongside `NEXT_PUBLIC_SUPABASE_URL` and `NEXT_PUBLIC_SUPABASE_ANON_KEY`.
  3. **CI vs Live Postgres RLS:** `.github/workflows/ci.yml` executes `pytest -q` (SQLite checks) on push; run `python -m pytest -v` and `python scripts/backup_restore_verify.py` against live PostgreSQL + pgvector (`port 5433`) before production releases.
  4. **Email Transport Type:** Live sending in [email_deliverability.py](../apps/api/app/services/email_deliverability.py) uses an authenticated HTTPS email relay (`email_smtp` credential containing `api_endpoint`, `api_key`, `sending_domain`, `from_email`). Direct port-587 `smtplib` sending from `SMTP_HOST`/`SMTP_USERNAME`/`SMTP_PASSWORD` env vars is not wired yet — use an HTTP transactional relay (e.g., Resend, Postmark, Mailgun HTTP API, or a Google Workspace relay webhook).
  5. **Distributed Revocation:** Access token blacklisting after logout (`apps/api/app/core/security.py`) uses in-memory storage; keep single-worker uvicorn until Redis-backed token revocation is added for multi-instance deployments.

---

## 2. Step 2 — Provider Activation Checklist

External providers fail closed (`403 NEEDS-PROVIDER`) until valid credentials are configured. Keeping `LLM_PROVIDER=mock` and `use_mock=true` preserves safe zero-cost simulation at all times.

| Integration | Activation Mechanism | Required Environment Variables & Encrypted `/integrations` Keys | Notes |
|---|---|---|---|
| **Gemini LLM** | `.env` | `LLM_PROVIDER=gemini`, `GEMINI_API_KEY`, `GEMINI_MODEL=gemini-2.0-flash` | Uses free-tier REST endpoint (`generativelanguage.googleapis.com`); structured JSON validated by Pydantic with retry-once fail-safe. |
| **Apollo Research** | `/integrations` (`provider_key="apollo"`) | Encrypted JSON: `{"api_key": "<apollo_key>"}` (`APOLLO_API_KEY` also checked by catalog health display) | Subject to daily credit cap (`daily_credit_cap`, default `50`). |
| **Google Places** | `/integrations` (`provider_key="google_places"`) | Encrypted JSON: `{"api_key": "<places_key>"}` (`GOOGLE_PLACES_API_KEY` for health display) | Calls `places.googleapis.com/v1/places:searchText`; ideal for discovering local Hyderabad businesses. |
| **Email Outreach & Webhooks** | `/integrations` (`provider_key="email_smtp"` + `"email"`) | `email_smtp`: `{"sending_domain", "from_email", "api_endpoint", "api_key"}`; `email`: `{"webhook_secret"}` | Secondary cold domain required; SPF/DKIM/DMARC verified via `/emails` wizard; warm-up Day 1 = `5/day`; auto-pauses >`3%` bounce or >`0.1%` complaint. |
| **Voice SDR** | `/integrations` (`provider_key="voice"`) | `{"api_endpoint", "api_key", "caller_id"}` + `is_paid_tier=true`, `confirm_paid_tier=true` | Blocked outside country window (`10:00–21:00 IST`), unlisted numbers, or missing consent; India 140-series + DLT required before real dialing. |
| **Google Calendar** | `/integrations` (`provider_key="google_calendar"`) | `{"access_token": "<oauth_access_token>"}` | Posts to Google Calendar v3 API (`/calendars/primary/events`) with double-booking conflict check. |
| **Hosted Supabase Auth** | `.env` (API & Web) | `APP_ENV=production`, `AUTH_PROVIDER=supabase`, `NEXT_PUBLIC_AUTH_PROVIDER=supabase`, `SUPABASE_URL`, `SUPABASE_ANON_KEY`, `SUPABASE_SERVICE_ROLE_KEY`, `SUPABASE_JWT_SECRET`, `NEXT_PUBLIC_SUPABASE_URL`, `NEXT_PUBLIC_SUPABASE_ANON_KEY` | Keep `SUPABASE_SERVICE_ROLE_KEY` and `SUPABASE_JWT_SECRET` strictly backend-only. |

---

## 3. Steps 3–4 — Website Development Business & Hyderabad Campaign Activation

1. Open **Onboarding** (`/onboarding`) and edit your **Company Profile** & **Web Development Business Setup** card (or call `POST /api/v1/business/webdev-preset`):
   - Fill **Owner-Verified Fields Only**: package pricing notes (`pricing_notes`), realistic delivery timeline ranges (`delivery_timeline`), and verified live URLs (`portfolio_samples`).
   - Do **not** enter unverified testimonials, fake metrics, or guaranteed SEO/ROI claims.
2. Open **Emails** (`/emails`) -> **Deliverability Setup Wizard** to verify your dedicated secondary cold domain (`outreach.<yourdomain>.in`) SPF/DKIM/DMARC DNS records and Day-1 warm-up limit (`5/day`).
3. Open **Campaigns** (`/campaigns`) -> inspect `"Hyderabad Businesses — Website Redesign & Automation"` (created in `draft` + `draft_and_approve` mode).
4. Run initial discovery in **MOCK mode first**, verify verifiable website gap audits (`POST /api/v1/companies/{id}/website-gaps`), review drafts in **Approval Center** (`/approvals`), and activate live sending only after owner sign-off and legal counsel review of starter India compliance rules (`/compliance`).
