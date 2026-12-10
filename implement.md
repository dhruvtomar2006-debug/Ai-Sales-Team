# AI Sales Department — Master Implementation Plan & Visual Blueprint

> **Document Purpose:** Visual & architectural implementation plan for the **AI Sales Department** (1 Central AI Sales Director + 4 Departments + 50 Specialist Agents + 6 Control-Layer Capabilities).
> **Status:** Pre-Phase 1 Blueprint (No application code has been written yet).
> **Note on Master Spec v2:** `AI Sales Department — Master Spec v2` is not yet present in this workspace. Sections marked *(Pending Master Spec v2)* will be aligned once Master Spec v2 is provided before Phase 1 execution.

---

## 1. Product Vision & Non-Negotiable Principles

**AI Sales Department** is a coordinated, multi-tenant daily sales operating system—not a static 50-name dashboard, generic chatbot, or bulk spammer.

| Principle | What It Means in Practice |
|---|---|
| **Real-Data-First** | Zero fabricated leads, zero guessed emails, zero fake metrics. Every prospect stores `provider`, `source_url`, `retrieved_at`, `verified_at`, `verification_method`, `confidence`, and `evidence`. Unknown fields remain `NULL` or `UNKNOWN`. |
| **Truthful Execution** | Sent = provider-accepted ID; Delivered = provider webhook; Booked = calendar confirmation; Won = explicit confirmation. Mock providers exist **only** inside isolated automated tests. |
| **Honest Capability Statuses** | Every agent tracks separate `Registered`, `Implemented`, `Tested`, and `Live-Provider-Connected` states. Prohibited scraping (e.g., unauthorized LinkedIn automation) is explicitly marked `DISABLED-BY-POLICY`. |
| **Owner Control & Safety** | Safe default operating modes (`Draft-and-Approve` / `Simulation`), central `can_send` compliance gate, global emergency kill switch, and full audit logs. |
| **Free-Tier-First Economics** | Modular monolith architecture, local dev + open-source stack, free-tier APIs/credits, CSV import support, and strict budget caps—never auto-upgrading to paid tiers without owner approval. |

---

## 2. High-Level System Architecture

```mermaid
flowchart TD
    Owner["Human Owner / Sales Director (Browser UI - 25 Modules)"] -->|"Next.js App Router + TypeScript + Tailwind + shadcn/ui + React Query + Recharts"| API["FastAPI Modular Monolith (Python 3.12 + Pydantic + SQLAlchemy)"]

    subgraph ControlLayer["6 Control-Layer Capabilities (Non-Agent)"]
        Director["1. Central AI Sales Director (NL Parser + Planner)"]
        Brain["2. Company Brain (PDF/DOCX/TXT Tenant RAG)"]
        Compliance["3. Compliance Guard (can_send + Kill Switch + Country Rules)"]
        Governor["4. Budget & Rate Governor (Quotas + Cost Caps)"]
        Approval["5. Human Approval Gate (Approve/Reject/Edit/Pause)"]
        Recovery["6. Monitoring & Recovery (Outbox + Retries + Audit)"]
    end

    API --> Director
    API --> Approval
    Director --> Brain
    Director --> Compliance
    Director --> Governor
    Director --> Recovery

    subgraph Runtime["Reusable Agent Runtime (Structured I/O + Tool Allowlist + Injection Guard)"]
        Dept1["Dept 1: Lead Generation (Agents 1-13)"]
        Dept2["Dept 2: Outreach (Agents 14-26)"]
        Dept3["Dept 3: Sales Calling (Agents 27-38)"]
        Dept4["Dept 4: CRM Operations (Agents 39-50)"]
    end

    Director --> Runtime
    Runtime --> Compliance
    Runtime --> Governor
    Runtime --> Approval
    Runtime --> Recovery

    subgraph DataLayer["Data & Event Persistence (Supabase PostgreSQL + RLS)"]
        DB[("Tenant-Isolated CRM & State DB (36+ Core Tables)")]
        Outbox[("Outbox Events & Scheduled Actions")]
    end

    Runtime --> DB
    Runtime --> Outbox
    Recovery --> Outbox

    subgraph Providers["Independent Provider Interfaces (Plug-in Adapters)"]
        P1["Lead Sources (Apollo / Google Places / Official Web / CSV)"]
        P2["LLMProvider (Gemini Adapter)"]
        P3["EmailProvider & Verifier"]
        P4["WhatsAppProvider & SMSProvider"]
        P5["VoiceProvider (Calls + Hindi/English/Hinglish STT)"]
        P6["CalendarProvider & External CRM Sync"]
    end

    Dept1 --> P1
    Runtime --> P2
    Dept2 --> P3
    Dept2 --> P4
    Dept3 --> P5
    Dept3 --> P6
    Dept4 --> P6
```

