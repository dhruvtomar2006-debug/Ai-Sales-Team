# 50 Specialist Agents & 4 Department Managers (`docs/AGENTS.md`)

**Authoritative Spec:** [docs/SPEC.md](SPEC.md) §3 · **Implementation:** [registry.py](../apps/api/app/agents/registry.py)

## Orchestration Hierarchy (Not Counted in the 50)
- **Central AI Sales Director** (`director.py`)
- **4 Department Managers:** `lead_generation_manager`, `outreach_manager`, `sales_calling_manager`, `crm_operations_manager`

## 50 Specialist Capabilities & Launch Statuses
- **Department 1 — Lead Generation (13):** `1` Market Research (`ACTIVE`), `2` ICP Builder (`ACTIVE`), `3` Lead Discovery (`ACTIVE`), `4` LinkedIn Research (`DISABLED-BY-POLICY`), `5` Instagram Research (`DISABLED-BY-POLICY`), `6` Facebook Research (`DISABLED-BY-POLICY`), `7` Google Maps Research (`NEEDS-PROVIDER`), `8` Apollo Research (`NEEDS-PROVIDER`), `9` Company Enrichment (`ACTIVE`), `10` Contact Finder (`ACTIVE`), `11` Email Verification (`MOCK-ONLY`), `12` Duplicate Detection (`ACTIVE`), `13` Lead Qualification and Scoring (`ACTIVE`).
- **Department 2 — Outreach (13):** `14` Outreach Strategy (`ACTIVE`), `15` Personalization (`ACTIVE`), `16` Sales Copywriting (`ACTIVE`), `17` Email Outreach (`MOCK-ONLY`), `18` Email Follow-up (`ACTIVE`), `19` WhatsApp Outreach (`NEEDS-PROVIDER`), `20` LinkedIn Outreach (`DISABLED-BY-POLICY`), `21` Social Engagement (`DISABLED-BY-POLICY`), `22` Reply Classification (`ACTIVE`), `23` Objection Handling (`ACTIVE`), `24` Conversation Management (`ACTIVE`), `25` Outreach Optimization (`ACTIVE`), `26` Outreach Compliance (`ACTIVE`).
- **Department 3 — Sales Calling (12):** `27` Outbound Voice SDR (`MOCK-ONLY`), `28` Inbound Call (`NEEDS-PROVIDER`), `29` Lead Context (`ACTIVE`), `30` Sales Pitch (`ACTIVE`), `31` Voice Objection Handling (`MOCK-ONLY`), `32` Lead Qualification Call (`MOCK-ONLY`), `33` Follow-up Calling (`MOCK-ONLY`), `34` Call Recording and Transcript (`NEEDS-PROVIDER`), `35` Call Analysis (`ACTIVE`), `36` Appointment Booking (`ACTIVE`), `37` Deal Progression (`ACTIVE`), `38` Sales Closing (`ACTIVE` — always requires human approval).
- **Department 4 — CRM Operations (12):** `39` CRM Integration (`NEEDS-PROVIDER`), `40` Lead Synchronization (`NEEDS-PROVIDER`), `41` Contact Management (`ACTIVE`), `42` Company Management (`ACTIVE`), `43` Deal Pipeline (`ACTIVE`), `44` Activity Logging (`ACTIVE`), `45` Task Management (`ACTIVE`), `46` Meeting Management (`ACTIVE`), `47` CRM Data Quality (`ACTIVE`), `48` Sales Reporting (`ACTIVE`), `49` Revenue Intelligence (`ACTIVE`), `50` Customer Handover (`ACTIVE`).

> **Phase 1 Status:** All 50 agent contracts, schemas, tool allowlists, and versioned prompts (`apps/api/prompts/v1.0.0/`) are synced on startup (`implementation_status` = `registered` or `disabled_by_policy`; `test_status` = `untested` or `blocked`). End-to-end execution workflows roll out in Phases 2–7.
