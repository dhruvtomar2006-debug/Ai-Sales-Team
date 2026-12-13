import { FutureModuleView } from "@/components/FutureModuleView";

export default function RevenuePage() {
  return (
    <FutureModuleView
      title="Revenue Intelligence"
      subtitle="Closed revenue vs. labeled pipeline forecasts and unit economics"
      phaseLabel="Phase 9"
      endpoint="/api/v1/workspace/reports"
      description="Revenue attribution and cost-per-meeting / cost-per-won-deal BI activate in Phase 9 once deals and live pilots run."
      plannedCapabilities={[
        "Actual closed revenue separated from labeled forecast assumptions",
        "Cost per qualified lead, cost per meeting, and cost per won deal",
      ]}
    />
  );
}
