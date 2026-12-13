import { FutureModuleView } from "@/components/FutureModuleView";

export default function EmailsPage() {
  return (
    <FutureModuleView
      title="Email Campaigns"
      subtitle="SPF/DKIM/DMARC domain setup, warm-up caps, sequences, and bounce protection"
      phaseLabel="Phase 5"
      endpoint="/api/v1/workspace/emails"
      description="Real email sending remains disabled in Phase 1. Mock email runs in Phase 2; real domain setup & bounce auto-pause ship in Phase 5."
      plannedCapabilities={[
        "Secondary sending domain SPF/DKIM/DMARC wizard",
        "Bounce (>3%) and complaint (>0.1%) automatic campaign pause",
        "Plain-text human-like sequences with List-Unsubscribe headers",
      ]}
    />
  );
}
