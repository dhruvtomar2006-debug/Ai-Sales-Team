# AI Sales Department

A coordinated, real-data-first, multi-tenant AI sales operating system built around **1 Central AI Sales Director**, **4 Specialist Departments**, **50 Specialist Agents**, **6 Control-Layer Capabilities**, **1 Shared Company Brain**, and **1 Shared Internal CRM**.

> **Current Build Phase:** Phase 1 — Backend Foundation (Verified & Audited; Frontend UI & Phase 2 paused pending approval)  
> **Audit Report:** [Phase 1 Audit Status](docs/PHASE1_AUDIT_STATUS.md) | **Blueprint:** [implement.md](implement.md) | **Agent Governance:** [CLAUDE.md](CLAUDE.md)

## Architecture Overview

- **Backend (`apps/api`):** Python 3.12, FastAPI, Pydantic v2, SQLAlchemy 2.0, Alembic
- **Frontend (`apps/web`):** Next.js App Router, TypeScript, Tailwind CSS, React Query, Recharts
- **Database:** PostgreSQL / Supabase with Row Level Security (RLS) and non-privileged app DB access
- **Control Layers:** AI Sales Director, Company Brain, Compliance Guard (`can_send` + Global Kill Switch), Budget & Rate Governor, Human Approval Gate (5 operating modes), Monitoring & Recovery

## Quick Start (Local Development)

1. Copy `.env.example` to `.env` and configure secrets (`JWT_SECRET_KEY`, `CREDENTIALS_ENCRYPTION_KEY`, `DATABASE_URL`).
2. Start PostgreSQL (or full stack) via Docker Compose:
   ```bash
   docker compose up -d postgres
   ```
3. Run Alembic migrations and start the API:
   ```bash
   cd apps/api
   alembic upgrade head
   uvicorn app.main:app --reload --port 8000
   ```
4. Start the Frontend:
   ```bash
   cd apps/web
   pnpm install
   pnpm dev
   ```

## Running Tests

```bash
cd apps/api
pytest -v
```

## Documentation Index

- [Product Spec](docs/PRODUCT_SPEC.md)
- [Architecture](docs/ARCHITECTURE.md)
- [Database & RLS](docs/DATABASE.md)
- [API Reference](docs/API.md)
- [50 Specialist Agents](docs/AGENTS.md)
- [Departments](docs/DEPARTMENTS.md)
- [Workflows](docs/WORKFLOWS.md)
- [Integrations](docs/INTEGRATIONS.md)
- [Security](docs/SECURITY.md)
- [Compliance](docs/COMPLIANCE.md)
- [Testing](docs/TESTING.md)
- [Deployment](docs/DEPLOYMENT.md)
- [User Guide](docs/USER_GUIDE.md)
