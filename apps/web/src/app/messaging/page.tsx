import { FutureModuleView } from "@/components/FutureModuleView";

export default function MessagingPage() {
  return (
    <FutureModuleView
      title="WhatsApp & SMS"
      subtitle="Official WhatsApp Business templates and DLT-compliant SMS outreach"
      phaseLabel="Phase 10+"
      endpoint="/api/v1/workspace/messages"
      description="WhatsApp Business API and India DLT SMS channels require explicit provider approvals and policy sign-off in Phase 10+."
      plannedCapabilities={[
        "Explicit opt-in + approved WhatsApp template enforcement",
        "India DLT header/template verification for SMS",
      ]}
    />
  );
}
