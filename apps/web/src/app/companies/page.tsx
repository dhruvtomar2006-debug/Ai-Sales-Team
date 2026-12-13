import { FutureModuleView } from "@/components/FutureModuleView";

export default function CompaniesPage() {
  return (
    <FutureModuleView
      title="Company Database"
      subtitle="Canonical deduplicated company profiles enriched from official sources"
      phaseLabel="Phase 3"
      endpoint="/api/v1/workspace/companies"
      description="Company discovery and robots.txt-respecting enrichment activate in Phases 2 and 3."
      plannedCapabilities={[
        "Domain normalization and deterministic duplicate merging",
        "Official website enrichment with evidence citations",
      ]}
    />
  );
}