---

## 3. Organizational Blueprint (1 Director + 6 Controls + 4 Departments / 50 Agents)

```mermaid
flowchart LR
    Owner["Human Owner"] --> Director["Central AI Sales Director"]

    Director --> Controls["6 Control Layers: Brain, Compliance, Budget, Approval, Monitoring, Director"]

    Director --> D1["Dept 1: Lead Generation (13 Agents)"]
    Director --> D2["Dept 2: Outreach (13 Agents)"]
    Director --> D3["Dept 3: Sales Calling (12 Agents)"]
    Director --> D4["Dept 4: CRM Operations (12 Agents)"]

    D1 -->|"lead.qualified"| D2
    D2 -->|"lead.interested"| D3
    D1 -->|"events"| D4
    D2 -->|"events"| D4
    D3 -->|"events"| D4
    D4 -->|"insights & reports"| Director
```

---

## 4. Complete 50-Agent Master Map

Every agent runs on the **shared Agent Runtime** with a formal contract: `id`, `department`, `responsibilities`, `instructions`, `input_schema`, `output_schema`, `allowed_tools`, `trigger_events`, `dependencies`, `required_integrations`, `permission_requirements`, `approval_requirements`, `execution_limits`, `implementation_status`, and `test_status`.

### Department 1 — Lead Generation (Agents 1–13)
*Objective: Produce evidence-backed, deduplicated, verified, and transparently scored prospects.*

| # | Agent | Core Role | Dependencies | Tools / Integrations | Outputs & Events |
|---:|---|---|---|---|---|
| 1 | **Market Research Agent** | Research target industries, segments, trends, and geographies with citations | Company Brain | Permitted market/web search, `LLMProvider` | Market report & segments (`research.started`) |
| 2 | **ICP Builder Agent** | Define mandatory/preferred ICP attributes & exclusion criteria | Agent 1, Company Brain | Structured `LLMProvider` | Structured ICP schema |
| 3 | **Lead Discovery Agent** | Find real companies matching ICP from permitted directories/sites | Agent 2, Agent 12 rules | Permitted directory APIs, official site reader | Candidate companies (`company.discovered`) |
| 4 | **LinkedIn Research Agent** | Research permitted public professional info (else `DISABLED-BY-POLICY`) | Agent 2/3, Compliance Guard | Authorized LinkedIn/search API only | Public profile refs + confidence |
| 5 | **Instagram Research Agent** | Research permitted public business profiles & public contact refs | Agent 2/3, Compliance Guard | Authorized Meta/public API only | Category, bio, public contact refs |
| 6 | **Facebook Research Agent** | Research permitted public business pages & official contact refs | Agent 2/3, Compliance Guard | Authorized Graph public access only | Page metadata + source evidence |
| 7 | **Google Maps Research Agent** | Discover local businesses, address, category, website, public phone | Agent 2, Budget Governor | Authorized Google Places/Maps API | Local business records (`company.discovered`) |
| 8 | **Apollo Research Agent** | Retrieve company & contact data within free/account quotas | Agent 2/3, Apollo key & quota | Authorized Apollo API | Provider-referenced records + timestamp |
| 9 | **Company Enrichment Agent** | Extract offerings, size (only if evidenced), and needs from official sites | Agents 3–8 | Official website fetcher, `LLMProvider` | Enriched company profile (`lead.enriched`) |
| 10 | **Contact Finder Agent** | Identify decision-makers & public/authorized emails (never guess patterns) | Agent 9, Agents 4–8 | Official contact/team pages, provider data | Role-mapped contacts + sources |
| 11 | **Email Verification Agent** | Validate syntax, DNS/MX, and authorized verifier API status | Agent 10 | DNS/MX lookup, Email Verifier API | `valid`/`invalid`/`risky`/`unknown` (`contact.verified`) |
| 12 | **Duplicate Detection Agent** | Normalize domains/emails/phones; merge duplicates while keeping provenance | Agents 3–11 | Deterministic normalizer + CRM DB | Canonical deduplicated records |
| 13 | **Lead Qualification & Scoring Agent** | Configurable scoring rubric (unknowns = 0 pts) with written evidence | Agents 2, 9–12, Company Brain | Scoring engine, `LLMProvider` | Score + rationale (`lead.qualified` / `lead.rejected`) |

