export interface NavModuleItem {
  number: number;
  label: string;
  href: string;
  group: "phase1" | "phase2" | "future";
  phaseLabel: string;
}

export const ALL_25_MODULES: NavModuleItem[] = [
  // Core Control & Operations (Phase 1)
  { number: 1, label: "Overview Dashboard", href: "/", group: "phase1", phaseLabel: "Phase 1" },
  { number: 2, label: "AI Command Center", href: "/command-center", group: "phase1", phaseLabel: "Phase 1" },
  { number: 3, label: "Daily Sales Planner", href: "/daily-planner", group: "phase1", phaseLabel: "Phase 4" },
  { number: 4, label: "Departments", href: "/departments", group: "phase1", phaseLabel: "Phase 1" },
  { number: 5, label: "All 50 Agents", href: "/agents", group: "phase1", phaseLabel: "Phase 1" },
  { number: 6, label: "Campaign Management", href: "/campaigns", group: "phase1", phaseLabel: "Phase 4" },
  { number: 17, label: "Approval Center", href: "/approvals", group: "phase1", phaseLabel: "Phase 1" },
  { number: 18, label: "Company Brain", href: "/company-brain", group: "phase1", phaseLabel: "Phase 1" },
  { number: 21, label: "Integrations", href: "/integrations", group: "phase1", phaseLabel: "Phase 1" },
  { number: 22, label: "Usage & Costs", href: "/usage", group: "phase1", phaseLabel: "Phase 1" },
  { number: 23, label: "Compliance Center", href: "/compliance", group: "phase1", phaseLabel: "Phase 1" },
  { number: 24, label: "Audit Logs", href: "/audit-logs", group: "phase1", phaseLabel: "Phase 1" },
  { number: 25, label: "Settings", href: "/settings", group: "phase1", phaseLabel: "Phase 1" },

  // Sales Pipeline & Lead Workflows (Phases 2–4)
  { number: 7, label: "Lead Database", href: "/leads", group: "phase2", phaseLabel: "Active" },
  { number: 8, label: "Company Database", href: "/companies", group: "phase2", phaseLabel: "Phase 3" },
  { number: 9, label: "Contact Database", href: "/contacts", group: "phase2", phaseLabel: "Phase 3" },
  { number: 11, label: "Email Campaigns", href: "/emails", group: "phase2", phaseLabel: "MOCK" },
  { number: 10, label: "Outreach Inbox", href: "/inbox", group: "phase2", phaseLabel: "MOCK" },
  { number: 14, label: "Meetings Calendar", href: "/meetings", group: "phase2", phaseLabel: "MOCK" },
  { number: 13, label: "Calls & Recordings", href: "/calls", group: "phase2", phaseLabel: "Phase 6 MOCK" },
  { number: 15, label: "CRM & Deal Pipeline", href: "/deals", group: "phase2", phaseLabel: "Phase 7" },
  { number: 16, label: "Tasks & Activities", href: "/tasks", group: "phase2", phaseLabel: "Phase 7" },
  { number: 19, label: "Analytics & Reports", href: "/analytics", group: "phase2", phaseLabel: "Active" },
  { number: 20, label: "Revenue Intelligence", href: "/revenue", group: "phase2", phaseLabel: "Phase 7" },

  // Upcoming Phase Modules (Phase 10+)
  { number: 12, label: "WhatsApp & SMS", href: "/messaging", group: "future", phaseLabel: "Phase 10+" },
];
