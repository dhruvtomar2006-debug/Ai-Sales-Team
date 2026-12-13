import { FutureModuleView } from "@/components/FutureModuleView";

export default function ContactsPage() {
  return (
    <FutureModuleView
      title="Contact Database"
      subtitle="Decision-maker records, email verification statuses, and channel consent"
      phaseLabel="Phase 3"
      endpoint="/api/v1/workspace/contacts"
      description="Contact finding, email verification, and consent logging populate here starting in Phases 2 and 3."
      plannedCapabilities={[
        "Role-mapped decision-makers without guessed email patterns",
        "DNS/MX + verifier status (invalid, risky, unknown treated as unverified)",
        "DPDP / GDPR lawful basis and opt-out tracking",
      ]}
    />
  );
}