### Department 2 — Outreach (Agents 14–26)
*Objective: Convert qualified prospects into genuine conversations under strict compliance & approval controls.*

| # | Agent | Core Role | Dependencies | Tools / Integrations | Outputs & Events |
|---:|---|---|---|---|---|
| 14 | **Outreach Strategy Agent** | Choose segments, channels, sequence steps, and follow-up cadence | Agent 13, Company Brain | Campaign config, CRM analytics | Outreach sequence plan |
| 15 | **Personalization Agent** | Extract verified company/contact hooks from evidence only | Agents 9, 13, 14 | Enriched evidence, Company Brain | Structured personalization brief |
| 16 | **Sales Copywriting Agent** | Draft emails, subject lines, follow-ups, WhatsApp/LinkedIn copy in brand voice | Agent 15, Company Brain | `LLMProvider`, Company Brain | Message drafts (`outreach.draft_created`) |
| 17 | **Email Outreach Agent** | Check eligibility, request approval if needed, send via `EmailProvider` | Agents 16, 26, Approval Gate | `EmailProvider`, CRM | Confirmed send (`email.sent` / `email.bounced`) |
| 18 | **Email Follow-up Agent** | Track due follow-ups; auto-stop on reply, opt-out, or booked meeting | Agents 17, 22, 24, 26 | `scheduled_actions`, `EmailProvider` | Scheduled follow-ups or sequence halt |
| 19 | **WhatsApp Outreach Agent** | Send approved WhatsApp templates where opt-in exists; ingest replies | Agents 16, 26, opt-in consent | `WhatsAppProvider`, Approval Gate | Template delivery statuses & replies |
| 20 | **LinkedIn Outreach Agent** | Prepare professional drafts; sync only permitted integrations | Agents 16, 26 | Permitted API or draft-only output | Drafts / permitted interaction logs |
| 21 | **Social Engagement Agent** | Spot permitted public discussions; draft non-spam comments for review | Company Brain, Compliance Guard | Public search/APIs, Approval Gate | Engagement drafts for human review |
| 22 | **Reply Classification Agent** | Classify replies into 11 canonical classes & trigger workflows | Inbound webhooks | `LLMProvider` + prompt-injection guard | `reply.classified`, `lead.interested`, `lead.opted_out` |
| 23 | **Objection Handling Agent** | Draft accurate FAQ/value responses; escalate pricing/contract queries | Agent 22, Agent 24, Company Brain | Company Brain FAQs, Approval Gate | Approved/escalated objection reply |
| 24 | **Conversation Management Agent** | Maintain unified thread stage across channels; prevent conflicting sends | Agents 17–23 | `conversation_threads`, CRM Timeline | Unified thread state; Calling handoff |
| 25 | **Outreach Optimization Agent** | Evaluate actual reply/bounce/meeting rates; propose copy/segment fixes | Agents 17, 22, 48 | Real DB analytics queries | Data-backed optimization suggestions |
| 26 | **Outreach Compliance Agent** | Check consent, suppression, DLT/CAN-SPAM/GDPR/UK/UAE, timezones, limits | Central Compliance Guard | `can_send` gate, `suppression_list` | Allow/Block decision + audit reason |

### Department 3 — Sales Calling (Agents 27–38)
*Objective: Qualify interested prospects via permitted calls, book confirmed meetings, and close deals.*

