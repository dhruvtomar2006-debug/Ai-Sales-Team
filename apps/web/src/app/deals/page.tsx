"use client";

import React, { useState } from "react";
import Link from "next/link";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { apiFetch, formatApiError } from "@/lib/api";
import { useAuth } from "@/lib/auth";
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
  Input,
  Select,
  StatusBadge,
} from "@/components/ui/primitives";

const STAGES = [
  "New",
  "Researched",
  "Qualified",
  "Contacted",
  "Replied",
  "Interested",
  "Meeting Booked",
  "Proposal Sent",
  "Negotiation",
  "Won",
  "Lost",
];

interface TransitionResponse {
  status: string;
  deal_id: string;
  stage?: string;
  approval_request_id?: string;
  message?: string;
  handover_packet?: { deal_title: string; company_name?: string | null; value_usd?: number | null } | null;
}

export default function DealsPage() {
  const { user } = useAuth();
  const qc = useQueryClient();
  const canMutate = user?.role !== "viewer";

  const [selectedLeadId, setSelectedLeadId] = useState<string | null>(null);
  const [newTitle, setNewTitle] = useState("");
  const [newValue, setNewValue] = useState("");
  const [newStage, setNewStage] = useState("Qualified");
  const [stageSelection, setStageSelection] = useState<Record<string, string>>({});
  const [feedback, setFeedback] = useState<string | null>(null);
  const [approvalHint, setApprovalHint] = useState<string | null>(null);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  const dealsQuery = useQuery({
    queryKey: ["workspace-deals"],
    queryFn: () => apiFetch<{ items: DealItem[] }>("/api/v1/workspace/deals"),
  });

  const meetingsQuery = useQuery({
    queryKey: ["workspace-meetings"],
    queryFn: () => apiFetch<{ items: MeetingItem[] }>("/api/v1/workspace/meetings"),
  });

  const createDealMutation = useMutation({
    mutationFn: () =>
      apiFetch<DealItem>("/api/v1/deals", {
        method: "POST",
        body: JSON.stringify({
          title: newTitle.trim(),
          stage: newStage,
          value_usd: newValue ? Number(newValue) : null,
          is_mock: false,
        }),
      }),
    onSuccess: async (res) => {
      setErrorMsg(null);
      setApprovalHint(null);
      setFeedback(`Created deal "${res.title}" in stage ${res.stage}.`);
      setNewTitle("");
      setNewValue("");
      await qc.invalidateQueries({ queryKey: ["workspace-deals"] });
    },
    onError: (err) => setErrorMsg(formatApiError(err, "Failed to create deal.")),
  });

  const transitionMutation = useMutation({
    mutationFn: ({ dealId, targetStage }: { dealId: string; targetStage: string }) =>
      apiFetch<TransitionResponse>(`/api/v1/deals/${dealId}/stage`, {
        method: "PATCH",
        body: JSON.stringify({ target_stage: targetStage }),
      }),
    onSuccess: async (res) => {
      setErrorMsg(null);
      if (res.status === "needs_approval") {
        setFeedback(null);
        setApprovalHint(
          `${res.message} Request ID: ${res.approval_request_id}. Approve it in Approval Center, then click Update Stage again.`
        );
      } else {
        setApprovalHint(null);
        setFeedback(
          res.handover_packet
            ? `Deal transitioned to Won and Customer Handover (#50) task & packet prepared!`
            : `Deal transitioned cleanly to stage "${res.stage}".`
        );
      }
      await qc.invalidateQueries({ queryKey: ["workspace-deals"] });
    },
    onError: (err) => setErrorMsg(formatApiError(err, "Deal stage transition rejected.")),
  });

  const deals = dealsQuery.data?.items || [];
  const meetings = meetingsQuery.data?.items || [];
  const mockDealsCount = deals.filter((d) => d.is_mock).length;
  const realDealsCount = deals.filter((d) => !d.is_mock).length;

  return (
    <AppShell
      title="CRM & Deal Pipeline (Phase 7)"
      subtitle="Validated stage progression, owner-approved Sales Closing (#38), and Customer Handover (#50)"
    >
      <MockModeBanner context="Deals created from simulated meeting bookings are tagged MOCK and separated from real pipeline revenue." />

      <div className="flex flex-wrap items-center justify-between gap-2 text-xs">
        <div className="flex gap-2">
          <Link href="/meetings">
            <Button size="sm" variant="outline">
              ← Back to Meetings
            </Button>
          </Link>
          <Link href="/revenue">
            <Button size="sm" variant="outline">
              Revenue Intelligence →
            </Button>
          </Link>
          <Link href="/approvals">
            <Button size="sm" variant="outline">
              Approval Center
            </Button>
          </Link>
        </div>
      </div>

      {feedback && <InlineAlert tone="success" message={feedback} />}
      {approvalHint && <InlineAlert tone="warning" title="Sales Closing Approval Required (#38)" message={approvalHint} />}
      {errorMsg && <InlineAlert tone="error" message={errorMsg} />}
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
          <CardContent className="pt-2 text-xs text-amber-800">Simulated pipeline only</CardContent>
        </Card>
        <Card>
          <CardHeader className="pb-2">
            <CardDescription>Booked Meetings</CardDescription>
            <CardTitle className="text-2xl tabular-nums">{meetings.length}</CardTitle>
          </CardHeader>
          <CardContent className="pt-2 text-xs text-slate-500">Synced with calendar confirmations</CardContent>
        </Card>
      </div>

      {canMutate && (
        <Card>
          <CardHeader>
            <CardTitle>Create Pipeline Deal</CardTitle>
            <CardDescription>New deals cannot skip directly to Won without Sales Closing approval.</CardDescription>
          </CardHeader>
          <CardContent className="grid gap-3 md:grid-cols-4">
            <Input placeholder="Deal title (e.g. Acme Annual Plan)" value={newTitle} onChange={(e) => setNewTitle(e.target.value)} />
            <Input type="number" min={0} placeholder="Value (USD, optional)" value={newValue} onChange={(e) => setNewValue(e.target.value)} />
            <Select value={newStage} onChange={(e) => setNewStage(e.target.value)}>
              {STAGES.filter((s) => s !== "Won").map((s) => (
                <option key={s} value={s}>{s}</option>
              ))}
            </Select>
            <Button disabled={newTitle.trim().length < 2 || createDealMutation.isPending} onClick={() => createDealMutation.mutate()}>
              {createDealMutation.isPending ? "Creating..." : "Create Deal"}
            </Button>
          </CardContent>
        </Card>
      )}

      <Card>
        <CardHeader>
          <CardTitle>Pipeline Deals ({deals.length})</CardTitle>
          <CardDescription>Transition stages cleanly or inspect lead timelines.</CardDescription>
        </CardHeader>
        <CardContent>
          {dealsQuery.isLoading ? (
            <p className="text-sm text-slate-500">Loading deals...</p>
          ) : deals.length === 0 ? (
            <EmptyState
              title="No pipeline deals yet"
              description="Create a deal above or book a discovery meeting to advance an interested lead into 'Meeting Booked'."
            />
          ) : (
            <div className="space-y-3">
              {deals.map((deal) => {
                const chosenStage = stageSelection[deal.id] ?? deal.stage;
                return (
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
                    <div className="flex flex-wrap items-center gap-2">
                      {canMutate && (
                        <>
                          <Select
                            className="w-40"
                            value={chosenStage}
                            onChange={(e) => setStageSelection((prev) => ({ ...prev, [deal.id]: e.target.value }))}
                          >
                            {STAGES.map((s) => (
                              <option key={s} value={s}>{s}</option>
                            ))}
                          </Select>
                          <Button
                            size="sm"
                            variant="secondary"
                            disabled={transitionMutation.isPending || chosenStage === deal.stage}
                            onClick={() => transitionMutation.mutate({ dealId: deal.id, targetStage: chosenStage })}
                          >
                            Update Stage
                          </Button>
                        </>
                      )}
                      {deal.lead_id && (
                        <Button size="sm" variant="outline" onClick={() => setSelectedLeadId(deal.lead_id)}>
                          Inspect Timeline
                        </Button>
                      )}
                    </div>
                  </div>
                );
              })}
            </div>
          )}
        </CardContent>
      </Card>

      {selectedLeadId && <LeadTimelinePanel leadId={selectedLeadId} onClose={() => setSelectedLeadId(null)} />}
    </AppShell>
  );
}
