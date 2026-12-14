"use client";

import React, { useState } from "react";
import Link from "next/link";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { apiFetch, formatApiError } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import type { ApprovalItem, EmailDetail, KillSwitchItem, MockSendResult } from "@/lib/types";
import { AppShell } from "@/components/AppShell";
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
  StatusBadge,
} from "@/components/ui/primitives";

interface DecideResponse {
  id: string;
  status: string;
  decision_note?: string | null;
  mock_execution?: MockSendResult;
}

export default function ApprovalsPage() {
  const { user } = useAuth();
  const qc = useQueryClient();
  const canDecide = user?.role === "owner" || user?.role === "manager";

  const [note, setNote] = useState("");
  const [feedback, setFeedback] = useState<string | null>(null);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);
  const [inspectedEmail, setInspectedEmail] = useState<EmailDetail | null>(null);
  const [inspectLoadingId, setInspectLoadingId] = useState<string | null>(null);

  const query = useQuery({
    queryKey: ["approvals"],
    queryFn: () => apiFetch<{ items: ApprovalItem[] }>("/api/v1/control/approvals"),
  });

  const killSwitchesQuery = useQuery({
    queryKey: ["kill-switches"],
    queryFn: () => apiFetch<{ items: KillSwitchItem[] }>("/api/v1/control/kill-switches"),
  });

  const decideMutation = useMutation({
    mutationFn: ({ id, decision, executeMock = false }: { id: string; decision: string; executeMock?: boolean }) =>
      apiFetch<DecideResponse>(`/api/v1/control/approvals/${id}/decide`, {
        method: "POST",
        body: JSON.stringify({
          decision,
          note: note || undefined,
          execute_mock: executeMock,
        }),
      }),
    onSuccess: async (res) => {
      setErrorMsg(null);
      if (res.mock_execution) {
        setFeedback(
          `Approval ${res.id} '${res.status}' and [MOCK] email sent (provider ID: ${res.mock_execution.provider_message_id}).`
        );
      } else {
        setFeedback(`Approval ${res.id} updated to '${res.status}'.`);
      }
      setNote("");
      await Promise.all([
        qc.invalidateQueries({ queryKey: ["approvals"] }),
        qc.invalidateQueries({ queryKey: ["workspace-overview"] }),
        qc.invalidateQueries({ queryKey: ["workspace-emails"] }),
        qc.invalidateQueries({ queryKey: ["email-detail"] }),
        qc.invalidateQueries({ queryKey: ["workspace-leads"] }),
      ]);
    },
    onError: async (err) => {
      setErrorMsg(formatApiError(err, "Decision or mock execution failed."));
      await qc.invalidateQueries({ queryKey: ["approvals"] });
    },
  });

  const handleInspectDraft = async (emailId: string) => {
    setErrorMsg(null);
    setInspectLoadingId(emailId);
    try {
      const detail = await apiFetch<EmailDetail>(`/api/v1/emails/${emailId}`);
      setInspectedEmail(detail);
    } catch (err) {
      setErrorMsg(formatApiError(err, "Could not load draft preview."));
    } finally {
      setInspectLoadingId(null);
    }
  };

  const items = query.data?.items || [];
  const activeKillSwitches = (killSwitchesQuery.data?.items || []).filter((k) => k.is_active);
  const pendingItems = items.filter((i) => i.status === "pending");
  const historyItems = items.filter((i) => i.status !== "pending");

  return (
    <AppShell
      title="Approval Center"
      subtitle="Human Approval Gate — inspect drafts, approve/reject requests, and trigger compliance-checked MOCK sends"
    >
      <div className="flex flex-wrap items-center justify-between gap-2 text-xs">
        <div className="flex flex-wrap gap-2">
          <Link href="/emails">
            <Button size="sm" variant="outline">
              ← Back to Email Drafts
            </Button>
          </Link>
          <Link href="/inbox">
            <Button size="sm" variant="outline">
              Go to Outreach Inbox →
            </Button>
          </Link>
          <Link href="/compliance">
            <Button size="sm" variant="outline">
              Kill Switches & Compliance
            </Button>
          </Link>
        </div>
      </div>

      {!canDecide && (
        <InlineAlert
          tone="info"
          message={`Your role (${user?.role}) can inspect approvals only. Owners and Managers execute approval decisions.`}
        />
      )}

      {activeKillSwitches.length > 0 && (
        <InlineAlert
          tone="warning"
          title="Active Kill Switch Notice"
          message={`Execution is currently blocked by ${activeKillSwitches.length} active kill switch(es): ${activeKillSwitches
            .map((k) => `${k.scope_type}${k.scope_id ? `:${k.scope_id}` : ""} (${k.reason})`)
            .join("; ")}.`}
        />
      )}

      {feedback && <InlineAlert tone="success" message={feedback} />}
      {errorMsg && <InlineAlert tone="error" title="Action Blocked" message={errorMsg} />}
      {query.isError && <InlineAlert tone="error" message={formatApiError(query.error)} />}

      {inspectedEmail && (
        <Card className="border-blue-200">
          <CardHeader>
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div className="flex flex-wrap items-center gap-2">
                <CardTitle>Draft Inspection: {inspectedEmail.subject}</CardTitle>
                {inspectedEmail.is_mock && <Badge tone="amber">MOCK</Badge>}
                <Badge tone="slate">v{inspectedEmail.draft_version}</Badge>
                <StatusBadge status={inspectedEmail.status} />
              </div>
              <Button size="sm" variant="outline" onClick={() => setInspectedEmail(null)}>
                Close Preview
              </Button>
            </div>
            <CardDescription>
              Approved version: {inspectedEmail.approved_draft_version ?? "None"} · Digest:{" "}
              {inspectedEmail.content_sha256 || "n/a"}
            </CardDescription>
          </CardHeader>
          <CardContent>
            <pre className="whitespace-pre-wrap rounded-md border border-slate-200 bg-slate-50 p-4 font-sans text-xs text-slate-800">
              {inspectedEmail.body_text}
            </pre>
          </CardContent>
        </Card>
      )}

      {canDecide && pendingItems.length > 0 && (
        <Card>
          <CardContent className="pt-5">
            <label className="mb-1 block text-xs font-medium text-slate-700" htmlFor="approval-note-input">
              Decision Note (Optional, recorded in immutable Audit Log)
            </label>
            <Input
              id="approval-note-input"
              value={note}
              onChange={(e) => setNote(e.target.value)}
              placeholder="e.g. Grounded copy reviewed, approved for mock delivery"
            />
          </CardContent>
        </Card>
      )}

      {query.isLoading ? (
        <p className="text-sm text-slate-500">Loading approval queue...</p>
      ) : items.length === 0 ? (
        <EmptyState
          title="No approval requests queued"
          description="Pending campaign launches, personalized email drafts, discounts, and escalations appear here."
        />
      ) : (
        <div className="space-y-6">
          <div className="space-y-3">
            <h2 className="text-xs font-semibold uppercase tracking-wider text-slate-500">
              Pending Approval Queue ({pendingItems.length})
            </h2>
            {pendingItems.length === 0 ? (
              <p className="text-xs text-slate-500">No pending approval requests right now.</p>
            ) : (
              pendingItems.map((item) => (
                <Card key={item.id}>
                  <CardHeader>
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <div>
                        <div className="flex flex-wrap items-center gap-2">
                          <CardTitle>{item.summary}</CardTitle>
                          {item.summary.includes("[MOCK]") && <Badge tone="amber">MOCK</Badge>}
                        </div>
                        <CardDescription className="mt-1">
                          Action: {item.action_type} · Resource: {item.resource_type} ({item.resource_id})
                        </CardDescription>
                      </div>
                      <StatusBadge status={item.status} />
                    </div>
                  </CardHeader>
                  <CardContent className="flex flex-wrap items-center justify-between gap-3">
                    <span className="text-xs text-slate-500">
                      Created {new Date(item.created_at).toLocaleString()}
                    </span>
                    <div className="flex flex-wrap gap-2">
                      {item.resource_type === "email_message" && (
                        <Button
                          size="sm"
                          variant="outline"
                          disabled={inspectLoadingId === item.resource_id}
                          onClick={() => handleInspectDraft(item.resource_id)}
                        >
                          {inspectLoadingId === item.resource_id ? "Loading..." : "Inspect Draft"}
                        </Button>
                      )}
                      {canDecide && (
                        <>
                          {item.resource_type === "email_message" && (
                            <Button
                              size="sm"
                              disabled={decideMutation.isPending}
                              onClick={() =>
                                decideMutation.mutate({ id: item.id, decision: "approve", executeMock: true })
                              }
                            >
                              Approve & Send MOCK
                            </Button>
                          )}
                          <Button
                            size="sm"
                            variant={item.resource_type === "email_message" ? "secondary" : "primary"}
                            disabled={decideMutation.isPending}
                            onClick={() => decideMutation.mutate({ id: item.id, decision: "approve" })}
                          >
                            Approve Only
                          </Button>
                          <Button
                            size="sm"
                            variant="outline"
                            disabled={decideMutation.isPending}
                            onClick={() => decideMutation.mutate({ id: item.id, decision: "pause" })}
                          >
                            Pause
                          </Button>
                          <Button
                            size="sm"
                            variant="outline"
                            disabled={decideMutation.isPending}
                            onClick={() => decideMutation.mutate({ id: item.id, decision: "escalate" })}
                          >
                            Escalate
                          </Button>
                          <Button
                            size="sm"
                            variant="danger"
                            disabled={decideMutation.isPending}
                            onClick={() => decideMutation.mutate({ id: item.id, decision: "reject" })}
                          >
                            Reject
                          </Button>
                        </>
                      )}
                    </div>
                  </CardContent>
                </Card>
              ))
            )}
          </div>

          {historyItems.length > 0 && (
            <div className="space-y-2">
              <h2 className="text-xs font-semibold uppercase tracking-wider text-slate-500">
                Approval Decision History ({historyItems.length})
              </h2>
              <div className="divide-y divide-slate-200 rounded-lg border border-slate-200 bg-white">
                {historyItems.map((item) => (
                  <div key={item.id} className="flex flex-wrap items-center justify-between gap-2 px-4 py-3 text-xs">
                    <div className="min-w-0">
                      <p className="font-medium text-slate-900">{item.summary}</p>
                      <p className="text-slate-500">
                        {item.action_type} · {item.resource_type} ({item.resource_id})
                      </p>
                    </div>
                    <div className="flex items-center gap-2">
                      {item.status === "superseded" && <Badge tone="amber">Superseded by newer edit</Badge>}
                      <StatusBadge status={item.status} />
                    </div>
                  </div>
                ))}
              </div>
            </div>
          )}
        </div>
      )}
    </AppShell>
  );
}
