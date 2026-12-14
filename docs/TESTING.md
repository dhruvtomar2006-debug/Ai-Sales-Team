# Testing Guide (`docs/TESTING.md`)

**Authoritative Spec:** [docs/SPEC.md](SPEC.md) §16 & §17

## Backend Suite (`apps/api`)
Run with local PostgreSQL + `pgvector` running (`docker compose up -d postgres`) and `.env` configured:

```powershell
cd apps/api
python -m pytest -v
```

Test modules verified in Phase 1 (`25 passed, 0 failed`):
- `test_50_agent_registry.py` — 50 agents, 4 managers, Spec v2 launch statuses, tool restrictions on lead-reading agents.
- `test_auth_and_isolation.py` — JWT auth, bcrypt, tenant isolation, Fernet credential encryption/masking.
- `test_company_brain.py` — `.txt`/`.docx` indexing, SHA-256 deduplication, cited search, tenant isolation.
- `test_control_layers.py` — `can_send`, approval gate workflow, suppression, budget caps.
- `test_director_and_runtime.py` — NL command parsing, missing-field prompts, runtime allowlist & prompt-injection audit logging.
- `test_health_startup_login_and_monitoring.py` — App lifespan syncs 50 agents, health check, daily plan, monitoring.
- `test_rls_sql_and_models.py` — 39 tenant-scoped tables RLS coverage, SQLite Alembic `0001`–`0004` upgrade/downgrade.
- `test_supabase_auth.py` — Supabase GoTrue JWT verification (fail-closed production enforcement, zero fallback to `local_jwt`, HttpOnly access & refresh cookies, CSRF check, single-use refresh rotation, immediate logout token revocation, multi-tenant isolation, GoTrue provisioning & logout).
- `test_step_b_controls_and_security.py` — 3-state `can_send`, India 10:00–21:00 IST window, 4-scope kill switches, 4 RBAC roles, auth rate limits, outbound safety, log scrubbing, `MockLLMProvider` Pydantic validation, `DirectorPlanValidator`, outbox polling worker.
- `test_postgres_rls_live.py` — Live PostgreSQL `app_user` non-superuser check, `FORCE ROW LEVEL SECURITY` on all 39 tables, `pgvector` operations, and cross-tenant SELECT/INSERT/UPDATE/DELETE isolation across API, workers, and Company Brain retrieval.

## Frontend Verification (`apps/web`)
```powershell
cd apps/web
pnpm typecheck
pnpm lint
pnpm build
```
End-to-end Playwright verification exercises `/auth`, dashboard live counts, onboarding, Command Center plan preview, 50-agent filters, Company Brain upload/search, Approval Center decisions, `can_send` + kill switches, audit logs, future-phase empty states, and responsive mobile drawer navigation.
