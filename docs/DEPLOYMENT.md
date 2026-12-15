# AI Sales Department — Deployment & Pilot Readiness Guide

This document describes production, staging, and local Docker deployment for the **AI Sales Department** platform following [SPEC.md](SPEC.md).

---

## 1. Architecture & Isolation Boundary

- **Modular Monolith Backend (`apps/api`):** FastAPI (Python 3.12), SQLAlchemy 2.0, Alembic migrations `0001`–`0005`.
- **Frontend (`apps/web`):** Next.js 14 App Router, TypeScript, Tailwind CSS, TanStack React Query, HttpOnly session cookie middleware.
- **Database (`PostgreSQL 16 + pgvector`):**
  - Migrations run ONLY under the administrative database URL (`DATABASE_ADMIN_URL`).
  - All runtime application requests execute under the **non-superuser, non-`BYPASSRLS` role (`app_user`)** with per-transaction `SET LOCAL app.current_tenant_id` and `FORCE ROW LEVEL SECURITY` enabled across all 39 tenant-scoped tables.
- **Events & Recovery:** Transactional `outbox_events` polling worker (`python -m app.control.outbox_worker` or `POST /api/v1/control/outbox/poll` and dead-letter replay `POST /api/v1/control/outbox/replay`).

---

## 2. Production Environment Variables

Required secrets (never commit `.env` or plaintext keys):

| Variable | Purpose |
|---|---|
| `APP_ENV` | Set `production` in deployed environments (`local_jwt` is strictly forbidden in production). |
| `DATABASE_URL` | Runtime `app_user` PostgreSQL URL (non-superuser, no `BYPASSRLS`). |
| `DATABASE_ADMIN_URL` | Admin PostgreSQL URL used strictly by `alembic upgrade head`. |
| `JWT_SECRET_KEY` | Strong 32+ char backend signing secret. |
| `CREDENTIALS_ENCRYPTION_KEY` | Symmetric Fernet/AES key used for `provider_credentials` at rest. |
| `AUTH_PROVIDER` | `supabase` (default for production). |
| `SUPABASE_URL`, `SUPABASE_ANON_KEY`, `SUPABASE_SERVICE_ROLE_KEY`, `SUPABASE_JWT_SECRET` | Hosted Supabase Auth credentials (`SUPABASE_SERVICE_ROLE_KEY` stays backend-only). |
| `NEXT_PUBLIC_SUPABASE_URL`, `NEXT_PUBLIC_SUPABASE_ANON_KEY` | Public Supabase client config for `apps/web`. |
| `LLM_PROVIDER` | `mock` (default offline mode) or `gemini` with `GEMINI_API_KEY`. |

---

## 3. Provider Credentials & `NEEDS-PROVIDER` Behavior

All external paid/communication adapters **fail closed** (`403 NEEDS-PROVIDER`) until encrypted tenant credentials are stored via `/integrations` (`PUT /api/v1/providers/credentials`) and `confirm_paid_tier=true` is explicitly confirmed by an `owner`:

- **Lead Sources:** `apollo` (`api_key`), `google_places` (`api_key`)
- **Email Deliverability & Webhooks:** `email_smtp` (`sending_domain`, `from_email`, `api_endpoint`, `api_key`) and `email` (`webhook_secret` for HMAC SHA-256 verification)
- **Voice SDR:** `voice` (`api_endpoint`, `api_key`, `caller_id`, plus mandatory opt-in, country window, and AI disclosure)
- **Google Calendar:** `google_calendar` (`access_token`)
- **External CRM:** `crm` (`api_endpoint`, `api_key`)
- **WhatsApp Business API & India DLT SMS:** `whatsapp` (`api_endpoint`, `api_key`), `sms` (`api_endpoint`, `api_key`, plus registered `dlt_template_id` & 6-char `dlt_sender_id` for `IN`)

Platform-restricted capabilities remain **`DISABLED-BY-POLICY`** (`LinkedIn Research`, `Instagram Research`, `Facebook Research`, `LinkedIn Outreach`, `Social Engagement`) and operate strictly via manual imports/drafts.

---

## 4. Backup & Restore Verification

Run the automated scratch-restore check against live Docker PostgreSQL:

```powershell
python scripts/backup_restore_verify.py --container ai-sales-postgres --db ai_sales_dept
```

Expected verification output:
- Dumps `ai_sales_dept` via `pg_dump`.
- Creates scratch database `ai_sales_dept_restore_check`.
- Restores full dump with `ON_ERROR_STOP=1`.
- Verifies all `39` `FORCE ROW LEVEL SECURITY` tables match source counts, then drops scratch database cleanly.

---

## 5. Pilot Launch Checklist (Before Any Real Outreach)

1. Confirm secondary cold-sending domain configured and SPF, DKIM, DMARC pass via **Deliverability Setup Wizard** (`/emails`).
2. Confirm Google/SMTP inbox warm-up schedule starts at Day 1 (`5/day`) and tracking pixels remain disabled.
3. Review starter country compliance rules (`/compliance`) with qualified legal counsel and verify `last_verified` dates.
4. Keep campaign approval mode on **`draft_and_approve`** until bounce rate (`<3%`), complaint rate (`<0.1%`), and **50-case Golden Eval Suites** (`/analytics`) remain healthy.
5. Verify kill switch operation (`/compliance`) and review `GET /api/v1/pilot/kpis` telemetry daily.
