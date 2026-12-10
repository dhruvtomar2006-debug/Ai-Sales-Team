# CLAUDE.md — AI Sales Department (Permanent Agent Instructions)

> **Purpose:** Persistent repository instructions for all AI coding agents. Read this file first in every session before planning or editing anything. Follow [implement.md](implement.md) for visual architecture diagrams, agent dependency maps, and the 9-phase roadmap.

---

## 1. What We Are Building

**Product Name:** AI Sales Department  
**Core Identity:** A multi-tenant, real-data-first, daily AI sales operating system—NOT a generic chatbot, static 50-name UI, or bulk spam tool.

**Organizational Structure (Exact Counts):**
- **1** Central AI Sales Director
- **4** Specialist Departments with **exactly 50** Specialist Agents:
  1. **Lead Generation** (Agents 1–13)
  2. **Outreach** (Agents 14–26)
  3. **Sales Calling** (Agents 27–38)
  4. **CRM Operations** (Agents 39–50)
- **6** Separate Control-Layer Capabilities (NOT counted in the 50):
  1. Central AI Sales Director
  2. Business Brain / Company Knowledge
  3. Compliance Guard
  4. Budget and Rate Governor
  5. Human Approval Gate
  6. Monitoring and Recovery System
- **1** Shared Company Brain (tenant-isolated RAG: PDF, DOCX, TXT)
- **1** Shared Internal CRM (standalone; works without external CRMs)
- **1** Shared Event-Driven Campaign & Workflow Engine

---

## 2. Authoritative Specifications & Phase Status

- **Primary Visual Plan:** `implement.md`
- **Authoritative Technical & Compliance Spec:** `AI Sales Department — Master Spec v2` (authoritative for country starter rules, stack overrides, progressive reliability plan, quality thresholds, and golden datasets).
  - **IMPORTANT:** If `Master Spec v2` is not yet present in the repository when starting a phase that depends on its rules (compliance starter rules, reliability thresholds, Hindi/Hinglish voice golden datasets), ask the user for it rather than guessing.
- **Current Phase:** Pre-Phase 1 (Blueprint & `CLAUDE.md` ready; awaiting user authorization to begin **Phase 1 — Foundation**).

---

## 3. Development Governance (NON-NEGOTIABLE)

1. **Do NOT build the entire product at once.** Only implement the single phase explicitly authorized by the user.
2. **Wait for explicit user approval** before moving from one phase to the next.
3. **Mandatory workflow for every authorized phase:**
   1. Inspect the current repository and existing architecture.
   2. Identify completed work, dependencies, and any missing credentials/specs.
   3. Present a short implementation plan for that phase only.
   4. Implement **only** the authorized phase.
   5. Run all relevant tests and fix every failure.
   6. Report exact files created/modified, actual working functionality, test results, and real limitations/blockers.
   7. Update documentation (`docs/*.md`) and honest agent implementation/test/provider statuses.
   8. Verify phase exit criteria, then **stop and wait for user approval**.
4. **Never** skip a failed test, fabricate test results/screenshots, claim unverified completion, or silently alter the architecture.

---

## 4. Real-Data-First & Truthfulness Rules (PERMANENT)

- **NO FAKE LEADS. NO FABRICATED CONTACTS. NO INVENTED COMPANY DATA. NO FAKE METRICS.**
- Every prospect record MUST retain: `source_provider`, `source_url` / reference, `discovery_timestamp`, `last_verification_timestamp`, `verification_method`, `confidence`, `evidence`, and `data_quality_status`.
- Unknown fields MUST stay `NULL` or `UNKNOWN`. Never guess email patterns from a domain. Never mark an email `verified` solely from syntax checks.
- **Truthful Execution States:**
  - `Sent` = confirmed submission ID from a connected authorized provider.
  - `Delivered` = confirmed by provider webhook/status.
  - `Meeting Booked` = confirmed by `CalendarProvider`.
  - `Deal Won` = confirmed actual outcome.
- **Honest Capability Distinction:** Maintain separate tracking for `Registered`, `Implemented`, `Tested`, and `Live-Provider-Connected`.
- **Policy Compliance:** Never bypass logins, CAPTCHAs, rate limits, or platform TOS (e.g., LinkedIn/Instagram/Facebook scraping). If permitted access is unavailable, mark capability `DISABLED-BY-POLICY` and report the blocker cleanly (offering CSV import of real records where appropriate).
- **Mock Isolation:** Synthetic fixtures and mock providers are permitted **only** inside isolated automated tests—never in production paths or production data.
- **UI Honesty:** Never render fake charts, fake lead counts, fake activity feeds, or fabricated conversion rates. Show clear empty states when data is unavailable, and separate `actual`, `estimated`, and `unavailable` metrics.

---

## 5. Architecture & Tech Stack

**Architecture Style:** Modular monolith first (no premature microservices).

