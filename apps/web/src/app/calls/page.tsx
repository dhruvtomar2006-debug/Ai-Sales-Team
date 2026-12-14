"use client";

import React, { useState } from "react";
import Link from "next/link";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { apiFetch, formatApiError } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import type { CompanyItem, LeadItem } from "@/lib/types";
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
  Select,
  StatusBadge,
  Textarea,
} from "@/components/ui/primitives";

interface CallListItem {
  id: string;
  lead_id: string | null;
  direction: string;
  status: string;
  provider_call_sid: string | null;
  recording_consent_verified: boolean;
  transcript_status: string;
  language_detected: string | null;
  analysis: {
    is_mock?: boolean;
    summary?: string;
    dnc_requested?: boolean;
    human_handoff_requested?: boolean;
    sensitive_data_detected?: boolean;
  };
}

export default function CallsPage() {
  const { user } = useAuth();
  const qc = useQueryClient();
  const canMutate = user?.role !== "viewer";

  const [leadId, setLeadId] = useState("");
  const [selectedCallId, setSelectedCallId] = useState("");
  const [transcriptInput, setTranscriptInput] = useState(
    "AI: Hello, this is an AI-assisted call with recording consent. Prospect: Haan theek hai demo schedule kar dijiye."
  );
  const [feedback, setFeedback] = useState<string | null>(null);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  const callsQuery = useQuery({
    queryKey: ["workspace-calls"],
    queryFn: () => apiFetch<{ items: CallListItem[] }>("/api/v1/workspace/calls"),
  });
  const leadsQuery = useQuery({
    queryKey: ["workspace-leads"],
    queryFn: () => apiFetch<{ items: LeadItem[] }>("/api/v1/workspace/leads"),
  });
  const companiesQuery = useQuery({
    queryKey: ["workspace-companies"],
    queryFn: () => apiFetch<{ items: CompanyItem[] }>("/api/v1/workspace/companies"),
  });

  const outboundMutation = useMutation({
    mutationFn: () => {
      if (!leadId) {
        throw new Error("Select a lead before initiating an outbound call.");
      }
      return apiFetch<{ call_id: string; status: string; provider_call_sid: string; is_mock: boolean }>(
        "/api/v1/calls/outbound",
        {
          method: "POST",
          body: JSON.stringify({ lead_id: leadId, use_mock: true, recording_consent_verified: true }),
        }
      );
    },
    onSuccess: async (res) => {
      setErrorMsg(null);
      setSelectedCallId(res.call_id);
      setFeedback(`[MOCK] Call logged (${res.provider_call_sid}) after consent & calling window checks.`);
      await qc.invalidateQueries({ queryKey: ["workspace-calls"] });
    },
    onError: (err) => setErrorMsg(formatApiError(err, "Outbound call blocked.")),
  });

  const analyzeMutation = useMutation({
    mutationFn: () => {
      if (!selectedCallId) {
        throw new Error("Select a call record to analyze.");
      }
      return apiFetch<{ call_id: string; suppressed_added: boolean; analysis: { summary: string; language_detected: string; dnc_requested: boolean } }>(
        `/api/v1/calls/${selectedCallId}/analyze`,
        {
          method: "POST",
          body: JSON.stringify({ transcript_text: transcriptInput, recording_consent_verified: true }),
        }
      );
    },
    onSuccess: async (res) => {
      setErrorMsg(null);
      setFeedback(
        `Analyzed ${res.analysis.language_detected} call: ${res.analysis.summary}` +
          (res.suppressed_added ? " Number added to Suppression List immediately." : "")
      );
      await Promise.all([
        qc.invalidateQueries({ queryKey: ["workspace-calls"] }),
        qc.invalidateQueries({ queryKey: ["suppression-list"] }),
      ]);
    },
    onError: (err) => setErrorMsg(formatApiError(err, "Call analysis failed.")),
  });

  const companiesById = new Map((companiesQuery.data?.items || []).map((c) => [c.id, c]));
  const calls = callsQuery.data?.items || [];
  const leads = leadsQuery.data?.items || [];

  return (
    <AppShell
      title="Calls & Recordings (MOCK Voice SDR)"
      subtitle="Compliance-gated calling (opt-in, country hours, AI disclosure, trilingual DNC & PCI redaction)"
    >
      <MockModeBanner context="Voice calls use MockVoiceProvider unless live voice credentials are explicitly configured." />

      <div className="flex flex-wrap gap-2 text-xs">
        <Link href="/compliance">
          <Button size="sm" variant="outline">
            Calling Windows & Compliance Rules
          </Button>
        </Link>
        <Link href="/meetings">
          <Button size="sm" variant="outline">
            Book Meeting →
          </Button>
        </Link>
      </div>

      {!canMutate && <InlineAlert tone="info" message={`Your role (${user?.role}) is view-only for calling operations.`} />}
      {errorMsg && <InlineAlert tone="error" title="Call Blocked / Error" message={errorMsg} />}
      {feedback && <InlineAlert tone="success" message={feedback} />}

      <div className="grid gap-6 lg:grid-cols-2">
        <Card>
          <CardHeader>
            <CardTitle>Initiate Outbound Call (MOCK)</CardTitle>
            <CardDescription>
              Verifies listed phone number, explicit voice opt-in consent, DND status, local calling window (10:00–21:00 IST), and kill switch.
            </CardDescription>
          </CardHeader>
          <CardContent className="space-y-3">
            <div>
              <label className="mb-1 block text-xs font-medium text-slate-700">Target Lead</label>
              <Select value={leadId} onChange={(e) => setLeadId(e.target.value)} disabled={!canMutate}>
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
            {canMutate && (
              <Button disabled={!leadId || outboundMutation.isPending} onClick={() => outboundMutation.mutate()}>
                {outboundMutation.isPending ? "Checking & Calling..." : "Initiate MOCK Call"}
              </Button>
            )}
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <CardTitle>Analyze Call Transcript (English / Hindi / Hinglish)</CardTitle>
            <CardDescription>
              Detects DNC requests (&ldquo;do not call&rdquo; / &ldquo;dobara call mat karna&rdquo;), human handoff, and redacts payment cards.
            </CardDescription>
          </CardHeader>
          <CardContent className="space-y-3">
            <Select value={selectedCallId} onChange={(e) => setSelectedCallId(e.target.value)} disabled={!canMutate}>
              <option value="">Select a call record...</option>
              {calls.map((c) => (
                <option key={c.id} value={c.id}>
                  {c.direction} · {c.provider_call_sid || c.id} ({c.status})
                </option>
              ))}
            </Select>
            <Textarea
              value={transcriptInput}
              onChange={(e) => setTranscriptInput(e.target.value)}
              disabled={!canMutate}
            />
            {canMutate && (
              <Button
                variant="secondary"
                disabled={!selectedCallId || analyzeMutation.isPending}
                onClick={() => analyzeMutation.mutate()}
              >
                {analyzeMutation.isPending ? "Analyzing..." : "Analyze Transcript"}
              </Button>
            )}
          </CardContent>
        </Card>
      </div>

      <Card>
        <CardHeader>
          <CardTitle>Call Records ({calls.length})</CardTitle>
          <CardDescription>Audited call outcomes, consent verification, and language detection.</CardDescription>
        </CardHeader>
        <CardContent>
          {callsQuery.isLoading ? (
            <p className="text-sm text-slate-500">Loading calls...</p>
          ) : calls.length === 0 ? (
            <EmptyState
              title="No calls recorded yet"
              description="Ensure a contact has voice opt-in consent and initiate a MOCK call above."
            />
          ) : (
            <div className="space-y-2.5">
              {calls.map((c) => (
                <div key={c.id} className="flex flex-wrap items-center justify-between gap-2 rounded-md border border-slate-200 bg-slate-50 p-3 text-xs">
                  <div>
                    <div className="flex flex-wrap items-center gap-1.5">
                      {c.analysis?.is_mock && <Badge tone="amber">MOCK</Badge>}
                      <Badge tone="blue">{c.direction}</Badge>
                      <StatusBadge status={c.status} />
                      {c.language_detected && <Badge tone="slate">{c.language_detected}</Badge>}
                      {c.analysis?.dnc_requested && <Badge tone="rose">DNC Suppressed</Badge>}
                    </div>
                    <p className="mt-1 text-slate-700">
                      {c.analysis?.summary || `Call SID: ${c.provider_call_sid || c.id}`} · Transcript: {c.transcript_status}
                    </p>
                  </div>
                  <Button size="sm" variant="outline" onClick={() => setSelectedCallId(c.id)}>
                    Select
                  </Button>
                </div>
              ))}
            </div>
          )}
        </CardContent>
      </Card>
    </AppShell>
  );
}