| # | Agent | Core Role | Dependencies | Tools / Integrations | Outputs & Events |
|---:|---|---|---|---|---|
| 27 | **Outbound Voice SDR Agent** | Verify call eligibility/windows, initiate authorized calls, log outcomes | Agents 29, 30, Compliance, Approval | `VoiceProvider`, Budget Governor | Call session & outcome (`call.completed`) |
| 28 | **Inbound Call Agent** | Handle incoming calls, detect intent, answer approved FAQs, transfer complex calls | Inbound call webhook | `VoiceProvider`, Company Brain | Resolution / transfer + outcome log |
| 29 | **Lead Context Agent** | Prepare pre-call brief (company, emails, replies, objections, timeline) | Agents 24, 41, 42, 44 | Internal CRM queries | Structured pre-call briefing |
| 30 | **Sales Pitch Agent** | Tailor call script/pitch to prospect needs using approved offers/pricing | Agent 29, Company Brain | `LLMProvider`, Company Brain | Call-specific pitch & talking points |
| 31 | **Voice Objection Handling Agent** | Detect objections, pull approved rebuttals, block unauthorized promises | Agents 27/28, 30, Company Brain | Company Brain objections | Approved rebuttal / human escalation |
| 32 | **Lead Qualification Call Agent** | Assess business need, authority, budget, and timeline during calls | Agents 27/28, 29 | Qualification rubric, CRM tools | Structured call qualification result |
| 33 | **Follow-up Calling Agent** | Identify due call follow-ups, re-check windows/consent, schedule calls | Agents 27, 35, 45 | `scheduled_actions`, Compliance Guard | Scheduled/executed follow-up calls |
| 34 | **Call Recording & Transcription Agent** | Process lawful recordings; transcribe Hindi/English/Hinglish; store consent | Agents 27/28, recording consent | `VoiceProvider`, STT adapter | Transcript + metadata (or `unavailable`) |
| 35 | **Call Analysis Agent** | Extract needs, objections, action items, quality score, and call summary | Agent 34 (or call outcome) | `LLMProvider` | Structured call summary & next steps |
| 36 | **Appointment Booking Agent** | Check availability, book/reschedule/cancel confirmed calendar meetings | Agent 35 / interested lead | `CalendarProvider`, timezone engine | Confirmed meeting (`meeting.booked` / `meeting.cancelled`) |
| 37 | **Deal Progression Agent** | Track pipeline stages, flag stalled deals, coordinate proposals | Agents 35, 36, 43 | Internal CRM (`deals`) | Stage updates (`deal.stage_changed`) |
| 38 | **Sales Closing Agent** | Prepare approved proposals; route discounts/terms to Human Approval Gate | Agent 37, Owner Approval | Company Brain, Approval Gate | Proposal / confirmed `deal.won` or `deal.lost` |

### Department 4 — CRM Operations (Agents 39–50)
*Objective: Maintain one shared source of truth, enforce data quality, and deliver operational & revenue intelligence.*

| # | Agent | Core Role | Dependencies | Tools / Integrations | Outputs & Events |
|---:|---|---|---|---|---|
| 39 | **CRM Integration Agent** | Sync authorized data with external CRMs (internal CRM works standalone first) | Internal CRM stable | External CRM adapters | Synced records & error logs |
| 40 | **Lead Synchronization Agent** | Sync lead status across all 4 departments idempotently | All domain events | `leads`, `outbox_events` | Consistent cross-dept lead state |
| 41 | **Contact Management Agent** | Maintain contacts, roles, company links, verified channels & consent logs | Agents 10–12, 22, 40 | `contacts`, `channel_consents` | Authoritative contact profiles |
| 42 | **Company Management Agent** | Maintain company profiles, source evidence, linked contacts & deals | Agents 3–9, 12 | `companies`, `leads` | Authoritative company records |
| 43 | **Deal Pipeline Agent** | Manage configurable pipeline stages, values, close dates & won/lost reasons | `deal.created`, `meeting.booked` | `deals` | Accurate pipeline state |
| 44 | **Activity Logging Agent** | Record chronological customer timeline (research, emails, calls, meetings, humans) | All domain events | `lead_events`, `audit_logs` | Immutable activity timeline |
| 45 | **Task Management Agent** | Create/assign tasks (agent or human), track deadlines, escalate overdue work | Director plan, call action items | `tasks`, `scheduled_actions` | Prioritized task queue & alerts |
| 46 | **Meeting Management Agent** | Maintain meeting records, sync calendar events, track attendance & notes | Agent 36 | `meetings`, `CalendarProvider` | Meeting logs & follow-up tasks |
| 47 | **CRM Data Quality Agent** | Flag incomplete, inconsistent, duplicate, stale, or unsourced fields (never fabricate) | Scheduled / post-import | CRM audit queries, Agent 12 rules | Data quality report & cleanup tasks |
| 48 | **Sales Reporting Agent** | Produce daily/weekly/monthly reports separating actual, estimated & unavailable data | All CRM & usage tables | `sales_reports`, `usage_metering` | Factual operational reports |
| 49 | **Revenue Intelligence Agent** | Track pipeline value, velocity, conversion & actual vs. labeled forecast revenue | Agents 43, 48 | `deals`, analytics queries | Revenue intelligence & trend insights |
| 50 | **Customer Handover Agent** | Build won-deal handover packet (requirements, transcripts, approved terms), notify team | Confirmed `deal.won` | `deals`, `conversation_threads` | Complete handover packet & notification |

