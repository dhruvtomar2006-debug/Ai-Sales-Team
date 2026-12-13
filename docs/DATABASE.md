# Database & Row Level Security (`docs/DATABASE.md`)

**Authoritative Spec:** [docs/SPEC.md](SPEC.md) §10

## Migrations (`apps/api/alembic/versions/`)
1. `0001_phase1_foundation.py` — Core multi-tenant relational schema, non-privileged `app_user` role, `ENABLE`/`FORCE ROW LEVEL SECURITY`, and `tenant_isolation_*` policies.
2. `0002_spec_v2_alignment.py` — Master Spec v2 additions (`tenant_memberships`, `lead_events`, `channel_consents`, `consent_log`, `webhook_events`, `cost_ledger`, `prompt_versions`, `eval_runs`, `sales_reports`, `kill_switches`, plus RLS & policies).
3. `0003_pgvector_and_rls_fix.py` — Enables `vector` (`pgvector`) extension, converts `knowledge_chunks.embedding` to `vector(384)`, sets `app.current_tenant_id` safely, and adds `WITH CHECK` clauses on all 39 tenant-scoped RLS policies.
4. `0004_supabase_auth_user_id.py` — Adds unique indexed `users.auth_user_id` to map Supabase Auth `auth.users.id` cleanly and makes `users.password_hash` nullable when Supabase GoTrue manages credentials.

## Tenant Isolation Mechanics
- **Admin vs Runtime Roles:** Alembic migrations run via `DATABASE_ADMIN_URL` (`postgres`). Application queries and tests run via `DATABASE_URL` (`app_user`, `rolsuper = false`, `rolbypassrls = false`).
- **Session Scoping:** SQLAlchemy `after_begin` sets `SET LOCAL app.current_tenant_id` inside each transaction (`apps/api/app/core/database.py`), cleared automatically at transaction end, while application queries also filter by `tenant_id`.
- **Verified Scope:** All 39 tenant-scoped tables enforce `ENABLE ROW LEVEL SECURITY` + `FORCE ROW LEVEL SECURITY` (`test_postgres_rls_live.py`).
