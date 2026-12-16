# Contributing to AI Sales Department

Thank you for helping improve AI Sales Department. Contributions must preserve tenant isolation, outbound safety, approval integrity, auditability, and mock-first development.

## Before you start
1. Read docs/SPEC.md, docs/SECURITY.md, and docs/TESTING.md.
2. Search existing issues and pull requests before starting.
3. Open an issue before significant features, schema changes, provider integrations, or changes to compliance and sending behavior.
4. Never commit .env files, credentials, tokens, customer data, real lead/contact data, or production logs. Use synthetic fixtures and safe placeholders.
5. Do not bypass tenant isolation, approval gates, can_send, budget limits, kill switches, suppression checks, or provider policy controls to make a test pass.

## Prerequisites
- Python 3.12+
- Node.js 20+
- pnpm 9.15.4 (as configured in CI)
- Docker for local PostgreSQL with pgvector

## Local setup
1. Copy .env.example to .env and set local-only values. Never commit .env.
2. Start PostgreSQL with pgvector:

    docker compose up -d postgres

3. Install backend dependencies and run migrations:

    cd apps/api
    python -m pip install -r requirements.txt
    alembic upgrade head
    python -m pytest -q

4. Install and validate the frontend:

    cd apps/web
    pnpm install --frozen-lockfile
    pnpm typecheck
    pnpm lint
    pnpm build

The CI workflow runs backend tests and frontend typecheck, lint, and production build. Some database integration tests require a local PostgreSQL/pgvector service; follow docs/TESTING.md for full verification.

## Safety and architecture requirements
Changes involving data access or automation must preserve, as applicable:
- Tenant-scoped queries and PostgreSQL Row-Level Security.
- Least-privilege role checks and server-side authorization.
- can_send decisions, approval gates, draft-version integrity, and idempotency.
- Global, tenant, channel, and campaign kill switches.
- Budget/provider limits, suppression lists, and deliverability safeguards.
- Human takeover and explicit authorization for outbound communications.
- Secret masking, PII minimization, and safe logging.
- Mock-first tests. Tests must not send real email, WhatsApp, SMS, or voice traffic.

Document new environment variables in .env.example using empty or obviously fake placeholders. Never add working credentials.

## Pull request expectations
- Link the relevant issue and explain the intended behavior.
- Add or update tests for behavior, security, tenant isolation, and failure paths.
- Include migration and rollback notes for schema changes.
- Update the specification and operational documentation.
- State which commands you ran and any checks you could not run.
- Confirm no secrets, real customer/lead data, or unrelated generated artifacts are included.
- Confirm that you have the right to submit the contribution under the repository's Apache License 2.0.

Changes to authentication, tenant isolation, outbound communication, approvals, or compliance controls require careful review. Maintainers may close changes that weaken safety guarantees or fall outside the project scope.

Under Section 5 of Apache License 2.0, contributions intentionally submitted for inclusion are licensed under that license unless a separate written agreement applies. This is not a copyright assignment.