---

## 5. End-to-End Sales Workflow Flowchart

```mermaid
flowchart TD
    Start(["Owner Command / Daily Start"]) --> Director["Central AI Sales Director parses intent & checks Company Brain"]
    Director --> Missing{"Essential info missing?"}
    Missing -- Yes --> AskOwner["Ask Owner for clarification"]
    AskOwner --> Director
    Missing -- No --> Campaign["Create Campaign + Budget & Compliance Check"]

    Campaign --> LG1["Lead Gen: Market Research (1) & ICP Builder (2)"]
    LG1 --> LG2["Lead Gen: Permitted Discovery (3-8) & Enrichment (9)"]
    LG2 --> LG3["Lead Gen: Contacts (10), Email Verification (11), Dedupe (12)"]
    LG3 --> LG4["Lead Gen: Qualification & Scoring (13)"]
    LG4 --> QualCheck{"Qualified?"}
    QualCheck -- No --> Reject["Log lead.rejected in CRM"]
    QualCheck -- Yes --> CRM1["CRM Ops: Save Evidence-Backed Lead, Company, Contact (40-44)"]

    CRM1 --> Out1["Outreach: Strategy (14), Personalization (15), Copywriting (16)"]
    Out1 --> CompGate["Compliance Guard + Outreach Compliance (26): can_send?"]
    CompGate -- Blocked --> Suppress["Log block/suppression in Audit & CRM"]
    CompGate -- Allowed --> ModeGate{"Approval Required?"}
    ModeGate -- Yes --> Approve["Human Approval Gate (Approve / Edit / Reject)"]
    Approve -- Rejected --> Halt["Cancel / Revise Draft"]
    Approve -- Approved --> Send["Execute via Email/WhatsApp Provider (17, 19)"]
    ModeGate -- No --> Send

    Send --> ReplyWait["Follow-up Scheduler (18) & Reply Webhook"]
    ReplyWait --> Classify["Reply Classification (22): 11 Categories"]
    Classify -- Unsubscribe/Complaint --> OptOut["Update suppression_list & halt sequence"]
    Classify -- Objection/Question --> Obj["Objection Handler (23) / Conversation Mgr (24)"]
    Classify -- Interested/Meeting --> CallPrep["Sales Calling: Lead Context (29) & Pitch (30)"]

    CallPrep --> CallGate["Compliance + Calling Window + Voice Approval Check"]
    CallGate --> VoiceCall["Outbound/Inbound Call (27/28) -> Recording & STT (34) -> Call Analysis (35)"]
    VoiceCall --> Book["Appointment Booking (36) via CalendarProvider"]
    Book -- Confirmed --> Deal["Deal Progression (37) & Pipeline Update (43)"]
    Deal --> CloseGate["Sales Closing (38) + Owner Approval for Discounts/Terms"]
    CloseGate -- Won --> Handover["Customer Handover (50) & Reporting (48, 49)"]
```

---

## 6. Human Approval, Compliance & Kill-Switch Sequence

```mermaid
sequenceDiagram
    actor Owner
    participant UI as Approval Center / Command UI
    participant Dir as AI Sales Director
    participant Gate as Human Approval Gate
    participant Guard as Compliance Guard (can_send)
    participant Gov as Budget & Rate Governor
    participant Agent as Outreach / Calling Agent
    participant Prov as External Provider (Email/Voice/Calendar)
    participant Audit as Audit & CRM Log

    Dir->>Agent: Queue outbound action (draft_id / call_id)
    Agent->>Guard: Check consent, suppression, timezone, kill_switch, country rules
    alt Kill Switch Active or Suppressed or Out-of-Window
        Guard-->>Agent: DENY (reason logged)
        Agent->>Audit: Record blocked attempt (no provider call)
    else Compliance Passed
        Guard-->>Agent: ELIGIBLE
        Agent->>Gov: Reserve daily/monthly quota & cost budget
        alt Quota/Budget Exceeded
            Gov-->>Agent: PAUSE CAMPAIGN & alert Owner
        else Budget OK
            Agent->>Gate: Check tenant operating mode
            alt Mode requires approval (Draft-and-Approve / Discount / First Send)
                Gate->>UI: Create approval_request
                Owner->>UI: Approve / Edit / Reject / Pause
                UI->>Gate: Record signed decision
            end
            alt Approved
                Gate-->>Agent: AUTHORIZED
                Agent->>Prov: Execute API call
                Prov-->>Agent: Return real provider_message_id / call_sid / event_id
                Agent->>Audit: Persist confirmed result & usage_metering
            else Rejected
                Gate-->>Agent: REJECTED
                Agent->>Audit: Mark cancelled without external send
            end
        end
    end
```

