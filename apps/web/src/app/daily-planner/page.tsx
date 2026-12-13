import { FutureModuleView } from "@/components/FutureModuleView";

export default function DailyPlannerPage() {
  return (
    <FutureModuleView
      title="Daily Sales Planner"
      subtitle="Timezone-aware daily task allocation across all 4 departments"
      phaseLabel="Phase 4 / Phase 8"
      description="Daily automated scheduling and start-of-day task allocation activate in Phases 4 and 8."
      plannedCapabilities={[
        "Review active campaigns and yesterday's verified outcomes",
        "Allocate morning-to-EOD workloads across Lead Gen, Outreach, Calling, and CRM Ops",
        "Respect local calling/messaging timezones and budget caps",
      ]}
    />
  );
}