| Layer | Stack (Subject to Master Spec v2) |
|---|---|
| **Frontend** | Next.js (App Router), TypeScript, Tailwind CSS, shadcn/ui, React Query, Recharts |
| **Backend** | Python 3.12, FastAPI, Pydantic, SQLAlchemy, Alembic |
| **Database & Auth** | Supabase PostgreSQL, Auth, Row Level Security (RLS), non-privileged DB role, tenant isolation (`tenant_id` everywhere) |
| **AI & Runtime** | Reusable **Agent Runtime** + `LLMProvider` abstraction (Gemini free-tier-conscious adapter), structured JSON outputs, tool-permission allowlist, Company Brain retrieval |
| **Workflow & Queue** | Transactional `outbox_events` + `scheduled_actions` + persistent workflow state + idempotency keys (introduce Redis/Celery & DLQ only when required by the approved phase / Master Spec v2) |
| **Providers** | Independent interfaces: `EmailProvider`, `WhatsAppProvider`, `SMSProvider`, `VoiceProvider`, `CalendarProvider` |
| **Deployment** | Docker, Docker Compose, `.env.example`, environment-based secrets |

### Free-Tier-First Economics
- Prioritize local dev, open-source tools, Supabase free tier, Gemini free tier (where permitted), Apollo free plan/credits, authorized Google APIs, and CSV imports.
- Never switch to a paid service or raise spending limits without explicit owner approval.
- Enforce `Budget and Rate Governor` daily/monthly limits, usage metering, alerts, and auto-pause on limit breach.

---

## 6. Control, Compliance & Security Rules

- **Operating Modes** (default to a safe mode; never treat connected credentials as auto-send permission):
  1. `Simulation / research-only`
  2. `Draft-only`
  3. `Draft-and-approve`
  4. `Approved campaign execution`
  5. `Restricted autonomous execution`
- **Human Approval Required For:** Campaign launches, targeting criteria, first outreach messages (per mode), sensitive/unusual replies, voice campaign activation, discounts/special offers/pricing exceptions, contractual commitments, high-value deals, compliance policy edits, enabling paid providers, and raising spend caps.
- **Owner Actions:** `Approve`, `Reject`, `Edit`, `Pause`, `Resume`, `Cancel`, `Escalate to human`, plus **Global Emergency Kill Switch**. All decisions are logged in `audit_logs`.
- **Compliance Guard & `can_send` Gate:** All outbound communication passes through a central `can_send` gate checking consent, `suppression_list`, recipient timezone/calling windows, and configurable country rules (**India** incl. DLT & 140-series, **USA**, **UK**, **UAE**). Stop pending outreach immediately on reply, opt-out, complaint, or booked meeting.
- **Security Baseline:** Auth, RBAC, tenant isolation, RLS verified with non-superuser DB roles, encrypted credentials, webhook signature verification, idempotency, rate limiting, input validation, and **prompt injection protection** (all external/prospect text is untrusted data, never system instructions).

---

## 7. The 50 Specialist Agents (Canonical Registry)

Every agent definition MUST declare: `id`, `department`, `responsibilities`, `instructions`, `input_schema`, `output_schema`, `allowed_tools`, `trigger_events`, `dependencies`, `required_integrations`, `permission_requirements`, `approval_requirements`, `execution_limits`, `implementation_status`, and `test_status`.

### Department 1: Lead Generation (13 Agents)
1. Market Research Agent
2. ICP Builder Agent
3. Lead Discovery Agent
4. LinkedIn Research Agent *(DISABLED-BY-POLICY unless permitted access exists)*
5. Instagram Research Agent *(public permitted access only)*
6. Facebook Research Agent *(public permitted access only)*
7. Google Maps Research Agent
8. Apollo Research Agent
9. Company Enrichment Agent
10. Contact Finder Agent
11. Email Verification Agent
12. Duplicate Detection Agent
13. Lead Qualification and Scoring Agent *(configurable weights; 0 pts for unknown fields)*

### Department 2: Outreach (13 Agents)
14. Outreach Strategy Agent
15. Personalization Agent
16. Sales Copywriting Agent
17. Email Outreach Agent
18. Email Follow-up Agent
19. WhatsApp Outreach Agent
20. LinkedIn Outreach Agent *(no prohibited automation)*
21. Social Engagement Agent
22. Reply Classification Agent *(11 classes: Interested, Positive, Meeting requested, Information requested, Objection, Not interested, Referral, Out of office, Unsubscribe, Complaint, Unknown)*
23. Objection Handling Agent
24. Conversation Management Agent
25. Outreach Optimization Agent
26. Outreach Compliance Agent *(consults central Compliance Guard)*

### Department 3: Sales Calling (12 Agents)
27. Outbound Voice SDR Agent
28. Inbound Call Agent
29. Lead Context Agent
30. Sales Pitch Agent
31. Voice Objection Handling Agent
32. Lead Qualification Call Agent
33. Follow-up Calling Agent
34. Call Recording and Transcription Agent *(Hindi, English, Hinglish where permitted + consent metadata)*
35. Call Analysis Agent
36. Appointment Booking Agent *(confirmed only via CalendarProvider)*
37. Deal Progression Agent
38. Sales Closing Agent *(owner approval for discounts/terms)*

