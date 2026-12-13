import { FutureModuleView } from "@/components/FutureModuleView";

export default function MeetingsPage() {
  return (
    <FutureModuleView
      title="Meetings Calendar"
      subtitle="Calendar-confirmed meetings with double-booking prevention"
      phaseLabel="Phase 6"
      endpoint="/api/v1/workspace/meetings"
      description="Meetings appear here only after CalendarProvider confirmation (mock calendar in Phase 2, Google Calendar in Phase 6)."
      plannedCapabilities={[
        "Real-time calendar availability checks before booking",
        "Double-booking prevention and rescheduling workflows",
      ]}
    />
  );
}
