import { FutureModuleView } from "@/components/FutureModuleView";

export default function CallsPage() {
  return (
    <FutureModuleView
      title="Calls & Recordings"
      subtitle="Permitted outbound/inbound voice calls, AI disclosures, and Hindi/English/Hinglish transcripts"
      phaseLabel="Phase 6"
      endpoint="/api/v1/workspace/calls"
      description="Voice calling and lawful recording/transcription activate in Phase 6 after passing Hindi/Hinglish golden eval sets."
      plannedCapabilities={[
        "Opening AI disclosure and prior recording consent enforcement",
        "Immediate do-not-call suppression on request",
        "Hindi, Hinglish, and English call analysis and qualification",
      ]}
    />
  );
}
