import { FutureModuleView } from "@/components/FutureModuleView";

export default function LeadsPage() {
  return (
    <FutureModuleView
      title="Lead Database"
      subtitle="Evidence-backed, ICP-scored leads with full source provenance"
      phaseLabel="Phase 3"
      endpoint="/api/v1/workspace/leads"
      description="Zero leads exist in Phase 1. Real CSV import and authorized discovery workflows activate in Phases 2 and 3."
      plannedCapabilities={[
        "CSV import and authorized Apollo / Google Places discovery",
        "Transparent ICP qualification scoring (0 pts for unknown fields)",
        "Strict source URL, timestamp, and confidence tracking",
      ]}
    />
  );
}
