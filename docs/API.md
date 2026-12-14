# API Reference (`docs/API.md`)

Base prefix: `/api/v1` (plus `/health` root health probe). Implemented route modules live in `apps/api/app/api/routes/`:

- `health.py`: `GET /health` (service health & status).
- `auth.py`: `POST /api/v1/auth/register` (new company tenant + owner, rate-limited), `POST /api/v1/auth/login` (rate-limited), `POST /api/v1/auth/session` (bind `HttpOnly` access & refresh cookies), `POST /api/v1/auth/refresh` (rotate access & refresh cookies without re-login), `POST /api/v1/auth/bootstrap-workspace` (initialize owner tenant for newly authenticated Supabase user), `POST /api/v1/auth/logout` (revoke tokens, clear cookies + revoke Supabase session), `GET /api/v1/auth/me`, `POST /api/v1/auth/members` (owner-only provisioning of `owner` / `manager` / `human_sdr` / `viewer`).
- `company_brain.py`: `GET/PUT /api/v1/onboarding/company`, `GET/POST /api/v1/company-brain/documents` (`.txt`, `.docx`, `.pdf`), `POST /api/v1/company-brain/search`.
- `agents.py`: `GET /api/v1/agents` (50 specialist agents + 4 managers, filterable by department/status), `GET /api/v1/departments`, `GET /api/v1/agents/{id}`, `POST /api/v1/agents/{id}/execute` (with 11 Phase 2 mock-safe handlers registered via `register_phase2_handlers`), `GET /api/v1/agent-runs`.
- `director.py`: `POST /api/v1/director/command` (plain-English parser + plan validator), `GET /api/v1/director/daily-plan`.
- `control.py`: `GET/PATCH /api/v1/control/settings`, `POST /api/v1/control/can-send`, `GET/POST/DELETE /api/v1/control/kill-switches`, `GET /api/v1/control/approvals`, `POST /api/v1/control/approvals/{id}/decide` (supports `execute_mock=True` for approved email drafts), `GET/POST /api/v1/control/suppression`, `GET /api/v1/control/usage`, `GET /api/v1/control/audit-logs`, `GET /api/v1/control/outbox`, `POST /api/v1/control/outbox/poll`.
- `providers.py`: `GET /api/v1/providers`, `PUT /api/v1/providers/credentials` (owner-only encrypted storage + `confirm_paid_tier` guard).
- `workspace.py`: `GET /api/v1/workspace/overview`, `GET/POST /api/v1/workspace/campaigns`, plus tenant-scoped CRM & telemetry lists (`leads`, `companies`, `contacts`, `inbox`, `emails`, `messages`, `calls`, `meetings`, `deals`, `tasks`, `reports`).
- `phase2_slice.py`:
  - `POST /api/v1/leads/import-csv` (strict `.csv` validation, formula-injection guard, size limit, canonical email/domain normalization, idempotent dedup).
  - `POST /api/v1/leads/{lead_id}/qualify` & `POST /api/v1/campaigns/{campaign_id}/qualify` (ICP scoring awarding 0 points for unknown fields).
  - `POST /api/v1/leads/{lead_id}/drafts` (Company-Brain-grounded MOCK draft + SHA-256 digest + pending `ApprovalRequest`).
  - `PATCH /api/v1/emails/{email_id}` (draft edit incrementing `draft_version`, clearing `approved_draft_version`, superseding old approvals, queuing fresh approval), `GET /api/v1/emails/{email_id}`, `POST /api/v1/emails/{email_id}/mock-send` (approval integrity, atomic lead lock, `can_send`, idempotency key).
  - `POST /api/v1/threads/{thread_id}/simulate-reply` (untrusted-content classification, prompt-injection audit logging, immediate unsubscribe/complaint suppression + pending cancellation).
  - `POST /api/v1/meetings/mock-book` (atomic lock, overlap `409 Conflict` check, `[MOCK]` `Meeting` + `Deal`), `GET /api/v1/meetings/{meeting_id}`, `GET /api/v1/deals/{deal_id}`.
  - `POST /api/v1/reports/daily/generate` & `GET /api/v1/reports/{report_id}` (strict separation of `actual_metrics`, `mock_metrics`, `estimated_metrics`, `unavailable_metrics`).
  - `GET /api/v1/leads/{lead_id}/timeline` (chronological CRM & activity timeline).
