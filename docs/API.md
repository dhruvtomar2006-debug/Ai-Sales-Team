# API Reference (`docs/API.md`)

Base prefix: `/api/v1` (plus `/health` root health probe). Implemented route modules live in `apps/api/app/api/routes/`:

- `health.py`: `GET /health` (service health & status).
- `auth.py`: `POST /api/v1/auth/register` (new company tenant + owner, rate-limited), `POST /api/v1/auth/login` (rate-limited), `POST /api/v1/auth/session` (bind `HttpOnly` access & refresh cookies), `POST /api/v1/auth/refresh` (rotate access & refresh cookies without re-login), `POST /api/v1/auth/bootstrap-workspace` (initialize owner tenant for newly authenticated Supabase user), `POST /api/v1/auth/logout` (revoke tokens, clear cookies + revoke Supabase session), `GET /api/v1/auth/me`, `POST /api/v1/auth/members` (owner-only provisioning of `owner` / `manager` / `human_sdr` / `viewer`).
- `company_brain.py`: `GET/PUT /api/v1/onboarding/company`, `GET/POST /api/v1/company-brain/documents` (`.txt`, `.docx`, `.pdf`), `POST /api/v1/company-brain/search`.
- `agents.py`: `GET /api/v1/agents` (50 specialist agents + 4 managers, filterable by department/status), `GET /api/v1/departments`, `POST /api/v1/agents/{id}/execute`.
- `director.py`: `POST /api/v1/director/command` (plain-English parser + plan validator), `GET /api/v1/director/daily-plan`.
- `control.py`: `GET/PUT /api/v1/control/settings`, `POST /api/v1/control/can-send`, `GET /api/v1/control/compliance-rules`, `GET/POST/DELETE /api/v1/control/kill-switches`, `GET /api/v1/control/approvals`, `POST /api/v1/control/approvals/{id}/decide`, `GET/POST /api/v1/control/suppression`, `GET /api/v1/control/usage`, `GET /api/v1/control/audit-logs`, `GET /api/v1/control/outbox`, `POST /api/v1/control/outbox/poll`.
- `providers.py`: `GET /api/v1/providers`, `PUT /api/v1/providers/credentials` (owner-only encrypted storage + `confirm_paid_tier` guard).
- `workspace.py`: `GET /api/v1/workspace/overview`, `GET/POST /api/v1/workspace/campaigns`, plus Phase 2–9 read endpoints (`leads`, `companies`, `contacts`, `inbox`, `emails`, `messages`, `calls`, `meetings`, `deals`, `tasks`, `reports`).
