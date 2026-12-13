import { FutureModuleView } from "@/components/FutureModuleView";

export default function InboxPage() {
  return (
    <FutureModuleView
      title="Outreach Inbox"
      subtitle="Unified multi-channel conversation threads and human takeover"
      phaseLabel="Phase 5"
      endpoint="/api/v1/workspace/inbox"
      description="Unified reply classification, objection handling, and human takeover controls ship in Phase 5."
      plannedCapabilities={[
        "11-class reply classification with zero-miss unsubscribe detection",
        "Atomic lead lock preventing conflicting outreach across agents",
        "One-click human takeover pausing automated follow-ups",
      ]}
    />
  );
}
