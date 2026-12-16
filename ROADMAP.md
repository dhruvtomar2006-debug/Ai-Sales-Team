# AI Sales Department Roadmap

This roadmap is directional. It does not promise delivery dates or imply that every integration is production-enabled. Check [docs/SPEC.md](docs/SPEC.md), provider status, and the deployment guide for the current source of truth.

## Current focus
- Preserve tenant isolation, row-level security, and least-privilege database access.
- Keep outbound actions governed by approval, policy, budget, and kill-switch controls.
- Make mock-mode development and automated verification reliable for contributors.

## Near-term
- [ ] Publish an end-to-end architecture diagram for the Sales Director, four departments, specialist agents, shared company brain, CRM, and control layer.
- [ ] Add focused integration tests for approval-version integrity and send blocking.
- [ ] Expand tenant-isolation tests for representative CRM and campaign workflows.
- [ ] Document provider adapter contracts and mock-to-live configuration boundaries.
- [ ] Add operational runbooks for queue recovery, failed jobs, and safe shutdown.

## Later
- [ ] Improve evaluation coverage for lead quality, outreach relevance, and call outcomes.
- [ ] Add repeatable performance and load-test scenarios.
- [ ] Expand contributor-friendly tasks for frontend, backend, integrations, and documentation.

## Safety constraints for contributions
Changes affecting sending, tenant data, authentication, approvals, compliance, budgets, or provider credentials must include relevant tests and preserve fail-closed behavior. Do not use real customer data or live outbound providers in tests.

## Contributing
See [CONTRIBUTING.md](CONTRIBUTING.md) for environment setup, test commands, and pull request expectations. Discuss large changes in an issue before implementation.
