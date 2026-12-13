import { FutureModuleView } from "@/components/FutureModuleView";

export default function TasksPage() {
  return (
    <FutureModuleView
      title="Tasks & Activities"
      subtitle="Human and agent follow-up tasks and chronological CRM timeline"
      phaseLabel="Phase 7"
      endpoint="/api/v1/workspace/tasks"
      description="Automated follow-up task assignment and SLA escalation activate in Phase 7."
      plannedCapabilities={[
        "Unified human + agent task queue with overdue alerts",
        "Chronological activity timeline across email, calls, and meetings",
      ]}
    />
  );
}
