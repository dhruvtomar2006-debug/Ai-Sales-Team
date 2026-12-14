"use client";

import React, { Suspense, useEffect, useState } from "react";
import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { apiFetch, formatApiError } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import type {
  CampaignItem,
  CompanyItem,
  ContactItem,
  CsvImportResult,
  DraftGenerateResult,
  LeadItem,
  LeadQualifyResult,
} from "@/lib/types";
import { AppShell } from "@/components/AppShell";
import { LeadTimelinePanel } from "@/components/LeadTimelinePanel";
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

function LeadsWorkflowContent() {
  const { user } = useAuth();
  const qc = useQueryClient();
  const searchParams = useSearchParams();
  const canMutate = user?.role !== "viewer";

  const [selectedFile, setSelectedFile] = useState<File | null>(null);
  const [campaignId, setCampaignId] = useState<string>("");
  const [minScore, setMinScore] = useState<string>("50");
  const [importSummary, setImportSummary] = useState<CsvImportResult | null>(null);
  const [lastQualify, setLastQualify] = useState<LeadQualifyResult | null>(null);
  const [lastDraft, setLastDraft] = useState<DraftGenerateResult | null>(null);
  const [selectedLeadId, setSelectedLeadId] = useState<string | null>(null);
  const [actionError, setActionError] = useState<string | null>(null);

  useEffect(() => {
    const paramLead = searchParams.get("leadId");
    if (paramLead) {
      setSelectedLeadId(paramLead);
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

  const contactsQuery = useQuery({
    queryKey: ["workspace-contacts"],
    queryFn: () => apiFetch<{ items: ContactItem[] }>("/api/v1/workspace/contacts"),
  });

  const campaignsQuery = useQuery({
    queryKey: ["workspace-campaigns"],
    queryFn: () => apiFetch<{ items: CampaignItem[] }>("/api/v1/workspace/campaigns"),
  });

  const refreshLeadViews = async () => {
    await Promise.all([
      qc.invalidateQueries({ queryKey: ["workspace-leads"] }),
      qc.invalidateQueries({ queryKey: ["workspace-companies"] }),
      qc.invalidateQueries({ queryKey: ["workspace-contacts"] }),
      qc.invalidateQueries({ queryKey: ["workspace-overview"] }),
      qc.invalidateQueries({ queryKey: ["lead-timeline"] }),
    ]);
  };

  const importMutation = useMutation({
    mutationFn: async () => {
      if (!selectedFile) {
        throw new Error("Please select a .csv file to upload.");
      }
      const fd = new FormData();
      fd.append("file", selectedFile);
      if (campaignId) {
        fd.append("campaign_id", campaignId);
      }
      return apiFetch<CsvImportResult>("/api/v1/leads/import-csv", {
        method: "POST",
        body: fd,
      });
    },
    onSuccess: async (res) => {
      setActionError(null);
      setImportSummary(res);
      setSelectedFile(null);
      await refreshLeadViews();
    },
    onError: (err) => {
      setActionError(formatApiError(err, "CSV import failed."));
    },
  });

  const qualifyLeadMutation = useMutation({
    mutationFn: (leadId: string) =>
      apiFetch<LeadQualifyResult>(`/api/v1/leads/${leadId}/qualify`, {
        method: "POST",
        body: JSON.stringify({ min_score: Number(minScore) || 50 }),
      }),
    onSuccess: async (res) => {
      setActionError(null);
      setLastQualify(res);
      setSelectedLeadId(res.lead_id);
      await refreshLeadViews();
    },
    onError: (err) => {
      setActionError(formatApiError(err, "Lead qualification failed."));
    },
  });

  const qualifyCampaignMutation = useMutation({
    mutationFn: (targetCampaignId: string) =>
      apiFetch<{ campaign_id: string; total_evaluated: number; qualified_count: number }>(
        `/api/v1/campaigns/${targetCampaignId}/qualify`,
        {
          method: "POST",
          body: JSON.stringify({ min_score: Number(minScore) || 50 }),
        }
      ),
    onSuccess: async () => {
      setActionError(null);
      await refreshLeadViews();
    },
    onError: (err) => {
      setActionError(formatApiError(err, "Campaign qualification failed."));
    },
  });

  const generateDraftMutation = useMutation({
    mutationFn: (lead: LeadItem) =>
      apiFetch<DraftGenerateResult>(`/api/v1/leads/${lead.id}/drafts`, {
        method: "POST",
        body: JSON.stringify({ campaign_id: lead.campaign_id || undefined }),
      }),
    onSuccess: async (res) => {
      setActionError(null);
      setLastDraft(res);
      await Promise.all([
        qc.invalidateQueries({ queryKey: ["workspace-emails"] }),
        qc.invalidateQueries({ queryKey: ["approvals"] }),
        qc.invalidateQueries({ queryKey: ["workspace-overview"] }),
        qc.invalidateQueries({ queryKey: ["lead-timeline"] }),
      ]);
    },
    onError: (err) => {
      setActionError(formatApiError(err, "Draft generation failed."));
    },
  });

  const companyById = new Map((companiesQuery.data?.items || []).map((c) => [c.id, c]));
  const leads = leadsQuery.data?.items || [];
  const contactsCount = contactsQuery.data?.items?.length || 0;
  const campaigns = campaignsQuery.data?.items || [];

  return (
    <AppShell
      title="Lead Database & CSV Import"
      subtitle="Import verified CSV business leads, run transparent ICP scoring (0 pts for unknown data), and inspect timelines"
    >
      <div className="flex flex-wrap items-center justify-between gap-3 rounded-lg border border-slate-200 bg-white px-4 py-3 text-xs">
        <div className="flex flex-wrap items-center gap-2 text-slate-600">
          <Badge tone="blue">Phase 2 Workflow</Badge>
          <span>1. Import CSV → 2. Qualify Leads → 3. Generate MOCK Draft →</span>
        </div>
        <div className="flex flex-wrap gap-2">
          <Link href="/emails">
            <Button size="sm" variant="outline">
              Go to Email Drafts →
            </Button>
          </Link>
          <Link href="/approvals">
            <Button size="sm" variant="outline">
              Approval Center
            </Button>
          </Link>
        </div>
      </div>

      {!canMutate && (
        <InlineAlert
          tone="info"
          message={`Your role (${user?.role}) is read-only. You can inspect leads, score breakdowns, and timelines, while Owners, Managers, and Human SDRs run imports and qualifications.`}
        />
      )}

      {actionError && <InlineAlert tone="error" title="Workflow Action Rejected" message={actionError} />}
      {leadsQuery.isError && <InlineAlert tone="error" message={formatApiError(leadsQuery.error)} />}

      {importSummary && (
        <InlineAlert
          tone="success"
          title={`CSV Imported: ${importSummary.file_name}`}
          message={`Processed ${importSummary.total_rows} rows — Created ${importSummary.created_leads} lead(s), Deduplicated ${importSummary.deduplicated_rows} duplicate row(s). Zero unverified fields fabricated.`}
        />
      )}

      {lastQualify && (
        <InlineAlert
          tone={lastQualify.qualified ? "success" : "warning"}
          title={`Qualification Complete: ${lastQualify.status} (${lastQualify.score} pts)`}
          message={
            (lastQualify.breakdown?.unknown_fields || []).length > 0
              ? `Unknown fields awarded 0 pts: ${(lastQualify.breakdown.unknown_fields || []).join(", ")}`
              : "All rubric dimensions evaluated from verified company and contact records."
          }
        />
      )}

      {lastDraft && (
        <div className="flex flex-wrap items-center justify-between gap-3 rounded-md border border-emerald-200 bg-emerald-50 px-4 py-3 text-sm text-emerald-900">
          <div>
            <p className="font-semibold">
              [MOCK] Draft v{lastDraft.draft_version} created and queued for human approval
            </p>
            <p className="text-xs text-emerald-800">
              Company Brain citations: {lastDraft.brain_citations.length > 0 ? lastDraft.brain_citations.join(", ") : "None"}
              {lastDraft.brain_gaps.length > 0 ? ` · Gaps flagged: ${lastDraft.brain_gaps.join("; ")}` : ""}
            </p>
          </div>
          <div className="flex gap-2">
            <Link href="/emails">
              <Button size="sm" variant="outline">
                Review / Edit Draft
              </Button>
            </Link>
            <Link href="/approvals">
              <Button size="sm">Approve in Approval Center</Button>
            </Link>
          </div>
        </div>
      )}

      {/* CSV Upload & Qualification Controls */}
      <div className="grid gap-6 lg:grid-cols-2">
        <Card>
          <CardHeader>
            <CardTitle>Upload Prospect CSV</CardTitle>
            <CardDescription>
              Strict UTF-8 validation rejects malformed files, invalid emails, oversized uploads, and spreadsheet formulas (=, +, -, @).
            </CardDescription>
          </CardHeader>
          <CardContent className="space-y-4">
            <div>
              <label className="mb-1 block text-xs font-medium text-slate-700" htmlFor="csv-upload-input">
                CSV File (.csv, max 2 MB / 500 rows)
              </label>
              <input
                id="csv-upload-input"
                type="file"
                accept=".csv,text/csv"
                disabled={!canMutate || importMutation.isPending}
                onChange={(e) => setSelectedFile(e.target.files?.[0] || null)}
                className="block w-full rounded-md border border-slate-300 bg-white px-3 py-2 text-xs text-slate-700 file:mr-3 file:rounded file:border-0 file:bg-slate-100 file:px-3 file:py-1 file:text-xs file:font-medium file:text-slate-700"
              />
            </div>

            <div>
              <label className="mb-1 block text-xs font-medium text-slate-700" htmlFor="csv-campaign-select">
                Link to Campaign (Optional)
              </label>
              <Select
                id="csv-campaign-select"
                value={campaignId}
                onChange={(e) => setCampaignId(e.target.value)}
                disabled={!canMutate}
              >
                <option value="">Workspace-wide (no campaign linked)</option>
                {campaigns.map((c) => (
                  <option key={c.id} value={c.id}>
                    {c.name} ({c.status})
                  </option>
                ))}
              </Select>
            </div>

            <div className="flex flex-wrap items-center gap-2">
              <Button
                disabled={!canMutate || !selectedFile || importMutation.isPending}
                onClick={() => importMutation.mutate()}
              >
                {importMutation.isPending ? "Importing CSV..." : "Import CSV Leads"}
              </Button>
              <span className="text-xs text-slate-500">
                Real DB records: {leads.length} leads · {contactsCount} contacts
              </span>
            </div>
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <CardTitle>Campaign & ICP Scoring Controls</CardTitle>
            <CardDescription>
              Evaluates ICP match, industry, Company Brain need evidence, decision-maker role, and email quality.
            </CardDescription>
          </CardHeader>
          <CardContent className="space-y-4">
            <div>
              <label className="mb-1 block text-xs font-medium text-slate-700" htmlFor="min-score-input">
                Minimum Qualification Threshold (0–100)
              </label>
              <Input
                id="min-score-input"
                type="number"
                min={0}
                max={100}
                value={minScore}
                onChange={(e) => setMinScore(e.target.value)}
                disabled={!canMutate}
              />
            </div>

            <div className="flex flex-wrap items-center gap-2">
              <Button
                variant="secondary"
                disabled={!canMutate || !campaignId || qualifyCampaignMutation.isPending}
                onClick={() => campaignId && qualifyCampaignMutation.mutate(campaignId)}
              >
                {qualifyCampaignMutation.isPending ? "Qualifying..." : "Qualify Selected Campaign Leads"}
              </Button>
              {!campaignId && (
                <span className="text-xs text-slate-500">
                  Select a campaign on the left or qualify individual rows below.
                </span>
              )}
            </div>
          </CardContent>
        </Card>
      </div>

      {/* Selected Lead Timeline */}
      {selectedLeadId && <LeadTimelinePanel leadId={selectedLeadId} onClose={() => setSelectedLeadId(null)} />}

      {/* Lead Table */}
      <Card>
        <CardHeader>
          <CardTitle>Imported Leads ({leads.length})</CardTitle>
          <CardDescription>
            Every record preserves provenance (`source_url`) and marks missing attributes honestly as partial/unknown.
          </CardDescription>
        </CardHeader>
        <CardContent>
          {leadsQuery.isLoading ? (
            <p className="text-sm text-slate-500">Loading tenant leads...</p>
          ) : leads.length === 0 ? (
            <EmptyState
              title="No leads imported yet"
              description="Upload a CSV file above to populate candidate companies, contacts, and leads."
            />
          ) : (
            <div className="space-y-3">
              {leads.map((lead) => {
                const comp = lead.company_id ? companyById.get(lead.company_id) : undefined;
                const unknownFields = lead.score_breakdown?.unknown_fields || [];
                return (
                  <div
                    key={lead.id}
                    className="flex flex-col justify-between gap-3 rounded-lg border border-slate-200 bg-slate-50/60 p-4 lg:flex-row lg:items-center"
                  >
                    <div className="min-w-0 space-y-1">
                      <div className="flex flex-wrap items-center gap-2">
                        <span className="text-sm font-semibold text-slate-900">
                          {comp?.name || "Unknown Company"}
                        </span>
                        <StatusBadge status={lead.status} />
                        <Badge tone="slate">
                          Score: {lead.qualification_score !== null ? `${lead.qualification_score} pts` : "Unscored"}
                        </Badge>
                        <Badge tone={lead.data_quality_status === "complete" ? "emerald" : "amber"}>
                          {lead.data_quality_status}
                        </Badge>
                      </div>
                      <p className="text-xs text-slate-600">
                        Domain: {comp?.domain || "Missing"} · Industry: {comp?.industry || "Missing"} · Country:{" "}
                        {comp?.country || "Missing"} · Source: {lead.source_url || lead.source_provider}
                      </p>
                      {unknownFields.length > 0 && (
                        <p className="text-[11px] text-amber-800">
                          Missing / Unknown fields (0 pts): {unknownFields.join(", ")}
                        </p>
                      )}
                    </div>

                    <div className="flex flex-wrap gap-2">
                      <Button
                        size="sm"
                        variant="outline"
                        onClick={() => setSelectedLeadId(lead.id)}
                      >
                        Timeline
                      </Button>
                      {canMutate && (
                        <>
                          <Button
                            size="sm"
                            variant="secondary"
                            disabled={qualifyLeadMutation.isPending}
                            onClick={() => qualifyLeadMutation.mutate(lead.id)}
                          >
                            Qualify
                          </Button>
                          <Button
                            size="sm"
                            disabled={generateDraftMutation.isPending}
                            onClick={() => generateDraftMutation.mutate(lead)}
                          >
                            Generate MOCK Draft
                          </Button>
                        </>
                      )}
                    </div>
                  </div>
                );
              })}
            </div>
          )}
        </CardContent>
      </Card>
    </AppShell>
  );
}

export default function LeadsPage() {
  return (
    <Suspense
      fallback={
        <AppShell title="Lead Database & CSV Import">
          <p className="text-sm text-slate-500">Loading Lead Database...</p>
        </AppShell>
      }
    >
      <LeadsWorkflowContent />
    </Suspense>
  );
}
