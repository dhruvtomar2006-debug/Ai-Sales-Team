"use client";

import React, { Suspense, useEffect, useState } from "react";
import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { apiFetch, formatApiError } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import type { CompanyItem, LeadItem, MeetingItem, MockBookMeetingResult } from "@/lib/types";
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
  Input,
  Select,
  StatusBadge,
} from "@/components/ui/primitives";

function MeetingsWorkflowContent() {
  const { user } = useAuth();
  const qc = useQueryClient();
  const searchParams = useSearchParams();
  const canMutate = user?.role !== "viewer";

  const [leadId, setLeadId] = useState<string>("");
  const [title, setTitle] = useState<string>("[MOCK] Discovery Call");
  const [startIso, setStartIso] = useState<string>("2026-12-28T10:00:00Z");
  const [endIso, setEndIso] = useState<string>("2026-12-28T10:30:00Z");
  const [timelineLeadId, setTimelineLeadId] = useState<string | null>(null);
  const [bookingResult, setBookingResult] = useState<MockBookMeetingResult | null>(null);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  useEffect(() => {
    const paramLead = searchParams.get("leadId");
    if (paramLead) {
      setLeadId(paramLead);
      setTimelineLeadId(paramLead);
    }
  }, [searchParams]);

  const leadsQuery = useQuery({
    queryKey: ["workspace-leads"],
    queryFn: () => apiFetch<{ items: LeadItem[] }>("/api/v1/workspace/leads"),
  });

  const companiesQuery = useQuery({
    queryKey: ["workspace-companies"],
    queryFn: () => apiFetch<{ items: CompanyItem[] }>("/api/v1/workspace/companies"),
  });

  const meetingsQuery = useQuery({
    queryKey: ["workspace-meetings"],
    queryFn: () => apiFetch<{ items: MeetingItem[] }>("/api/v1/workspace/meetings"),
  });

  const bookMutation = useMutation({
    mutationFn: () => {
      if (!leadId) {
        throw new Error("Select a lead before booking a mock meeting.");
      }
      return apiFetch<MockBookMeetingResult>("/api/v1/meetings/mock-book", {
        method: "POST",
        body: JSON.stringify({
          lead_id: leadId,
          title,
          start_iso: startIso,
          end_iso: endIso,
        }),
      });
    },
    onSuccess: async (res) => {
      setErrorMsg(null);
      setBookingResult(res);
      setTimelineLeadId(leadId);
      await Promise.all([
        qc.invalidateQueries({ queryKey: ["workspace-meetings"] }),
        qc.invalidateQueries({ queryKey: ["workspace-deals"] }),
        qc.invalidateQueries({ queryKey: ["workspace-leads"] }),
        qc.invalidateQueries({ queryKey: ["workspace-overview"] }),
        qc.invalidateQueries({ queryKey: ["lead-timeline"] }),
      ]);
    },
    onError: (err) => {
      setErrorMsg(formatApiError(err, "Mock meeting booking failed."));
    },
  });

  const companiesById = new Map((companiesQuery.data?.items || []).map((c) => [c.id, c]));
  const leads = leadsQuery.data?.items || [];
  const meetings = meetingsQuery.data?.items || [];

  return (
    <AppShell
      title="Meetings Calendar (MOCK)"
      subtitle="Book simulated discovery meetings, enforce slot overlap conflict protection, and update CRM deals"
    >
      <MockModeBanner context="Calendar availability and confirmations use MockCalendarProvider (Phase 2)." />

      <div className="flex flex-wrap items-center justify-between gap-2 text-xs">
        <div className="flex gap-2">
          <Link href="/inbox">
            <Button size="sm" variant="outline">
              ← Back to Inbox
            </Button>
          </Link>
          <Link href="/deals">
            <Button size="sm" variant="outline">
              View CRM Deals →
            </Button>
          </Link>
          <Link href="/analytics">
            <Button size="sm" variant="outline">
              Generate Daily Report →
            </Button>
          </Link>
        </div>
      </div>

      {!canMutate && (
        <InlineAlert
          tone="info"
          message={`Your role (${user?.role}) is read-only. You can inspect booked meetings and lead timelines.`}
        />
      )}

      {errorMsg && <InlineAlert tone="error" title="Booking Blocked / Conflict" message={errorMsg} />}

      {bookingResult && (
        <InlineAlert
          tone="success"
          title={`[MOCK] Meeting Confirmed (${bookingResult.provider_event_id})`}
          message={`Booked slot ${bookingResult.calendar_slot_key} and created/updated CRM deal (${bookingResult.deal_id}) at stage 'Meeting Booked'.`}
        />
      )}

      <div className="grid gap-6 lg:grid-cols-2">
        <Card>
          <CardHeader>
            <CardTitle>Book MOCK Discovery Meeting</CardTitle>
            <CardDescription>
              Acquires atomic lead lock, checks overlapping active meetings (`409 Conflict` on double-booking), and advances Deal stage.
            </CardDescription>
          </CardHeader>
          <CardContent className="space-y-4">
            <div>
              <label className="mb-1 block text-xs font-medium text-slate-700" htmlFor="meeting-lead-select">
                Lead / Company
              </label>
              <Select
                id="meeting-lead-select"
                value={leadId}
                onChange={(e) => setLeadId(e.target.value)}
                disabled={!canMutate}
              >
                <option value="">Select a lead...</option>
                {leads.map((ld) => {
                  const comp = ld.company_id ? companiesById.get(ld.company_id) : undefined;
                  return (
                    <option key={ld.id} value={ld.id}>
                      {comp?.name || ld.id} ({ld.status})
                    </option>
                  );
                })}
              </Select>
            </div>

            <div>
              <label className="mb-1 block text-xs font-medium text-slate-700" htmlFor="meeting-title-input">
                Meeting Title
              </label>
              <Input
                id="meeting-title-input"
                value={title}
                onChange={(e) => setTitle(e.target.value)}
                disabled={!canMutate}
              />
            </div>

            <div className="grid gap-3 sm:grid-cols-2">
              <div>
                <label className="mb-1 block text-xs font-medium text-slate-700" htmlFor="meeting-start-input">
                  Start Time (ISO-8601 UTC)
                </label>
                <Input
                  id="meeting-start-input"
                  value={startIso}
                  onChange={(e) => setStartIso(e.target.value)}
                  disabled={!canMutate}
                />
              </div>
              <div>
                <label className="mb-1 block text-xs font-medium text-slate-700" htmlFor="meeting-end-input">
                  End Time (ISO-8601 UTC)
                </label>
                <Input
                  id="meeting-end-input"
                  value={endIso}
                  onChange={(e) => setEndIso(e.target.value)}
                  disabled={!canMutate}
                />
              </div>
            </div>

            <Button
              disabled={!canMutate || !leadId || bookMutation.isPending}
              onClick={() => bookMutation.mutate()}
            >
              {bookMutation.isPending ? "Booking..." : "Book MOCK Meeting"}
            </Button>
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <CardTitle>Booked Meetings ({meetings.length})</CardTitle>
            <CardDescription>Confirmed simulated meetings persisted in tenant database.</CardDescription>
          </CardHeader>
          <CardContent>
            {meetingsQuery.isLoading ? (
              <p className="text-sm text-slate-500">Loading meetings...</p>
            ) : meetings.length === 0 ? (
              <EmptyState
                title="No meetings booked yet"
                description="Use the form on the left to book a simulated meeting after a positive prospect reply."
              />
            ) : (
              <div className="space-y-3">
                {meetings.map((mt) => (
                  <div
                    key={mt.id}
                    className="flex flex-wrap items-center justify-between gap-2 rounded-md border border-slate-200 bg-slate-50 p-3 text-xs"
                  >
                    <div>
                      <div className="flex flex-wrap items-center gap-1.5">
                        <span className="font-semibold text-slate-900">{mt.title}</span>
                        {mt.is_mock && <Badge tone="amber">MOCK</Badge>}
                        <StatusBadge status={mt.status} />
                      </div>
                      <p className="mt-1 text-slate-600">
                        {new Date(mt.scheduled_start).toLocaleString()}
                        {mt.scheduled_end ? ` → ${new Date(mt.scheduled_end).toLocaleTimeString()}` : ""}
                      </p>
                    </div>
                    {mt.lead_id && (
                      <Button size="sm" variant="outline" onClick={() => setTimelineLeadId(mt.lead_id)}>
                        View Lead Timeline
                      </Button>
                    )}
                  </div>
                ))}
              </div>
            )}
          </CardContent>
        </Card>
      </div>

      {timelineLeadId && (
        <LeadTimelinePanel leadId={timelineLeadId} onClose={() => setTimelineLeadId(null)} />
      )}
    </AppShell>
  );
}

export default function MeetingsPage() {
  return (
    <Suspense
      fallback={
        <AppShell title="Meetings Calendar (MOCK)">
          <p className="text-sm text-slate-500">Loading Meetings Calendar...</p>
        </AppShell>
      }
    >
      <MeetingsWorkflowContent />
    </Suspense>
  );
}
