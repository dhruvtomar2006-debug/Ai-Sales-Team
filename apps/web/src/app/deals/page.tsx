"use client";

import React, { useState } from "react";
import Link from "next/link";
import { useQuery } from "@tanstack/react-query";
import { apiFetch, formatApiError } from "@/lib/api";
import type { DealItem, MeetingItem } from "@/lib/types";
import { AppShell } from "@/components/AppShell";
import { LeadTimelinePanel } from "@/components/LeadTimelinePanel";
import { MockModeBanner } from "@/components/MockModeBanner";
import {
  Badge,
  Button,
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
  EmptyState,
  InlineAlert,
  StatusBadge,
} from "@/components/ui/primitives";

export default function DealsPage() {
  const [selectedLeadId, setSelectedLeadId] = useState<string | null>(null);

  const dealsQuery = useQuery({
    queryKey: ["workspace-deals"],
    queryFn: () => apiFetch<{ items: DealItem[] }>("/api/v1/workspace/deals"),
  });

  const meetingsQuery = useQuery({
    queryKey: ["workspace-meetings"],
    queryFn: () => apiFetch<{ items: MeetingItem[] }>("/api/v1/workspace/meetings"),
  });

  const deals = dealsQuery.data?.items || [];
  const meetings = meetingsQuery.data?.items || [];
  const mockDealsCount = deals.filter((d) => d.is_mock).length;
  const realDealsCount = deals.filter((d) => !d.is_mock).length;

  return (
    <AppShell
      title="CRM & Deal Pipeline"
      subtitle="Internal CRM deal pipeline progression and chronological lead timelines"
    >
      <MockModeBanner context="Deals created from Phase 2 simulated meeting bookings are tagged MOCK and never counted as real revenue." />

      <div className="flex flex-wrap items-center justify-between gap-2 text-xs">
        <div className="flex gap-2">
          <Link href="/meetings">
            <Button size="sm" variant="outline">
              ← Back to Meetings
            </Button>
          </Link>
          <Link href="/analytics">
            <Button size="sm" variant="outline">
              View Reports & Analytics →
            </Button>
          </Link>
        </div>
      </div>

      {dealsQuery.isError && <InlineAlert tone="error" message={formatApiError(dealsQuery.error)} />}

      <div className="grid gap-4 sm:grid-cols-3">
        <Card>
          <CardHeader className="pb-2">
            <CardDescription>Real Non-Mock Deals</CardDescription>
            <CardTitle className="text-2xl tabular-nums">{realDealsCount}</CardTitle>
          </CardHeader>
          <CardContent className="pt-2 text-xs text-slate-500">Live production deals only</CardContent>
        </Card>
        <Card>
          <CardHeader className="pb-2">
            <CardDescription>MOCK Simulated Deals</CardDescription>
            <CardTitle className="text-2xl tabular-nums">{mockDealsCount}</CardTitle>
          </CardHeader>
          <CardContent className="pt-2 text-xs text-amber-800">Simulated Phase 2 pipeline</CardContent>
        </Card>
        <Card>
          <CardHeader className="pb-2">
            <CardDescription>Booked Meetings</CardDescription>
            <CardTitle className="text-2xl tabular-nums">{meetings.length}</CardTitle>
          </CardHeader>
          <CardContent className="pt-2 text-xs text-slate-500">Synced with calendar confirmations</CardContent>
        </Card>
      </div>

      <Card>
        <CardHeader>
          <CardTitle>Pipeline Deals ({deals.length})</CardTitle>
          <CardDescription>Select any deal to open its full chronological CRM lead timeline.</CardDescription>
        </CardHeader>
        <CardContent>
          {dealsQuery.isLoading ? (
            <p className="text-sm text-slate-500">Loading deals...</p>
          ) : deals.length === 0 ? (
            <EmptyState
              title="No pipeline deals yet"
              description="Book a mock discovery meeting to advance an interested lead into the 'Meeting Booked' deal stage."
              action={
                <Link href="/meetings">
                  <Button size="sm">Open Meetings Calendar</Button>
                </Link>
              }
            />
          ) : (
            <div className="space-y-3">
              {deals.map((deal) => (
                <div
                  key={deal.id}
                  className="flex flex-wrap items-center justify-between gap-3 rounded-md border border-slate-200 bg-slate-50 p-4 text-xs"
                >
                  <div className="space-y-1">
                    <div className="flex flex-wrap items-center gap-2">
                      <span className="text-sm font-semibold text-slate-900">{deal.title}</span>
                      {deal.is_mock && <Badge tone="amber">MOCK</Badge>}
                      <Badge tone="blue">{deal.stage}</Badge>
                      <StatusBadge status={deal.outcome} />
                    </div>
                    <p className="text-slate-600">
                      Value:{" "}
                      {deal.value_usd !== null && deal.value_usd !== undefined
                        ? `$${deal.value_usd.toLocaleString()}`
                        : "Unassigned (never fabricated)"}
                    </p>
                  </div>
                  {deal.lead_id && (
                    <Button size="sm" variant="outline" onClick={() => setSelectedLeadId(deal.lead_id)}>
                      Inspect Lead Timeline
                    </Button>
                  )}
                </div>
              ))}
            </div>
          )}
        </CardContent>
      </Card>

      {selectedLeadId && <LeadTimelinePanel leadId={selectedLeadId} onClose={() => setSelectedLeadId(null)} />}
    </AppShell>
  );
}
