"use client";

import React, { useState } from "react";
import Link from "next/link";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { apiFetch, formatApiError } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import type {
  CompanyItem,
  EmailDetail,
  EmailSummaryItem,
  InboxThreadItem,
  LeadItem,
  SimulateReplyResult,
  SuppressionItem,
} from "@/lib/types";
import { AppShell } from "@/components/AppShell";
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
  Textarea,
} from "@/components/ui/primitives";

export default function InboxPage() {
  const { user } = useAuth();
  const qc = useQueryClient();
  const canMutate = user?.role !== "viewer";

  const [selectedThreadId, setSelectedThreadId] = useState<string>("");
  const [replyText, setReplyText] = useState<string>("");
  const [takeoverMsg, setTakeoverMsg] = useState<string | null>(null);
  const [lastResult, setLastResult] = useState<SimulateReplyResult | null>(null);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  const threadsQuery = useQuery({
    queryKey: ["workspace-inbox"],
    queryFn: () => apiFetch<{ items: InboxThreadItem[] }>("/api/v1/workspace/inbox"),
  });

  const emailsQuery = useQuery({
    queryKey: ["workspace-emails"],
    queryFn: () => apiFetch<{ items: EmailSummaryItem[] }>("/api/v1/workspace/emails"),
  });

  const leadsQuery = useQuery({
    queryKey: ["workspace-leads"],
    queryFn: () => apiFetch<{ items: LeadItem[] }>("/api/v1/workspace/leads"),
  });

  const companiesQuery = useQuery({
    queryKey: ["workspace-companies"],
    queryFn: () => apiFetch<{ items: CompanyItem[] }>("/api/v1/workspace/companies"),
  });

  const suppressionQuery = useQuery({
    queryKey: ["suppression-list"],
    queryFn: () => apiFetch<{ items: SuppressionItem[] }>("/api/v1/control/suppression"),
  });

  const threadEmails = (emailsQuery.data?.items || []).filter((e) => e.thread_id === selectedThreadId);

  const threadMessagesDetailQuery = useQuery({
    queryKey: ["thread-email-details", selectedThreadId, threadEmails.map((e) => e.id).join(",")],
    queryFn: async () => {
      const details = await Promise.all(
        threadEmails.map((em) => apiFetch<EmailDetail>(`/api/v1/emails/${em.id}`))
      );
      return details.sort((a, b) => a.created_at.localeCompare(b.created_at));
    },
    enabled: Boolean(selectedThreadId) && threadEmails.length > 0,
  });

  const simulateReplyMutation = useMutation({
    mutationFn: () => {
      if (!selectedThreadId) {
        throw new Error("Select a conversation thread first.");
      }
      if (!replyText.trim()) {
        throw new Error("Enter simulated prospect reply text.");
      }
      return apiFetch<SimulateReplyResult>(`/api/v1/threads/${selectedThreadId}/simulate-reply`, {
        method: "POST",
        body: JSON.stringify({ reply_text: replyText }),
      });
    },
    onSuccess: async (res) => {
      setErrorMsg(null);
      setLastResult(res);
      setReplyText("");
      await Promise.all([
        qc.invalidateQueries({ queryKey: ["workspace-inbox"] }),
        qc.invalidateQueries({ queryKey: ["workspace-emails"] }),
        qc.invalidateQueries({ queryKey: ["thread-email-details"] }),
        qc.invalidateQueries({ queryKey: ["suppression-list"] }),
        qc.invalidateQueries({ queryKey: ["workspace-leads"] }),
        qc.invalidateQueries({ queryKey: ["lead-timeline"] }),
      ]);
    },
    onError: (err) => {
      setErrorMsg(formatApiError(err, "Simulated reply failed."));
    },
  });

  const takeoverMutation = useMutation({
    mutationFn: ({ threadId, enabled }: { threadId: string; enabled: boolean }) =>
      apiFetch<{ thread_id: string; assigned_to_human: boolean; cancelled_scheduled: number }>(
        `/api/v1/threads/${threadId}/takeover`,
        { method: "POST", body: JSON.stringify({ enabled }) }
      ),
    onSuccess: async (res) => {
      setErrorMsg(null);
      setTakeoverMsg(
        res.assigned_to_human
          ? `Human takeover enabled on thread (${res.cancelled_scheduled} scheduled follow-up(s) paused).`
          : "Human takeover cleared; thread returned to compliant queue."
      );
      await qc.invalidateQueries({ queryKey: ["workspace-inbox"] });
    },
    onError: (err) => setErrorMsg(formatApiError(err, "Human takeover update failed.")),
  });

  const leadsById = new Map((leadsQuery.data?.items || []).map((l) => [l.id, l]));
  const companiesById = new Map((companiesQuery.data?.items || []).map((c) => [c.id, c]));
  const threads = threadsQuery.data?.items || [];
  const suppressions = suppressionQuery.data?.items || [];

  const getThreadContextLabel = (threadId: string) => {
    const firstMsg = (emailsQuery.data?.items || []).find((e) => e.thread_id === threadId);
    const lead = firstMsg?.lead_id ? leadsById.get(firstMsg.lead_id) : undefined;
    const company = lead?.company_id ? companiesById.get(lead.company_id) : undefined;
    return {
      companyName: company?.name || "Mock Thread",
      leadId: lead?.id || null,
      subject: firstMsg?.subject || threadId,
    };
  };

  return (
    <AppShell
      title="Outreach Inbox & Simulated Replies"
      subtitle="Inspect mock conversations, classify simulated prospect replies, and verify opt-out suppression enforcement"
    >
      <MockModeBanner context="All inbound replies and classifications in Phase 2 are simulated using untrusted-data sanitization." />

      <div className="flex flex-wrap items-center justify-between gap-2 text-xs">
        <div className="flex gap-2">
          <Link href="/emails">
            <Button size="sm" variant="outline">
              ← Back to Email Drafts
            </Button>
          </Link>
          <Link href="/meetings">
            <Button size="sm" variant="outline">
              Book Meeting →
            </Button>
          </Link>
        </div>
      </div>

      {!canMutate && (
        <InlineAlert
          tone="info"
          message={`Your role (${user?.role}) is read-only. Operators submit simulated replies; you can view threads and suppression status.`}
        />
      )}
      {errorMsg && <InlineAlert tone="error" title="Simulation Error" message={errorMsg} />}
      {takeoverMsg && <InlineAlert tone="info" message={takeoverMsg} />}

      {lastResult && (
        <InlineAlert
          tone={
            lastResult.category === "Unsubscribe" || lastResult.category === "Complaint"
              ? "warning"
              : "success"
          }
          title={`[MOCK] Reply Classified: ${lastResult.category} (${Math.round(lastResult.confidence * 100)}% confidence)`}
          message={
            [
              lastResult.injection_detected ? "Prompt injection flagged & quarantined as untrusted data." : null,
              lastResult.suppressed_added ? "Contact added to tenant Suppression List (all channels blocked immediately)." : null,
              lastResult.cancelled_pending > 0
                ? `Cancelled ${lastResult.cancelled_pending} pending draft(s)/scheduled follow-up(s).`
                : null,
              !lastResult.injection_detected && !lastResult.suppressed_added
                ? "Conversation state and lead status updated cleanly."
                : null,
            ]
              .filter(Boolean)
              .join(" ")
          }
        />
      )}

      <div className="grid gap-6 lg:grid-cols-5">
        {/* Conversation Threads */}
        <Card className="lg:col-span-2">
          <CardHeader>
            <CardTitle>Mock Conversation Threads ({threads.length})</CardTitle>
            <CardDescription>Select a thread to view messages or simulate an inbound reply.</CardDescription>
          </CardHeader>
          <CardContent>
            {threadsQuery.isLoading ? (
              <p className="text-sm text-slate-500">Loading inbox threads...</p>
            ) : threads.length === 0 ? (
              <EmptyState
                title="No email conversation threads yet"
                description="Generate and send a MOCK email draft first to open a conversation thread."
              />
            ) : (
              <div className="space-y-2">
                {threads.map((th) => {
                  const ctxLabel = getThreadContextLabel(th.id);
                  const isSelected = th.id === selectedThreadId;
                  return (
                    <button
                      key={th.id}
                      type="button"
                      onClick={() => {
                        setErrorMsg(null);
                        setSelectedThreadId(th.id);
                      }}
                      className={`w-full rounded-md border p-3 text-left transition-colors ${
                        isSelected
                          ? "border-blue-600 bg-blue-50/70"
                          : "border-slate-200 bg-white hover:bg-slate-50"
                      }`}
                    >
                      <div className="flex flex-wrap items-center justify-between gap-1.5">
                        <span className="text-xs font-semibold text-slate-900">{ctxLabel.companyName}</span>
                        <div className="flex flex-wrap gap-1">
                          <Badge tone="amber">MOCK</Badge>
                          <StatusBadge status={th.stage} />
                        </div>
                      </div>
                      <p className="mt-1 truncate text-[11px] text-slate-600">{ctxLabel.subject}</p>
                      <div className="mt-1 flex flex-wrap gap-1.5">
                        {th.last_classification && (
                          <Badge tone={th.last_classification === "Unsubscribe" ? "rose" : "blue"}>
                            {th.last_classification}
                          </Badge>
                        )}
                        {th.assigned_to_human && <Badge tone="amber">Human Review</Badge>}
                      </div>
                    </button>
                  );
                })}
              </div>
            )}
          </CardContent>
        </Card>

        {/* Thread Detail & Reply Simulator */}
        <Card className="lg:col-span-3">
          <CardHeader>
            <CardTitle>Conversation Messages & Reply Simulator</CardTitle>
            <CardDescription>
              Simulated replies pass untrusted-content checks (`Agent #22`) and trigger immediate opt-out suppression on Unsubscribe/Complaint.
            </CardDescription>
          </CardHeader>
          <CardContent className="space-y-4">
            {!selectedThreadId ? (
              <p className="text-sm text-slate-500">Select a conversation thread on the left to inspect messages.</p>
            ) : (
              <>
                {threadMessagesDetailQuery.isLoading ? (
                  <p className="text-sm text-slate-500">Loading messages...</p>
                ) : (
                  <div className="space-y-2.5">
                    {(threadMessagesDetailQuery.data || []).map((msg) => (
                      <div
                        key={msg.id}
                        className={`rounded-md border p-3 text-xs ${
                          msg.direction === "inbound"
                            ? "border-blue-200 bg-blue-50/50"
                            : "border-slate-200 bg-slate-50"
                        }`}
                      >
                        <div className="flex flex-wrap items-center justify-between gap-2">
                          <div className="flex flex-wrap items-center gap-1.5">
                            <Badge tone={msg.direction === "inbound" ? "blue" : "slate"}>
                              {msg.direction === "inbound" ? "Prospect (Simulated)" : "Outbound Draft/Send"}
                            </Badge>
                            {msg.is_mock && <Badge tone="amber">MOCK</Badge>}
                            <StatusBadge status={msg.status} />
                            {msg.reply_classification && (
                              <Badge tone={msg.reply_classification === "Unsubscribe" ? "rose" : "emerald"}>
                                {msg.reply_classification}
                              </Badge>
                            )}
                          </div>
                          <span className="text-[11px] text-slate-400">
                            {new Date(msg.sent_at || msg.created_at).toLocaleString()}
                          </span>
                        </div>
                        <p className="mt-1.5 font-semibold text-slate-900">{msg.subject}</p>
                        <pre className="mt-1 whitespace-pre-wrap font-sans text-xs text-slate-700">
                          {msg.body_text}
                        </pre>
                      </div>
                    ))}
                  </div>
                )}

                {canMutate && (
                  <div className="space-y-3 border-t border-slate-200 pt-4">
                    <label className="block text-xs font-medium text-slate-700" htmlFor="simulate-reply-input">
                      Simulate Prospect Reply Text
                    </label>
                    <Textarea
                      id="simulate-reply-input"
                      value={replyText}
                      onChange={(e) => setReplyText(e.target.value)}
                      placeholder="e.g. Yes, sounds interesting — let's schedule a meeting Tuesday! OR Please unsubscribe me."
                    />
                    <div className="flex flex-wrap items-center gap-2">
                      <Button
                        disabled={simulateReplyMutation.isPending || !replyText.trim()}
                        onClick={() => simulateReplyMutation.mutate()}
                      >
                        {simulateReplyMutation.isPending ? "Classifying..." : "Submit Simulated Reply"}
                      </Button>
                      <Button
                        variant="outline"
                        size="sm"
                        disabled={takeoverMutation.isPending}
                        onClick={() => {
                          const current = threads.find((t) => t.id === selectedThreadId);
                          takeoverMutation.mutate({ threadId: selectedThreadId, enabled: !(current?.assigned_to_human) });
                        }}
                      >
                        {threads.find((t) => t.id === selectedThreadId)?.assigned_to_human
                          ? "Release Human Takeover"
                          : "Pause Agents (Human Takeover)"}
                      </Button>
                      {getThreadContextLabel(selectedThreadId).leadId && (
                        <Link href={`/meetings?leadId=${getThreadContextLabel(selectedThreadId).leadId}`}>
                          <Button variant="outline" size="sm">
                            Book MOCK Meeting for Lead →
                          </Button>
                        </Link>
                      )}
                    </div>
                  </div>
                )}
              </>
            )}
          </CardContent>
        </Card>
      </div>

      {/* Tenant Suppression List visibility */}
      <Card>
        <CardHeader>
          <CardTitle>Active Suppression List ({suppressions.length})</CardTitle>
          <CardDescription>
            Unsubscribe and Complaint replies add recipients here immediately; `can_send` blocks all future outreach fail-closed.
          </CardDescription>
        </CardHeader>
        <CardContent>
          {suppressions.length === 0 ? (
            <p className="text-xs text-slate-500">No suppressed recipients recorded for this tenant.</p>
          ) : (
            <div className="divide-y divide-slate-200 rounded-md border border-slate-200 bg-white">
              {suppressions.map((s) => (
                <div key={s.id} className="flex flex-wrap items-center justify-between gap-2 px-3 py-2 text-xs">
                  <span className="font-medium text-slate-900">{s.identifier}</span>
                  <div className="flex items-center gap-2">
                    <Badge tone="rose">{s.reason}</Badge>
                    <Badge tone="slate">Channel: {s.channel}</Badge>
                  </div>
                </div>
              ))}
            </div>
          )}
        </CardContent>
      </Card>
    </AppShell>
  );
}
