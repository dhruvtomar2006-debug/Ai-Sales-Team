# Security Controls (`docs/SECURITY.md`)

**Authoritative Spec:** [docs/SPEC.md](SPEC.md) §5

## Implemented & Verified Phase 1 Controls
- **Authentication & Shared Workspace Model (`AUTH_PROVIDER=supabase` default):** Supports Supabase GoTrue authentication (HS256 via `SUPABASE_JWT_SECRET` or JWKS verification via `SUPABASE_URL`, zero silent fallback to local JWTs). Explicit `AUTH_PROVIDER=local_jwt` is strictly restricted to `APP_ENV=development|test` and raises a startup error in production. Public `/register`, `/login`, and `/bootstrap-workspace` routes enforce sliding-window IP/email rate limiting (`apps/api/app/core/rate_limit.py`).
- **HttpOnly Session Cookies & CSRF Protection:** Sessions bind into an `HttpOnly`, `SameSite=Lax` cookie (`Secure=true` in production) with zero JWTs stored in browser `localStorage`. Cookie-authenticated mutating requests (`POST/PUT/PATCH/DELETE`) require `X-Requested-With: XMLHttpRequest`.
- **Supabase Key Separation:** `SUPABASE_SERVICE_ROLE_KEY` and `SUPABASE_JWT_SECRET` are strictly backend-only and never exposed to `apps/web` (`NEXT_PUBLIC_*` exposes only `SUPABASE_URL` and `SUPABASE_ANON_KEY`).
- **Four-Role RBAC (`dependencies.py`):** Least-privilege dependency guards (`require_owner`, `require_manager_or_owner`, `require_operator`, `get_auth_context`).
- **Tenant Isolation:** Non-privileged PostgreSQL role `app_user` (`rolsuper=false`, `rolbypassrls=false`), per-transaction `app.current_tenant_id`, `FORCE ROW LEVEL SECURITY` on all 39 tenant-scoped tables, and application `tenant_id` filtering across API, workers, and Company Brain retrieval.
- **Untrusted Content & Prompt-Injection Defense (`sanitization.py`, `agent_runtime.py`):** Lead replies and web content are treated strictly as data; lead-reading agents (`company_enrichment`, `personalization`, `reply_classification`) are restricted from send/export/admin tools; injection payloads are flagged and audited.
- **Outbound Safety & Log Scrubbing (`sanitization.py`):** Checks prevent leaking secrets, private keys, or cross-lead PII in outbound text and scrub secrets/emails before logging.
- **Credential Encryption:** Provider API secrets are encrypted with Fernet at rest and returned masked on `GET /api/v1/providers`.
- **Frontend XSS Hygiene (`apps/web`):** Zero `dangerouslySetInnerHTML`/`innerHTML`/`eval` sinks, Next.js security headers (`X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, `Referrer-Policy`), and server cookie clearing + `queryClient.clear()` executed on logout. Phase 8 adds strict CSP headers and automated PostgreSQL backup restore drills.
