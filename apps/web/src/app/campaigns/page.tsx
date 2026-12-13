import { FutureModuleView } from "@/components/FutureModuleView";

export default function CampaignsPage() {
  return (
    <FutureModuleView
      title="Campaign Management"
      subtitle="Parallel multi-campaign targeting, budgets, and execution controls"
      phaseLabel="Phase 4"
      endpoint="/api/v1/workspace/campaigns"
      description="Draft campaigns queued from the AI Command Center appear here; full campaign builder and parallel orchestration ship in Phase 4."
      plannedCapabilities={[
        "Multi-campaign targeting form, sequence builder, and draft templates",
        "Per-campaign operating modes, budgets, and pause/resume controls",
      ]}
    />
  );
}
