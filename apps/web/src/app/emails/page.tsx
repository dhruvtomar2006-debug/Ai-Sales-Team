"use client";

import React, { useState } from "react";
import Link from "next/link";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { apiFetch, formatApiError } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import type {
  CompanyItem,
  DraftEditResult,
  DraftGenerateResult,
  EmailDetail,
  EmailSummaryItem,
  LeadItem,
  MockSendResult,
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
  Input,
  Select,
  StatusBadge,
  Textarea,
} from "@/components/ui/primitives";

interface DeliverabilityCheckResponse {
  sending_domain: string;
  primary_domain?: string | null;
  is_secondary_domain: boolean;
  checks: Record<string, { status: string; expected: string }>;
  warmup_day: number;
  daily_cap: number;
  sent_today: number;
  ready: boolean;
  warnings: string[];
}

export default function EmailsPage() {
  const { user } = useAuth();
  const qc = useQueryClient();
  const canMutate = user?.role !== "viewer";

  const [selectedLeadId, setSelectedLeadId] = useState<string>("");
  const [selectedEmailId, setSelectedEmailId] = useState<string>("");
  const [editSubject, setEditSubject] = useState<string>("");
  const [editBody, setEditBody] = useState<string>("");
  const [idempotencyKey, setIdempotencyKey] = useState<string>("");
  const [deliverabilityDomain, setDeliverabilityDomain] = useState<string>("");
  const [warmupDay, setWarmupDay] = useState<string>("1");
  const [deliverabilityResult, setDeliverabilityResult] = useState<DeliverabilityCheckResponse | null>(null);
  const [latestDraftMeta, setLatestDraftMeta] = useState<DraftGenerateResult | null>(null);
  const [feedback, setFeedback] = useState<string | null>(null);
  const [warningMsg, setWarningMsg] = useState<string | null>(null);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  const deliverabilityMutation = useMutation({
    mutationFn: () =>
      apiFetch<DeliverabilityCheckResponse>("/api/v1/email/deliverability/check", {
        method: "POST",
        body: JSON.stringify({
          sending_domain: deliverabilityDomain.trim(),
          warmup_day: Math.max(1, Number(warmupDay) || 1),
        }),
      }),
    onSuccess: (res) => {
      setErrorMsg(null);
      setDeliverabilityResult(res);
    },
    onError: (err) => {
      setErrorMsg(formatApiError(err, "Deliverability check failed."));
    },
  });

  const leadsQuery = useQuery({
    queryKey: ["workspace-leads"],
    queryFn: () => apiFetch<{ items: LeadItem[] }>("/api/v1/workspace/leads"),
  });

  const companiesQuery = useQuery({
    queryKey: ["workspace-companies"],
    queryFn: () => apiFetch<{ items: CompanyItem[] }>("/api/v1/workspace/companies"),
  });

  const emailsQuery = useQuery({
    queryKey: ["workspace-emails"],
    queryFn: () => apiFetch<{ items: EmailSummaryItem[] }>("/api/v1/workspace/emails"),
  });

  const detailQuery = useQuery({
    queryKey: ["email-detail", selectedEmailId],
    queryFn: async () => {
      const detail = await apiFetch<EmailDetail>(`/api/v1/emails/${selectedEmailId}`);
      setEditSubject(detail.subject);
      setEditBody(detail.body_text);
      return detail;
    },
    enabled: Boolean(selectedEmailId),
  });

  const refreshAll = async () => {
    await Promise.all([
      qc.invalidateQueries({ queryKey: ["workspace-emails"] }),
      qc.invalidateQueries({ queryKey: ["email-detail"] }),
      qc.invalidateQueries({ queryKey: ["approvals"] }),
      qc.invalidateQueries({ queryKey: ["workspace-overview"] }),
      qc.invalidateQueries({ queryKey: ["workspace-inbox"] }),
      qc.invalidateQueries({ queryKey: ["workspace-leads"] }),
    ]);
  };

  const generateMutation = useMutation({
    mutationFn: () => {
      if (!selectedLeadId) {
        throw new Error("Select a lead before generating a personalized draft.");
      }
      return apiFetch<DraftGenerateResult>(`/api/v1/leads/${selectedLeadId}/drafts`, {
        method: "POST",
        body: JSON.stringify({}),
      });
    },
    onSuccess: async (res) => {
      setErrorMsg(null);
      setWarningMsg(null);
      setLatestDraftMeta(res);
      setSelectedEmailId(res.email_id);
      setFeedback(
        `[MOCK] Draft v${res.draft_version} generated and queued for human approval (${res.approval_request_id}).`
      );
      await refreshAll();
    },
    onError: (err) => {
      setErrorMsg(formatApiError(err, "Draft generation failed."));
    },
  });

  const editMutation = useMutation({
    mutationFn: () =>
      apiFetch<DraftEditResult>(`/api/v1/emails/${selectedEmailId}`, {
        method: "PATCH",
        body: JSON.stringify({ subject: editSubject, body_text: editBody }),
      }),
    onSuccess: async (res) => {
      setErrorMsg(null);
      setFeedback(null);
      setWarningMsg(
        `Draft updated to v${res.draft_version}. Any prior approval was invalidated — fresh human approval (${res.fresh_approval_id}) is required before sending.`
      );
      await refreshAll();
    },
    onError: (err) => {
      setErrorMsg(formatApiError(err, "Draft update failed."));
    },
  });

  const mockSendMutation = useMutation({
    mutationFn: (emailId: string) =>
      apiFetch<MockSendResult>(`/api/v1/emails/${emailId}/mock-send`, {
        method: "POST",
        body: JSON.stringify(idempotencyKey.trim() ? { idempotency_key: idempotencyKey.trim() } : {}),
      }),
    onSuccess: async (res) => {
      setErrorMsg(null);
      setWarningMsg(null);
      setFeedback(
        res.idempotent_replay
          ? `[MOCK IDEMPOTENT REPLAY] No duplicate send executed (provider ID: ${res.provider_message_id}).`
          : `[MOCK] Email sent via MockEmailProvider (provider ID: ${res.provider_message_id}).`
      );
      await refreshAll();
    },
    onError: (err) => {
      setErrorMsg(formatApiError(err, "Mock email send blocked."));
    },
  });

  const companyById = new Map((companiesQuery.data?.items || []).map((c) => [c.id, c]));
  const leads = leadsQuery.data?.items || [];
  const emails = emailsQuery.data?.items || [];
  const detail = detailQuery.data;
  const needsFreshApproval =
    detail &&
    detail.direction === "outbound" &&
    detail.status !== "mock_sent" &&
    detail.approved_draft_version !== detail.draft_version;

  return (
    <AppShell
      title="Email Drafts & Mock Execution"
      subtitle="Company-Brain-grounded outreach drafts with SHA-256 approval integrity and fail-closed compliance gates"
    >
      <MockModeBanner context="All email generation and sending on this page use MockLLMProvider and MockEmailProvider." />

      <div className="flex flex-wrap items-center justify-between gap-2 text-xs">
        <div className="flex gap-2">
          <Link href="/leads">
            <Button size="sm" variant="outline">
              ← Back to Leads
            </Button>
          </Link>
          <Link href="/approvals">
            <Button size="sm" variant="outline">
              Open Approval Center
            </Button>
          </Link>
          <Link href="/inbox">
            <Button size="sm" variant="outline">
              Go to Outreach Inbox →
            </Button>
          </Link>
        </div>
      </div>

      {!canMutate && (
        <InlineAlert
          tone="info"
          message={`Your role (${user?.role}) is read-only. You can inspect drafts, citations, and versions without modifying or sending.`}
        />
      )}
      {errorMsg && <InlineAlert tone="error" title="Action Blocked / Validation Error" message={errorMsg} />}
      {warningMsg && <InlineAlert tone="warning" title="Fresh Approval Required" message={warningMsg} />}
      {feedback && <InlineAlert tone="success" message={feedback} />}

      {/* Generate Personalized Draft Card */}
      <Card>
        <CardHeader>
          <CardTitle>Generate Personalized MOCK Draft</CardTitle>
          <CardDescription>
            Retrieves tenant Company Brain documents, scans for prohibited claims, and queues a pending approval request.
          </CardDescription>
        </CardHeader>
        <CardContent className="space-y-3">
          <div className="flex flex-col gap-3 sm:flex-row sm:items-end">
            <div className="flex-1">
              <label className="mb-1 block text-xs font-medium text-slate-700" htmlFor="draft-lead-select">
                Target Lead
              </label>
              <Select
                id="draft-lead-select"
                value={selectedLeadId}
                onChange={(e) => setSelectedLeadId(e.target.value)}
                disabled={!canMutate}
              >
                <option value="">Select a lead...</option>
                {leads.map((ld) => {
                  const comp = ld.company_id ? companyById.get(ld.company_id) : undefined;
                  return (
                    <option key={ld.id} value={ld.id}>
                      {comp?.name || ld.id} — {ld.status} (Score: {ld.qualification_score ?? "Unscored"})
                    </option>
                  );
                })}
              </Select>
            </div>
            <Button
              disabled={!canMutate || !selectedLeadId || generateMutation.isPending}
              onClick={() => generateMutation.mutate()}
            >
              {generateMutation.isPending ? "Generating..." : "Generate Personalized Draft"}
            </Button>
          </div>

          {latestDraftMeta && (
            <div className="rounded-md border border-slate-200 bg-slate-50 p-3 text-xs text-slate-700">
              <p className="font-semibold text-slate-900">Company Brain Grounding Citations</p>
              <p className="mt-1">
                Citations:{" "}
                {latestDraftMeta.brain_citations.length > 0
                  ? latestDraftMeta.brain_citations.join(", ")
                  : "None matched in Brain"}
              </p>
              {latestDraftMeta.brain_gaps.length > 0 && (
                <p className="mt-1 text-amber-800">Brain gaps flagged: {latestDraftMeta.brain_gaps.join("; ")}</p>
              )}
            </div>
          )}
        </CardContent>
      </Card>

      <div className="grid gap-6 lg:grid-cols-5">
        {/* Drafts / Messages List */}
        <Card className="lg:col-span-2">
          <CardHeader>
            <CardTitle>Tenant Emails & Drafts ({emails.length})</CardTitle>
            <CardDescription>Click a draft to inspect content, edit copy, or trigger mock send.</CardDescription>
          </CardHeader>
          <CardContent>
            {emailsQuery.isLoading ? (
              <p className="text-sm text-slate-500">Loading emails...</p>
            ) : emails.length === 0 ? (
              <EmptyState
                title="No email drafts yet"
                description="Select an imported lead above to generate your first Company-Brain-grounded MOCK email draft."
              />
            ) : (
              <div className="space-y-2">
                {emails.map((em) => {
                  const isSelected = em.id === selectedEmailId;
                  const approvalStale =
                    em.direction === "outbound" &&
                    em.status !== "mock_sent" &&
                    em.approved_draft_version !== em.draft_version;
                  return (
                    <button
                      key={em.id}
                      type="button"
                      onClick={() => {
                        setErrorMsg(null);
                        setSelectedEmailId(em.id);
                      }}
                      className={`w-full rounded-md border p-3 text-left transition-colors ${
                        isSelected
                          ? "border-blue-600 bg-blue-50/70"
                          : "border-slate-200 bg-white hover:bg-slate-50"
                      }`}
                    >
                      <div className="flex flex-wrap items-center justify-between gap-1.5">
                        <div className="flex flex-wrap items-center gap-1">
                          {em.is_mock && <Badge tone="amber">MOCK</Badge>}
                          <Badge tone="slate">{em.direction}</Badge>
                          <StatusBadge status={em.status} />
                        </div>
                        <span className="text-[11px] text-slate-500">v{em.draft_version}</span>
                      </div>
                      <p className="mt-1.5 truncate text-xs font-semibold text-slate-900">{em.subject}</p>
                      <p className="mt-0.5 text-[11px] text-slate-500">
                        {approvalStale
                          ? "Pending / Needs fresh human approval"
                          : em.status === "mock_sent"
                          ? `Sent v${em.draft_version}`
                          : `Approved v${em.approved_draft_version}`}
                      </p>
                    </button>
                  );
                })}
              </div>
            )}
          </CardContent>
        </Card>

        {/* Draft Inspector, Editor, and Mock Send */}
        <Card className="lg:col-span-3">
          <CardHeader>
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div>
                <CardTitle>Draft Inspector & Version Integrity</CardTitle>
                <CardDescription>
                  Edits automatically clear previous approvals (`approved_draft_version = null`) and require re-approval.
                </CardDescription>
              </div>
              {detail && detail.is_mock && <Badge tone="amber">MOCK</Badge>}
            </div>
          </CardHeader>
          <CardContent className="space-y-4">
            {!selectedEmailId ? (
              <p className="text-sm text-slate-500">Select an email from the list to inspect or edit it.</p>
            ) : detailQuery.isLoading ? (
              <p className="text-sm text-slate-500">Loading draft details...</p>
            ) : detailQuery.isError ? (
              <InlineAlert tone="error" message={formatApiError(detailQuery.error)} />
            ) : detail ? (
              <>
                <div className="flex flex-wrap items-center gap-2 text-xs">
                  <StatusBadge status={detail.status} />
                  <Badge tone="slate">Draft Version: v{detail.draft_version}</Badge>
                  <Badge tone={detail.approved_draft_version === detail.draft_version ? "emerald" : "amber"}>
                    Approved Version:{" "}
                    {detail.approved_draft_version !== null ? `v${detail.approved_draft_version}` : "None (unapproved)"}
                  </Badge>
                  {detail.provider_message_id && (
                    <Badge tone="slate">Provider ID: {detail.provider_message_id}</Badge>
                  )}
                </div>

                {needsFreshApproval && (
                  <InlineAlert
                    tone="warning"
                    title="Approval Required Before Mock Send"
                    message={`Current draft is v${detail.draft_version}, while approved_draft_version is ${detail.approved_draft_version ?? "none"}. Approve this version in Approval Center before sending.`}
                  />
                )}

                {detail.content_sha256 && (
                  <p className="truncate font-mono text-[11px] text-slate-500">
                    SHA-256 Digest: {detail.content_sha256}
                  </p>
                )}

                {detail.direction === "outbound" && detail.status !== "mock_sent" ? (
                  <div className="space-y-3">
                    <div>
                      <label className="mb-1 block text-xs font-medium text-slate-700" htmlFor="edit-subject-input">
                        Subject
                      </label>
                      <Input
                        id="edit-subject-input"
                        value={editSubject}
                        onChange={(e) => setEditSubject(e.target.value)}
                        disabled={!canMutate}
                      />
                    </div>
                    <div>
                      <label className="mb-1 block text-xs font-medium text-slate-700" htmlFor="edit-body-textarea">
                        Body Text
                      </label>
                      <Textarea
                        id="edit-body-textarea"
                        className="min-h-[160px]"
                        value={editBody}
                        onChange={(e) => setEditBody(e.target.value)}
                        disabled={!canMutate}
                      />
                    </div>

                    <div>
                      <label className="mb-1 block text-xs font-medium text-slate-700" htmlFor="send-idempotency-input">
                        Idempotency Key (Optional, prevents duplicate mock sends)
                      </label>
                      <Input
                        id="send-idempotency-input"
                        value={idempotencyKey}
                        onChange={(e) => setIdempotencyKey(e.target.value)}
                        placeholder={`mock-send:${detail.id}:v${detail.draft_version}`}
                        disabled={!canMutate}
                      />
                    </div>

                    <div className="flex flex-wrap gap-2">
                      {canMutate && (
                        <>
                          <Button
                            variant="secondary"
                            disabled={editMutation.isPending}
                            onClick={() => editMutation.mutate()}
                          >
                            {editMutation.isPending ? "Saving Edit..." : "Save Edit (Invalidates Prior Approval)"}
                          </Button>
                          <Button
                            disabled={mockSendMutation.isPending}
                            onClick={() => mockSendMutation.mutate(detail.id)}
                          >
                            {mockSendMutation.isPending ? "Executing..." : "Execute MOCK Send"}
                          </Button>
                        </>
                      )}
                      <Link href="/approvals">
                        <Button variant="outline">Review in Approval Center</Button>
                      </Link>
                    </div>
                  </div>
                ) : (
                  <div className="space-y-3 rounded-md border border-slate-200 bg-slate-50 p-4 text-sm">
                    <p className="font-semibold text-slate-900">{detail.subject}</p>
                    <pre className="whitespace-pre-wrap font-sans text-xs text-slate-700">{detail.body_text}</pre>
                    {detail.status === "mock_sent" && canMutate && (
                      <div className="pt-2">
                        <Button
                          size="sm"
                          variant="outline"
                          disabled={mockSendMutation.isPending}
                          onClick={() => mockSendMutation.mutate(detail.id)}
                        >
                          Replay Same Send Request (Test Idempotency)
                        </Button>
                      </div>
                    )}
                  </div>
                )}
              </>
            ) : null}
          </CardContent>
        </Card>
      </div>

      <Card>
        <CardHeader>
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div>
              <CardTitle>Deliverability Setup Wizard (SPF / DKIM / DMARC & Warm-up)</CardTitle>
              <CardDescription>
                Spec §6.2: Verify a dedicated secondary sending domain and monitor inbox warm-up daily send caps before live outreach.
              </CardDescription>
            </div>
            <Badge tone="slate">Phase 5 Guard</Badge>
          </div>
        </CardHeader>
        <CardContent className="space-y-4">
          <div className="grid gap-3 md:grid-cols-4">
            <div className="md:col-span-2">
              <label className="mb-1 block text-xs font-medium text-slate-700" htmlFor="deliverability-domain-input">
                Dedicated Sending Domain
              </label>
              <Input
                id="deliverability-domain-input"
                placeholder="outreach.yourcompany.com"
                value={deliverabilityDomain}
                onChange={(e) => setDeliverabilityDomain(e.target.value)}
              />
            </div>
            <div>
              <label className="mb-1 block text-xs font-medium text-slate-700" htmlFor="deliverability-warmup-input">
                Warm-up Day
              </label>
              <Input
                id="deliverability-warmup-input"
                type="number"
                min={1}
                max={365}
                value={warmupDay}
                onChange={(e) => setWarmupDay(e.target.value)}
              />
            </div>
            <div className="flex items-end">
              <Button
                className="w-full"
                disabled={!deliverabilityDomain.trim() || deliverabilityMutation.isPending}
                onClick={() => deliverabilityMutation.mutate()}
              >
                {deliverabilityMutation.isPending ? "Checking..." : "Check Deliverability"}
              </Button>
            </div>
          </div>

          {deliverabilityResult && (
            <div className="space-y-3 rounded-md border border-slate-200 bg-slate-50 p-4 text-xs">
              <div className="flex flex-wrap items-center gap-2">
                <Badge tone={deliverabilityResult.is_secondary_domain ? "emerald" : "rose"}>
                  {deliverabilityResult.is_secondary_domain ? "Secondary Domain Valid" : "Main Domain Conflict"}
                </Badge>
                <Badge tone="slate">
                  Warm-up Day {deliverabilityResult.warmup_day}: {deliverabilityResult.sent_today} / {deliverabilityResult.daily_cap} sent today
                </Badge>
                <Badge tone={deliverabilityResult.ready ? "emerald" : "amber"}>
                  {deliverabilityResult.ready ? "DNS Verified" : "DNS Verification Needed"}
                </Badge>
              </div>
              {deliverabilityResult.warnings.length > 0 && (
                <InlineAlert tone="warning" message={deliverabilityResult.warnings.join(" ")} />
              )}
              <div className="grid gap-2 md:grid-cols-3">
                {Object.entries(deliverabilityResult.checks).map(([recordType, info]) => (
                  <div key={recordType} className="rounded border border-slate-200 bg-white p-2.5">
                    <div className="flex items-center justify-between font-semibold uppercase text-slate-900">
                      <span>{recordType}</span>
                      <Badge tone={info.status === "pass" ? "emerald" : "amber"}>{info.status}</Badge>
                    </div>
                    <p className="mt-1 break-all font-mono text-[11px] text-slate-600">{info.expected}</p>
                  </div>
                ))}
              </div>
            </div>
          )}
        </CardContent>
      </Card>
    </AppShell>
  );
}
