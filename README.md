# AI Sales Department

[![CI](https://github.com/sameershaik22/Ai-Sales-Team/actions/workflows/ci.yml/badge.svg)](https://github.com/sameershaik22/Ai-Sales-Team/actions/workflows/ci.yml)

A multi-tenant AI sales operating system built around **1 Central AI Sales Director**, **4 Department Managers**, **50 Specialist Agent Capabilities**, **6 Control-Layer Capabilities**, **1 Shared Company Brain**, and **1 Shared Internal CRM** — governed by [docs/SPEC.md](docs/SPEC.md) (Master Spec v2.0).

> **Current Build Phase:** Phases 1–10+ Implemented & Verified (`phase-1-done`, `phase-2-done`, `phase-3-4-done`, `phase-5-6-done`, `phase-7-8-done` -> finalizing `phase-9-done` / `phase-10-done`)  
> **Single Source of Truth:** [docs/SPEC.md](docs/SPEC.md) | **Deployment & Pilot Guide:** [docs/DEPLOYMENT.md](docs/DEPLOYMENT.md) | **Phase 1 Audit:** [docs/PHASE1_AUDIT_STATUS.md](docs/PHASE1_AUDIT_STATUS.md) | **Phase 2 Summary:** [docs/PHASE2_COMPLETION.md](docs/PHASE2_COMPLETION.md) | **Agent Rules:** [CLAUDE.md](CLAUDE.md)

---

## Architecture Overview

- **Frontend (`apps/web`):** Next.js 14 (App Router, TypeScript, Tailwind CSS, TanStack React Query, Lucide icons, Recharts)
- **Backend (`apps/api`):** Python 3.12, FastAPI, Pydantic v2, SQLAlchemy 2.0, Alembic
- **Database:** PostgreSQL 16 + `pgvector` (`pgvector/pgvector:pg16` locally or Supabase Postgres) with non-privileged `app_user` role and `FORCE ROW LEVEL SECURITY` across all 39 tenant-scoped tables
- **LLM & Providers:** Swappable `LLMProvider` (`MockLLMProvider` + `GeminiLLMProvider` with Pydantic structured JSON validation & single retry), mock-first provider adapters with explicit health statuses (`mocked`, `disconnected`, `disabled_by_policy`, `connected`, `rate-limited`)
- **Events & Worker (Phase 1):** Relational `outbox_events` table + simple deterministic polling worker (`outbox_worker.py` / `POST /api/v1/control/outbox/poll`). Redis/Celery are deferred to Phase 8 per `docs/SPEC.md` §4.

---

## Prerequisites

- **Python:** 3.12+
- **Node.js & pnpm:** Node.js 20+ / 22+ and `pnpm`
- **PostgreSQL + pgvector:** Docker Desktop (`pgvector/pgvector:pg16` container via `docker-compose.yml`) or local/Supabase PostgreSQL 16+ with `vector` extension enabled

---

## Environment Setup

1. Copy `.env.example` to `.env` (`.env` is gitignored — never commit real secrets):
   - Set strong local/prod secrets for `JWT_SECRET_KEY` (32+ chars) and `CREDENTIALS_ENCRYPTION_KEY`.
   - Set `POSTGRES_ADMIN_PASSWORD` and `APP_DB_PASSWORD`.
   - Set `DATABASE_ADMIN_URL` (superuser, used **only** by Alembic migrations) and `DATABASE_URL` (non-privileged `app_user`, used by the FastAPI application at runtime).
2. **Authentication & Optional Provider API Keys:**
   - **Supabase Auth & Postgres (`AUTH_PROVIDER=supabase` default in production):** Obtain `SUPABASE_URL`, `SUPABASE_ANON_KEY`, `SUPABASE_SERVICE_ROLE_KEY`, and `SUPABASE_JWT_SECRET` from Supabase Project Settings -> API. Keep `SUPABASE_SERVICE_ROLE_KEY` and `SUPABASE_JWT_SECRET` backend-only (`NEXT_PUBLIC_SUPABASE_URL` and `NEXT_PUBLIC_SUPABASE_ANON_KEY` go to `apps/web`). For **offline local Docker development/CI only**, set `AUTH_PROVIDER=local_jwt` (strictly blocked when `APP_ENV=production`).
   - **Gemini API** (`GEMINI_API_KEY`, free tier first): obtain from Google AI Studio; keep `LLM_PROVIDER=mock` for offline mock execution without external calls.
   - **Lead & Communication Providers** (`APOLLO_API_KEY`, `GOOGLE_PLACES_API_KEY`, `EMAIL_VERIFIER_API_KEY`, `SMTP_*`, `WHATSAPP_*`): leave unset in Phase 1; Phase 3+ activates real adapters behind `can_send`, `confirm_paid_tier`, and approval gates.

---

## Local Development Startup

### 1. Start PostgreSQL (`pgvector`) & Run Migrations
From the repository root:

```powershell
docker compose up -d postgres
```

Wait for `ai-sales-postgres` to be healthy (host port `5433` by default), then run Alembic migrations as admin (`DATABASE_ADMIN_URL` in `.env`):

```powershell
cd apps/api
pip install -r requirements.txt
alembic upgrade head
```

### 2. Start Backend API & Outbox Polling Worker
```powershell
cd apps/api
uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

> **Windows Port Note:** On Windows machines running Docker Desktop / WSL2, `wslrelay.exe` may listen on `::1:8000` and intercept `localhost:8000`. Using `127.0.0.1:8000` (or another free port such as `8010` paired with `NEXT_PUBLIC_API_URL=http://127.0.0.1:8010`) avoids port contention.

To manually trigger one poll cycle of the Phase 1 outbox worker (`outbox_events`):
- **API (Owner/Manager):** `POST /api/v1/control/outbox/poll` or via the **Audit Logs** page button (`Poll Outbox Worker`).
- **Scheduled Celery + Redis worker:** Deferred to Phase 8 per `docs/SPEC.md` §4 & §17.

### 3. Start Frontend (`apps/web`)
```powershell
cd apps/web
pnpm install
pnpm dev
```

Open `http://localhost:3000`. In Phase 1 mock mode (`LLM_PROVIDER=mock`), all workflows run without external paid APIs or outbound sends.

---

## Verification & Test Commands

### Backend (`apps/api`)
When `.env` is configured with the running PostgreSQL container (`ai-sales-postgres` on port `5433`), running `pytest -v` executes unit, control-layer, security, SQLite migration, and **live PostgreSQL RLS + pgvector** tests:

```powershell
cd apps/api
python -m pytest -v
```

### Frontend (`apps/web`)
```powershell
cd apps/web
pnpm typecheck
pnpm lint
pnpm build
```

---

## Deployment Notes

Dockerfiles for both services (`apps/api/Dockerfile`, `apps/web/Dockerfile`) and `docker-compose.yml` are included. Run `python scripts/backup_restore_verify.py` before live cutover and follow all checks in [docs/DEPLOYMENT.md](docs/DEPLOYMENT.md) (`docs/SPEC.md` §14, §17).

---

## Documentation Index

- [Master Specification v2](docs/SPEC.md)
- [Phase 1 Audit & Status](docs/PHASE1_AUDIT_STATUS.md)
- [Architecture](docs/ARCHITECTURE.md)
- [Database & RLS](docs/DATABASE.md)
- [API Reference](docs/API.md)
- [50 Specialist Agents](docs/AGENTS.md)
- [Integrations & Providers](docs/INTEGRATIONS.md)
- [Compliance Engine](docs/COMPLIANCE.md)
- [Security Controls](docs/SECURITY.md)
- [Evaluation & Quality Harness](docs/EVALS.md)
- [Testing Guide](docs/TESTING.md)
- [Deployment](docs/DEPLOYMENT.md)
- [User Guide](docs/USER_GUIDE.md)

## Roadmap

See [ROADMAP.md](ROADMAP.md) for directional priorities and contributor opportunities. The Master Spec remains the source of truth for implementation status.

## Contributing

Contributions are welcome. Read [CONTRIBUTING.md](CONTRIBUTING.md) before opening an issue or pull request. Use [GitHub Issues](https://github.com/sameershaik22/Ai-Sales-Team/issues) for reproducible bugs and feature proposals.

This project handles lead, contact, communication, and tenant data. Do not include real customer records, personal data, API keys, access tokens, database URLs, or production logs in issues, screenshots, test fixtures, or pull requests. Use synthetic data. Report security vulnerabilities privately; see [SECURITY.md](SECURITY.md).

## License

AI Sales Department is licensed under the [Apache License 2.0](LICENSE). Third-party dependencies, external APIs, provider services, and customer data remain subject to their own licenses, terms, and privacy requirements.
