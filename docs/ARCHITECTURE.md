# Architecture (`docs/ARCHITECTURE.md`)

**Authoritative Spec:** [docs/SPEC.md](SPEC.md) §4

## Modular Monolith Stack
- **Frontend (`apps/web`):** Next.js 14 App Router, TypeScript, Tailwind CSS, TanStack React Query, Lucide icons, Recharts.
- **Backend (`apps/api`):** Python 3.12, FastAPI, Pydantic v2, SQLAlchemy 2.0, Alembic.
- **Database:** PostgreSQL 16 with `pgvector` (`Vector(1536)` embeddings), non-privileged `app_user` runtime connections, `FORCE ROW LEVEL SECURITY` on all 39 tenant-scoped tables.
- **Coordinator & Agent Runtime:** `AISalesDirector` parses natural-language commands into JSON, validated deterministically by `DirectorPlanValidator` before persisting drafts/approvals. One shared `AgentRuntime` executes agent definitions from `agent_definitions` (`registry.py`), using versioned prompts under `apps/api/prompts/v1.0.0/`.
- **Deterministic Gates:** Every external side effect passes through `ComplianceGuard.can_send`, `ApprovalGate`, and `BudgetGovernor`. LLMs suggest JSON only and have no direct send/call/delete tools.
- **Event & Background Execution:** Phase 1 uses the relational `outbox_events` table and `outbox_worker.py` polling worker. Celery + Redis and Tier 2 DLQ/distributed locks are deferred to Phase 8.
