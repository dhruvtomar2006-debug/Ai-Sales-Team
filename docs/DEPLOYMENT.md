# Deployment Guide (`docs/DEPLOYMENT.md`)

**Authoritative Spec:** [docs/SPEC.md](SPEC.md) §14, §17 & §19

## Local & Container Architecture
- [docker-compose.yml](../docker-compose.yml) defines:
  - `postgres` (`pgvector/pgvector:pg16`, port `5433` host -> `5432` container)
  - `api` ([apps/api/Dockerfile](../apps/api/Dockerfile), Python 3.12 + `uvicorn`)
  - `web` ([apps/web/Dockerfile](../apps/web/Dockerfile), Node 22 + `pnpm start`)

## Pre-Production Checklist (Required Before Any Live Prospect Data / Phase 8)
1. Provision managed Supabase Postgres (with `pgvector`) and apply Alembic `0001`–`0003` using admin credentials; run runtime API/worker strictly with non-privileged `app_user`.
2. Replace all development placeholder secrets (`JWT_SECRET_KEY`, `CREDENTIALS_ENCRYPTION_KEY`, DB passwords) and restrict `CORS_ORIGINS` to your production frontend origin.
3. Configure HTTPS/TLS termination, automated PostgreSQL backups + verified restore drill (Phase 8), and legal review of country compliance starter rules.
4. Keep `DEFAULT_OPERATING_MODE=draft_and_approve` and external providers disabled/mocked until Phase 3–6 exit criteria pass.
