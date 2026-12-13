# User Guide — Phase 1 Operations Console (`docs/USER_GUIDE.md`)

## Workspace Access & Onboarding
1. Navigate to `/auth`. Owners choose **New Company Setup** to create an isolated company workspace. Team members (`owner`, `manager`, `human_sdr`, `viewer`) sign in via **Sign In to Workspace** using credentials provisioned under **Settings**.
2. Complete **Company Onboarding** (`/onboarding`) and upload reference PDF/DOCX/TXT materials in **Company Brain** (`/company-brain`) so grounded responses cite `company_brain://` sources.

## Controlling Your AI Sales Department
- **AI Command Center (`/command-center`):** Enter plain-English instructions to preview structured campaign plans validated deterministically, then queue drafts for approval.
- **Departments (`/departments`) & All 50 Agents (`/agents`):** Inspect all 4 departments and 50 capabilities with honest statuses (`ACTIVE`, `MOCK-ONLY`, `NEEDS-PROVIDER`, `DISABLED-BY-POLICY`).
- **Approval Center (`/approvals`):** Owners and Managers review and decide (`Approve`, `Pause`, `Escalate`, `Reject`) queued campaign launches and sensitive actions with optional audit notes.
- **Compliance Center (`/compliance`):** Activate or clear emergency kill switches (`global`, `tenant`, `channel`, `campaign`), run `can_send` checks, manage suppression entries, and inspect country starter rules.
- **Audit Logs (`/audit-logs`), Usage (`/usage`), Integrations (`/integrations`), Settings (`/settings`):** Monitor immutable audit history, `outbox_events`, API/budget caps, provider health, operating mode, and RBAC team members.
- **Upcoming Modules (Phases 3–10+):** Navigation modules labeled `Phase 3`–`Phase 10+` display real database records only (honest empty states until those phases are implemented).
