import { FutureModuleView } from "@/components/FutureModuleView";

export default function DealsPage() {
  return (
    <FutureModuleView
      title="CRM & Deal Pipeline"
      subtitle="Standalone internal CRM pipeline with validated stage transitions"
      phaseLabel="Phase 7"
      endpoint="/api/v1/workspace/deals"
      description="Full deal pipeline management, external CRM two-way sync, and customer handover ship in Phase 7."
      plannedCapabilities={[
        "11-stage customizable sales pipeline with audited transitions",
        "Human approval gate on discounts, contracts, and closing",
        "Customer handover packet generation on confirmed won deals",
      ]}
    />
  );
}
