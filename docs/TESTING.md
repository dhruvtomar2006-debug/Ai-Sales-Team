# Testing Guide (`docs/TESTING.md`)

**Authoritative Spec:** [docs/SPEC.md](SPEC.md) §16 & §17

## Backend Suite (`apps/api`)
Run with local PostgreSQL + `pgvector` running (`docker compose up -d postgres`) and `.env` configured:

```powershell
cd apps/api
python -m pytest -v
```

Test modules covering Phases 1–10+ (`45 tests`):
- `test_50_agent_registry.py` — 50 agents, 4 managers, Spec v2 launch statuses, tool restrictions on lead-reading agents.
- `test_auth_and_isolation.py` — JWT auth, bcrypt, tenant isolation, Fernet credential encryption/masking.
- `test_company_brain.py` — `.txt`/`.docx` indexing, SHA-256 deduplication, cited search, tenant isolation.
- `test_control_layers.py` — `can_send`, approval gate workflow, suppression, budget caps.
- `test_director_and_runtime.py` — NL command parsing, missing-field prompts, runtime allowlist & prompt-injection audit logging.
- `test_health_startup_login_and_monitoring.py` — App lifespan syncs 50 agents, health check, daily plan, monitoring.
- `test_rls_sql_and_models.py` — 39 tenant-scoped tables RLS coverage, SQLite Alembic `0001`–`0005` upgrade/downgrade.
- `test_supabase_auth.py` — Supabase GoTrue JWT verification, HttpOnly access & refresh cookies, CSRF check, single-use refresh rotation, logout revocation.
- `test_step_b_controls_and_security.py` — 3-state `can_send`, India 10:00–21:00 IST window, 4-scope kill switches, 4 RBAC roles, auth rate limits, outbound safety, log scrubbing, `MockLLMProvider` Pydantic validation, `DirectorPlanValidator`, outbox polling worker.
- `test_postgres_rls_live.py` — Live PostgreSQL `app_user` non-superuser check, `FORCE ROW LEVEL SECURITY` on all 39 tables, `pgvector` operations, cross-tenant SELECT/INSERT/UPDATE/DELETE isolation, migration `0005`, and concurrent lead-lock atomicity.
- `test_phase2_step2_services.py` — CSV validation/dedup, atomic lead locking & stale recovery, draft edit approval invalidation, SHA-256 tamper protection, and mock vertical slice recovery.
- `test_phase2_step3_api.py` — Phase 2 API vertical slice, RBAC (`owner`/`manager`/`human_sdr`/`viewer`), cross-tenant `404` checks, kill-switch execution blocks, double-booking `409`, and workflow rate limits.
- `test_phase2_20_lead_simulation.py` — Full 20-lead end-to-end simulation per `docs/SPEC.md` §16.
- `test_batch1_phase3_phase4.py` — Phases 3–4 lead discovery, SSRF/robots.txt enrichment, dedup, 50-case golden evals, campaign builder, and daily planner.
- `test_batch2_phase5_phase6.py` — Phases 5–6 deliverability DNS/warm-up, HMAC webhook replay & auto-pause, human takeover, trilingual voice safety & 30-case golden eval, and Google Calendar booking.
- `test_batch3_phase7_phase8.py` — Phases 7–8 deal stages, owner Sales Closing approval (#38), Customer Handover (#50), tasks & escalations, revenue separation, alerts, dead-letter outbox replay, correlation IDs, and DPDP/GDPR export & erasure.
- `test_batch4_phase9_full_system.py` — Phase 9 concurrency, prompt-injection & worker recovery stress suite.
- `test_batch4_batch5_phase9_phase10.py` — Phase 9 Pilot KPIs + Phase 10+ WhatsApp/SMS DLT, subscription plan upgrades, and white-label tenant branding.

## PostgreSQL Backup & Restore Verification
```powershell
python scripts/backup_restore_verify.py --container ai-sales-postgres --db ai_sales_dept
```

## Frontend & Playwright Verification (`apps/web`)
```powershell
cd apps/web
pnpm run typecheck
pnpm run lint
pnpm run build
python e2e/run_phase2_e2e.py
```
Playwright E2E exercises `/auth`, `/onboarding`, `/company-brain`, `/leads` (CSV error + valid import + qualification + timeline), `/emails` (edit invalidating approval + send block + idempotent replay), `/approvals` (draft inspect + approve & send mock), `/inbox` (reply classification + unsubscribe suppression), `/meetings` (booking + `409` double-booking conflict), `/deals`, `/analytics` (real vs `MOCK_SIMULATION_ONLY` separation), mobile drawer responsiveness (`390x844`), `viewer` RBAC, and Tenant B cross-tenant isolation.