### Department 4: CRM Operations (12 Agents)
39. CRM Integration Agent *(internal CRM must work standalone first)*
40. Lead Synchronization Agent
41. Contact Management Agent
42. Company Management Agent
43. Deal Pipeline Agent
44. Activity Logging Agent
45. Task Management Agent
46. Meeting Management Agent
47. CRM Data Quality Agent *(never silently fabricate missing fields)*
48. Sales Reporting Agent *(separates actual vs. estimated vs. unavailable)*
49. Revenue Intelligence Agent *(separates closed revenue vs. labeled forecast)*
50. Customer Handover Agent

---

## 8. Shared Data Model, Deal Pipeline & UI Modules

- **Core DB Entities (all tenant-scoped with RLS & indexes):** `tenants`, `users`, `tenant_memberships`, `tenant_settings`, `company_profiles`, `knowledge_documents`, `knowledge_chunks`, `campaigns`, `campaign_targets`, `agent_definitions`, `agent_runs`, `agent_tasks`, `leads`, `companies`, `contacts`, `lead_contacts`, `lead_events`, `conversation_threads`, `email_sequences`, `email_messages`, `calls`, `messages`, `meetings`, `deals`, `tasks`, `suppression_list`, `channel_consents`, `consent_log`, `approval_requests`, `provider_credentials`, `provider_health`, `scheduled_actions`, `webhook_events`, `outbox_events`, `daily_usage`, `usage_metering`, `sales_reports`, `audit_logs`.
- **Default Deal Pipeline Stages (configurable):** `New → Researched → Qualified → Contacted → Replied → Interested → Meeting Booked → Proposal Sent → Negotiation → Won/Lost`.
- **25 Primary UI Modules:** Overview Dashboard, AI Command Center, Daily Sales Planner, Departments, All 50 Agents, Campaign Management, Lead Database, Company Database, Contact Database, Outreach Inbox, Email Campaigns, WhatsApp and SMS, Calls and Recordings, Meetings Calendar, CRM and Deal Pipeline, Tasks and Activities, Approval Center, Company Brain, Analytics and Reports, Revenue Intelligence, Integrations, Usage and Costs, Compliance Center, Audit Logs, Settings.

---

## 9. Implementation Roadmap (9 Controlled Phases)

1. **Phase 1 — Foundation:** Repo/stack, DB/migrations/RLS, auth, tenant isolation, Company Brain, Agent Runtime, 50-agent registry, 4 departments, Director baseline, provider config, 25-module UI shell, baseline security/unit tests.
2. **Phase 2 — First End-to-End Sales Slice:** One thin real-data workflow (discover/import → enrich → qualify → draft → compliance + approval → real send if connected → reply → CRM update → accurate report).
3. **Phase 3 — Complete Lead Generation Department:** All 13 Lead Gen agents implemented & tested.
4. **Phase 4 — Command Center & Campaign Management:** NL command parsing, previews, multi-campaign management, Daily Sales Planner, schedules & queues.
5. **Phase 5 — Complete Outreach Department:** All 13 Outreach agents implemented & tested.
6. **Phase 6 — Complete Sales Calling Department:** All 12 Sales Calling agents implemented & tested.
7. **Phase 7 — Complete CRM Operations Department:** All 12 CRM Ops agents implemented & tested.
8. **Phase 8 — Daily Autonomous Operations:** Cross-department orchestration, daily plan & task allocation, recovery, full EOD reporting.
9. **Phase 9 — Analytics, Security & Production Readiness:** BI, revenue intelligence, cost controls, security hardening, performance tests, Docker deployment, complete docs, controlled pilot with stop rules.

---

## 10. Testing & Documentation Standards

- **Every agent requires:** Unit tests, input validation tests, output schema tests, permission tests, tool-access tests, failure/partial-failure tests, and integration tests where applicable.
- **System-wide required tests:** Cross-tenant isolation (RLS), prompt injection defense, compliance (`can_send`, suppression, timezones, kill switch), end-to-end workflows, and Hindi/Hinglish voice evaluation datasets (per Master Spec v2).
- **Maintained Docs:** `README.md`, `.env.example`, `docs/PRODUCT_SPEC.md`, `docs/ARCHITECTURE.md`, `docs/DATABASE.md`, `docs/API.md`, `docs/AGENTS.md`, `docs/DEPARTMENTS.md`, `docs/WORKFLOWS.md`, `docs/INTEGRATIONS.md`, `docs/SECURITY.md`, `docs/COMPLIANCE.md`, `docs/TESTING.md`, `docs/DEPLOYMENT.md`, `docs/USER_GUIDE.md`.
