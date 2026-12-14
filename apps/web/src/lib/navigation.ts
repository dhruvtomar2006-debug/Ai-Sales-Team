export interface NavModuleItem {
  number: number;
  label: string;
  href: string;
  group: "phase1" | "phase2" | "future";
  phaseLabel: string;
}

export const ALL_25_MODULES: NavModuleItem[] = [
  // Phase 1 Functional Foundation Screens
  { number: 1, label: "Overview Dashboard", href: "/", group: "phase1", phaseLabel: "Phase 1" },
  { number: 2, label: "AI Command Center", href: "/command-center", group: "phase1", phaseLabel: "Phase 1" },
  { number: 4, label: "Departments", href: "/departments", group: "phase1", phaseLabel: "Phase 1" },
  { number: 5, label: "All 50 Agents", href: "/agents", group: "phase1", phaseLabel: "Phase 1" },
  { number: 17, label: "Approval Center", href: "/approvals", group: "phase1", phaseLabel: "Phase 1" },
  { number: 18, label: "Company Brain", href: "/company-brain", group: "phase1", phaseLabel: "Phase 1" },
  { number: 21, label: "Integrations", href: "/integrations", group: "phase1", phaseLabel: "Phase 1" },
  { number: 22, label: "Usage & Costs", href: "/usage", group: "phase1", phaseLabel: "Phase 1" },
  { number: 23, label: "Compliance Center", href: "/compliance", group: "phase1", phaseLabel: "Phase 1" },
  { number: 24, label: "Audit Logs", href: "/audit-logs", group: "phase1", phaseLabel: "Phase 1" },
  { number: 25, label: "Settings", href: "/settings", group: "phase1", phaseLabel: "Phase 1" },

  // Phase 2 Mock Vertical Slice Workflows
  { number: 7, label: "Lead Database", href: "/leads", group: "phase2", phaseLabel: "Phase 2" },
  { number: 11, label: "Email Campaigns", href: "/emails", group: "phase2", phaseLabel: "Phase 2 MOCK" },
  { number: 10, label: "Outreach Inbox", href: "/inbox", group: "phase2", phaseLabel: "Phase 2 MOCK" },
  { number: 14, label: "Meetings Calendar", href: "/meetings", group: "phase2", phaseLabel: "Phase 2 MOCK" },
  { number: 15, label: "CRM & Deal Pipeline", href: "/deals", group: "phase2", phaseLabel: "Phase 2 MOCK" },
  { number: 19, label: "Analytics & Reports", href: "/analytics", group: "phase2", phaseLabel: "Phase 2 MOCK" },

  // Future-Phase Modules (Honest Empty States)
  { number: 3, label: "Daily Sales Planner", href: "/daily-planner", group: "future", phaseLabel: "Phase 4 / 8" },
  { number: 6, label: "Campaign Management", href: "/campaigns", group: "future", phaseLabel: "Phase 4" },
  { number: 8, label: "Company Database", href: "/companies", group: "future", phaseLabel: "Phase 3" },
  { number: 9, label: "Contact Database", href: "/contacts", group: "future", phaseLabel: "Phase 3" },
  { number: 12, label: "WhatsApp & SMS", href: "/messaging", group: "future", phaseLabel: "Phase 10+" },
  { number: 13, label: "Calls & Recordings", href: "/calls", group: "future", phaseLabel: "Phase 6" },
  { number: 16, label: "Tasks & Activities", href: "/tasks", group: "future", phaseLabel: "Phase 7" },
  { number: 20, label: "Revenue Intelligence", href: "/revenue", group: "future", phaseLabel: "Phase 9" },
];
