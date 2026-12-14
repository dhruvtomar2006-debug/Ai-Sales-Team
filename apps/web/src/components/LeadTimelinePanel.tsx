"use client";

import React from "react";
import { useQuery } from "@tanstack/react-query";
import { apiFetch, formatApiError } from "@/lib/api";
import type { LeadTimelineResponse } from "@/lib/types";
import { Badge, Button, Card, CardContent, CardDescription, CardHeader, CardTitle, InlineAlert, StatusBadge } from "@/components/ui/primitives";

export function LeadTimelinePanel({
  leadId,
  onClose,
}: {
  leadId: string | null;
  onClose?: () => void;
}) {
  const query = useQuery({
    queryKey: ["lead-timeline", leadId],
    queryFn: () => apiFetch<LeadTimelineResponse>(`/api/v1/leads/${leadId}/timeline`),
    enabled: Boolean(leadId),
  });

  if (!leadId) {
    return null;
  }

  return (
    <Card className="border-blue-200">
      <CardHeader>
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div>
            <CardTitle>Lead Timeline & CRM Record</CardTitle>
            <CardDescription className="mt-1">Lead ID: {leadId}</CardDescription>
          </div>
          {onClose && (
            <Button size="sm" variant="outline" onClick={onClose}>
              Close Timeline
            </Button>
          )}
        </div>
      </CardHeader>
      <CardContent className="space-y-4">
        {query.isLoading && <p className="text-sm text-slate-500">Loading chronological lead timeline...</p>}
        {query.isError && <InlineAlert tone="error" message={formatApiError(query.error)} />}

        {query.data && (
          <>
            <div className="grid gap-4 md:grid-cols-3">
              <div className="rounded-md border border-slate-200 bg-slate-50 p-3">
                <p className="text-[11px] font-semibold uppercase tracking-wide text-slate-500">Lead & Company</p>
                <p className="mt-1 text-sm font-semibold text-slate-900">
                  {query.data.company?.name || "Unnamed Company"}
                </p>
                <p className="text-xs text-slate-600">
                  Domain: {query.data.company?.domain || "Unknown"} · Industry: {query.data.company?.industry || "Unknown"} · Country: {query.data.company?.country || "Unknown"}
                </p>
                <div className="mt-2 flex flex-wrap gap-1.5">
                  <StatusBadge status={query.data.lead.status} />
                  <Badge tone="slate">Score: {query.data.lead.qualification_score ?? "Unscored"}</Badge>
                  <Badge tone="slate">Quality: {query.data.lead.data_quality_status}</Badge>
                </div>
                {query.data.lead.source_url && (
                  <p className="mt-2 truncate text-[11px] text-slate-500">Source: {query.data.lead.source_url}</p>
                )}
              </div>

              <div className="rounded-md border border-slate-200 bg-slate-50 p-3">
                <p className="text-[11px] font-semibold uppercase tracking-wide text-slate-500">Contacts</p>
                {query.data.contacts.length === 0 ? (
                  <p className="mt-1 text-xs text-slate-500">No contacts captured on this lead.</p>
                ) : (
                  <ul className="mt-1 space-y-1.5 text-xs">
                    {query.data.contacts.map((c) => (
                      <li key={c.id} className="text-slate-700">
                        <span className="font-medium text-slate-900">{c.full_name || "Unnamed"}</span>
                        {c.title ? ` (${c.title})` : ""} — {c.email || "No email (not fabricated)"}
                        <span className="ml-1.5">
                          <Badge tone={c.email_verification_status === "mock_valid" ? "amber" : "slate"}>
                            {c.email_verification_status}
                          </Badge>
                        </span>
                      </li>
                    ))}
                  </ul>
                )}
              </div>

              <div className="rounded-md border border-slate-200 bg-slate-50 p-3">
                <p className="text-[11px] font-semibold uppercase tracking-wide text-slate-500">
                  Qualification Evidence & Gaps
                </p>
                {query.data.lead.score_breakdown?.components ? (
                  <div className="mt-1 space-y-1 text-xs text-slate-700">
                    {Object.entries(query.data.lead.score_breakdown.components).map(([k, comp]) => (
                      <div key={k} className="flex items-center justify-between">
                        <span className="capitalize">{k.replace(/_/g, " ")}</span>
                        <span className="font-medium tabular-nums">
                          {comp.score}
                          {comp.max !== undefined ? ` / ${comp.max}` : ""}
                        </span>
                      </div>
                    ))}
                    {(query.data.lead.score_breakdown.unknown_fields || []).length > 0 && (
                      <p className="pt-1 text-[11px] text-amber-800">
                        Unknown fields (0 pts): {(query.data.lead.score_breakdown.unknown_fields || []).join(", ")}
                      </p>
                    )}
                  </div>
                ) : (
                  <p className="mt-1 text-xs text-slate-500">Lead has not been qualified yet.</p>
                )}
              </div>
            </div>

            <div>
              <p className="mb-2 text-xs font-semibold uppercase tracking-wide text-slate-500">
                Chronological Activity Timeline ({query.data.timeline.length})
              </p>
              {query.data.timeline.length === 0 ? (
                <p className="text-xs text-slate-500">No activity recorded yet.</p>
              ) : (
                <div className="divide-y divide-slate-200 rounded-md border border-slate-200 bg-white">
                  {query.data.timeline.map((item) => (
                    <div key={`${item.kind}-${item.id}`} className="flex flex-wrap items-start justify-between gap-2 px-3 py-2.5 text-xs">
                      <div className="min-w-0 flex-1">
                        <div className="flex flex-wrap items-center gap-1.5">
                          <Badge tone="blue">{item.kind}</Badge>
                          {item.is_mock && <Badge tone="amber">MOCK</Badge>}
                          {item.status && <StatusBadge status={item.status} />}
                          {item.stage && <Badge tone="slate">{item.stage}</Badge>}
                          {item.event_type && <span className="font-mono text-[11px] text-slate-500">{item.event_type}</span>}
                        </div>
                        <p className="mt-1 font-medium text-slate-900">
                          {item.summary || item.subject || item.title || item.id}
                        </p>
                      </div>
                      <span className="shrink-0 text-[11px] text-slate-400">
                        {new Date(item.timestamp).toLocaleString()}
                      </span>
                    </div>
                  ))}
                </div>
              )}
            </div>
          </>
        )}
      </CardContent>
    </Card>
  );
}
