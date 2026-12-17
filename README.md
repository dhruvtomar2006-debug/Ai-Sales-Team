# AI Sales Department

[![CI](https://github.com/sameershaik22/Ai-Sales-Team/actions/workflows/ci.yml/badge.svg)](https://github.com/sameershaik22/Ai-Sales-Team/actions/workflows/ci.yml)

A multi-tenant AI sales operating system built around **1 Central AI Sales Director**, **4 Department Managers**, **50 Specialist Agent Capabilities**, **6 Control-Layer Capabilities**, **1 Shared Company Brain**, and **1 Shared Internal CRM**. The product specification is [docs/SPEC.md](docs/SPEC.md) (Master Spec v2.0).

> **Development status:** Active development. The agent registry, core control layer, tenant-isolation foundations, and multiple workflow slices have automated coverage. Provider availability varies: some integrations are mock-only, require credentials, or are disabled by policy. See the launch-status table in [docs/SPEC.md](docs/SPEC.md) and the test scope in [docs/TESTING.md](docs/TESTING.md).
>
> **Important:** A passing CI run confirms only the checks executed by that workflow. It does not mean every external provider is connected, every workflow is production-ready, or the product has legal/compliance certification.

**Project references:** [Master Spec](docs/SPEC.md) | [Deployment & Pilot Guide](docs/DEPLOYMENT.md) | [Phase 1 Audit](docs/PHASE1_AUDIT_STATUS.md) | [Phase 2 Summary](docs/PHASE2_COMPLETION.md) | [Agent Rules](CLAUDE.md)

---

## Architecture Overview

- **Frontend (apps/web):** Next.js 14 App Router, TypeScript, Tailwind CSS, TanStack React Query, Lucide icons, and Recharts.
- **Backend (apps/api):** Python 3.12, FastAPI, Pydantic v2, SQLAlchemy 2.0, and Alembic.
- **Database:** PostgreSQL 16 + pgvector (local Docker or Supabase Postgres), using a non-privileged app_user role and forced row-level security for tenant-scoped tables.
- **LLM and providers:** Swappable LLMProvider with mock-first adapters; provider status must remain explicit (mocked, disconnected, disabled_by_policy, connected, or rate-limited).
- **Background processing:** The current baseline includes a transactional outbox and polling worker. Check the Master Spec before assuming Redis/Celery is enabled in a given deployment.

---

## Prerequisites

- **Python:** 3.12+
- **Node.js:** 20+
- **pnpm:** 9.15.4
- **PostgreSQL + pgvector:** Docker Desktop with the included docker-compose.yml, or a compatible PostgreSQL deployment with the vector extension.

---

## Environment Setup

1. Copy .env.example to .env. The local .env file is ignored by Git; never commit real credentials.
2. Configure strong local secrets and the database URLs required by the application.
3. For hosted Supabase authentication, keep service-role and JWT secrets backend-only. Only the explicitly public Supabase URL and anonymous key belong in frontend environment variables.
4. Keep LLM_PROVIDER=mock for offline development without external model calls.
5. Add provider credentials only when you intend to test that provider, and never use production credentials in CI.

See [docs/DEPLOYMENT.md](docs/DEPLOYMENT.md) for deployment-specific configuration.

---

## Local Development Startup

### 1. Start PostgreSQL and run migrations

From the repository root:

~~~powershell
docker compose up -d postgres
~~~

Wait for the database container to become healthy, then run migrations from the API directory:

~~~powershell
cd apps/api
python -m pip install -r requirements.txt
alembic upgrade head
~~~

### 2. Start the backend

~~~powershell
cd apps/api
uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
~~~

### 3. Start the frontend

~~~powershell
cd apps/web
pnpm install --frozen-lockfile
pnpm dev
~~~

Open http://localhost:3000. Use mock providers for local development unless you have intentionally configured and verified a real integration.

---

## Verification & Test Commands

### Backend

Run from apps/api with the required local test database available:

~~~powershell
python -m pytest -q
~~~

### Frontend

Run from apps/web:

~~~powershell
pnpm typecheck
pnpm lint
pnpm build
~~~

For PostgreSQL RLS, migrations, browser E2E, and backup/restore checks, follow [docs/TESTING.md](docs/TESTING.md). Do not treat unit-test success as a substitute for live database or provider verification.

---

## Deployment Notes

Dockerfiles for both services (apps/api/Dockerfile, apps/web/Dockerfile) and docker-compose.yml are included. Follow [docs/DEPLOYMENT.md](docs/DEPLOYMENT.md) and run the documented backup/restore verification before a live cutover.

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
