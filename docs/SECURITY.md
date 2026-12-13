# Security Controls (`docs/SECURITY.md`)

**Authoritative Spec:** [docs/SPEC.md](SPEC.md) §5

## Implemented & Verified Phase 1 Controls
- **Authentication & Shared Workspace Model:** Bcrypt password hashing + HS256 JWT bearer authentication; `POST /api/v1/auth/register` initializes a new company tenant + owner, and `POST /api/v1/auth/members` allows the owner to provision team members (`owner`, `manager`, `human_sdr`, `viewer`). Public `/register` and `/login` routes enforce sliding-window IP/email rate limiting (`apps/api/app/core/rate_limit.py`).
- **Four-Role RBAC (`dependencies.py`):** Least-privilege dependency guards (`require_owner`, `require_manager_or_owner`, `require_operator`, `get_auth_context`).
- **Tenant Isolation:** Non-privileged PostgreSQL role `app_user` (`rolsuper=false`, `rolbypassrls=false`), per-transaction `app.current_tenant_id`, `FORCE ROW LEVEL SECURITY` on all 39 tenant-scoped tables, and application `tenant_id` filtering across API, workers, and Company Brain retrieval.
- **Untrusted Content & Prompt-Injection Defense (`sanitization.py`, `agent_runtime.py`):** Lead replies and web content are treated strictly as data; lead-reading agents (`company_enrichment`, `personalization`, `reply_classification`) are restricted from send/export/admin tools; injection payloads are flagged and audited.
- **Outbound Safety & Log Scrubbing (`sanitization.py`):** Checks prevent leaking secrets, private keys, or cross-lead PII in outbound text and scrub secrets/emails before logging.
- **Credential Encryption:** Provider API secrets are encrypted with Fernet at rest and returned masked on `GET /api/v1/providers`.
- **Frontend Session & XSS Hygiene (`apps/web`):** Zero `dangerouslySetInnerHTML`/`innerHTML`/`eval` sinks, Next.js security headers (`X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, `Referrer-Policy`), and `queryClient.clear()` executed on logout and authentication switches. *Phase 1 note:* Bearer JWT tokens are stored in `localStorage` to match FastAPI token endpoints; Phase 8 hardening covers `httpOnly` cookie / Supabase session migration and automated backup restore drills.
