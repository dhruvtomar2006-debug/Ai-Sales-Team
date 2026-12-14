import React from "react";
import { Badge } from "@/components/ui/primitives";

export function MockModeBanner({
  context,
}: {
  context: string;
}) {
  return (
    <div className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-amber-200 bg-amber-50/70 px-4 py-2.5 text-xs text-amber-900">
      <div className="flex items-center gap-2">
        <Badge tone="amber">MOCK MODE</Badge>
        <span className="font-medium">{context}</span>
      </div>
      <span className="text-amber-800">
        Zero live emails, phone calls, or paid external API requests are sent in Phase 2.
      </span>
    </div>
  );
}
