import { FutureModuleView } from "@/components/FutureModuleView";

export default function AnalyticsPage() {
  return (
    <FutureModuleView
      title="Analytics & Reports"
      subtitle="Factual daily, weekly, and monthly funnel reports separating actual from estimated metrics"
      phaseLabel="Phase 9"
      endpoint="/api/v1/workspace/reports"
      description="Full funnel analytics and pilot evaluation reporting activate in Phases 8 and 9. Zero synthetic charts are shown."
      plannedCapabilities={[
        "Lead discovery, verification, reply, and meeting conversion rates",
        "Explicit separation of actual, estimated, and unavailable metrics",
      ]}
    />
  );
}