---

## 7. Daily Sales Operating System Rhythm

```mermaid
flowchart LR
    M["1. Morning: Director reviews active campaigns, approvals, quotas & launches Lead Research/Discovery (1-8)"] --> LM["2. Late Morning: Enrichment, Verification, Dedupe & Scoring (9-13) + CRM Sync (40-44)"]
    LM --> MD["3. Midday: Strategy, Personalization & Copywriting (14-16) -> Approval Center -> Approved Outreach (17, 19)"]
    MD --> AF["4. Afternoon: Reply Classification (22), Objections (23), Follow-ups (18, 33), Eligible Calls & Bookings (27-36)"]
    AF --> EOD["5. End of Day: CRM Data Quality (47), Factual EOD Report (48), Revenue Intel (49), Cost Audit & Next-Day Plan"]
```

---

## 8. Core Database Entity Relationship Overview

```mermaid
erDiagram
    TENANTS ||--o{ USERS : "tenant_memberships"
    TENANTS ||--o{ COMPANY_PROFILES : "owns"
    TENANTS ||--o{ KNOWLEDGE_DOCUMENTS : "Company Brain"
    KNOWLEDGE_DOCUMENTS ||--o{ KNOWLEDGE_CHUNKS : "chunks"
    TENANTS ||--o{ CAMPAIGNS : "runs"
    CAMPAIGNS ||--o{ AGENT_RUNS : "executes"
    AGENT_DEFINITIONS ||--o{ AGENT_RUNS : "instantiates"
    AGENT_RUNS ||--o{ AGENT_TASKS : "tracks"
    TENANTS ||--o{ COMPANIES : "stores"
    COMPANIES ||--o{ CONTACTS : "employs"
    TENANTS ||--o{ LEADS : "qualifies"
    LEADS ||--o{ LEAD_CONTACTS : "links"
    CONTACTS ||--o{ LEAD_CONTACTS : "links"
    LEADS ||--o{ CONVERSATION_THREADS : "tracks"
    CONVERSATION_THREADS ||--o{ EMAIL_MESSAGES : "contains"
    CONVERSATION_THREADS ||--o{ MESSAGES : "WhatsApp/SMS"
    LEADS ||--o{ CALLS : "logs"
    LEADS ||--o{ MEETINGS : "books"
    LEADS ||--o{ DEALS : "progresses"
    CONTACTS ||--o{ CHANNEL_CONSENTS : "governs"
    TENANTS ||--o{ SUPPRESSION_LIST : "blocks"
    TENANTS ||--o{ APPROVAL_REQUESTS : "gates"
    TENANTS ||--o{ OUTBOX_EVENTS : "coordinates"
    TENANTS ||--o{ AUDIT_LOGS : "audits"
```

---

## 9. Phase-by-Phase Implementation Roadmap

```mermaid
flowchart LR
    P1["Phase 1: Foundation (50-Agent Registry + Auth + RLS + UI Shell)"] --> P2["Phase 2: First E2E Sales Slice (Real Data -> Approved Email -> CRM -> Report)"]
    P2 --> P3["Phase 3: Complete Lead Gen (Agents 1-13)"]
    P3 --> P4["Phase 4: Command Center & Campaigns (NL Parser + Daily Planner)"]
    P4 --> P5["Phase 5: Complete Outreach (Agents 14-26)"]
    P5 --> P6["Phase 6: Complete Sales Calling (Agents 27-38)"]
    P6 --> P7["Phase 7: Complete CRM Operations (Agents 39-50)"]
    P7 --> P8["Phase 8: Daily Autonomous Operations & Recovery"]
    P8 --> P9["Phase 9: BI, Security Hardening, Docker Prod & Pilot"]
```

### Detailed Phase Breakdown & Exit Criteria

| Phase | Build Scope | Agents Activated | Exit Criterion |
|---|---|---|---|
| **Phase 1 — Foundation** | Monorepo (`apps/web`, `apps/api`), Supabase Postgres + Alembic + RLS tenant isolation, auth, Company Brain upload/retrieval, reusable Agent Runtime, 50-agent registry + 4 departments, AI Sales Director baseline, Compliance/Budget/Approval skeletons, 25-module UI shell, security & unit tests. | All 50 **Registered** with honest status (`implemented` / `unconfigured` / `disabled-by-policy`) | Secure foundation running; RLS verified; all 50 agents registered & inspectable in UI. |
| **Phase 2 — First End-to-End Slice** | One thin real-data workflow: real discovery/CSV import -> enrichment -> scoring -> draft -> compliance `can_send` + owner approval -> send via connected `EmailProvider` (or report missing provider honestly) -> reply capture -> CRM update -> factual report. | Thin slice across Agents 2, 3/9, 10, 11, 13, 15–17, 22, 26, 40–44, 48 | One narrow end-to-end real-data slice demonstrated with truthful execution states. |
| **Phase 3 — Lead Generation Dept** | Full research, enrichment, verification, deduplication, configurable ICP scoring, source provenance, and provider quota controls. | Agents **1–13** implemented & tested | Real discovery, enrichment, verification, dedupe, and scoring workflows pass tests. |
| **Phase 4 — Command Center & Campaigns** | Natural-language command parser, campaign preview & live edits, multi-campaign management, Daily Sales Planner, persistent schedules & queues. | AI Sales Director + Planner + Queue Engine | Campaigns created from NL commands, previewed, approved, scheduled & monitored. |
| **Phase 5 — Outreach Dept** | Multi-step follow-up sequences, 11-category reply classifier, FAQ objection handler, unified conversations, permitted WhatsApp/LinkedIn/Social adapters, optimization analytics. | Agents **14–26** implemented & tested | Approved multi-channel outreach and real reply/conversation workflows operational. |
| **Phase 6 — Sales Calling Dept** | `VoiceProvider` inbound/outbound integration, lawful recording & Hindi/English/Hinglish transcription *(thresholds per Master Spec v2)*, call analysis, `CalendarProvider` booking, deal progression & closing approvals. | Agents **27–38** implemented & tested | Permitted calling workflows and calendar-confirmed meetings operational. |
| **Phase 7 — CRM Operations Dept** | Full standalone internal CRM (leads, contacts, companies, deals, tasks, meetings, timeline, CSV/Excel exports), data quality checks, reporting, revenue intelligence, handover, optional external CRM sync. | Agents **39–50** implemented & tested | Complete shared CRM operating reliably across all 4 departments. |
| **Phase 8 — Daily Autonomous Ops** | Cross-department orchestration, morning-to-EOD daily task allocation, timezone windows, follow-up monitoring, workflow recovery/retries, full EOD reports. | All 50 agents coordinated by Director | Approved daily sales loop runs safely within configured permissions & budgets. |
| **Phase 9 — Analytics, Security & Pilot** | Full funnel & financial BI, security hardening (prompt-injection, webhook sigs, rate limits, non-priv DB), load/reliability tests, Docker production deployment, full `docs/*.md`, and controlled live pilot with stop rules. | Full Platform | Measurable live pilot with documented outcomes and enforced stop rules. |

---

## 10. Pre-Phase 1 Verification & Missing Inputs

Before you authorize **Phase 1 — Foundation**, please confirm:
1. **Master Spec v2**: Place `AI Sales Department — Master Spec v2` in this workspace (or share it) so we incorporate the authoritative country-specific starter rules (India DLT/140-series, USA, UK, UAE), progressive reliability milestones, stack specifics, and Hindi/Hinglish voice golden datasets.
2. **Phase 1 Stack Confirmation**: Confirm preference for local Docker PostgreSQL vs. a hosted Supabase project for Phase 1 development, and whether you already have a Gemini API key for the `LLMProvider` adapter.
3. **Authorization Gate**: I will not write any application code until you review this plan and explicitly say **"Start Phase 1"**.
