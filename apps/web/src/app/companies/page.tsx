"use client";

import React, { useState } from "react";
import Link from "next/link";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { apiFetch, formatApiError } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import type { CompanyItem } from "@/lib/types";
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
  Select,
  StatusBadge,
} from "@/components/ui/primitives";

export default function CompaniesPage() {
  const { user } = useAuth();
  const qc = useQueryClient();
  const canMutate = user?.role !== "viewer";
  const canMerge = user?.role === "owner" || user?.role === "manager";

  const [provider, setProvider] = useState<"apollo" | "google_places">("apollo");
  const [queryText, setQueryText] = useState("SaaS");
  const [locationText, setLocationText] = useState("IN");
  const [limitCount, setLimitCount] = useState("3");
  const [useMock, setUseMock] = useState(true);
  const [feedback, setFeedback] = useState<string | null>(null);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);
  const [dupScan, setDupScan] = useState<{
    duplicate_company_clusters: Array<{ key: string }>;
    duplicate_contact_clusters: Array<{ email: string }>;
  } | null>(null);

  const companiesQuery = useQuery({
    queryKey: ["workspace-companies"],
    queryFn: () => apiFetch<{ items: CompanyItem[] }>("/api/v1/workspace/companies"),
  });

  const discoverMutation = useMutation({
    mutationFn: () =>
      apiFetch<{ provider: string; status: string; is_mock: boolean; created_leads: number; credits_used: number }>(
        "/api/v1/leads/discover",
        {
          method: "POST",
          body: JSON.stringify({
            provider,
            query: queryText,
            location: locationText || undefined,
            limit: Number(limitCount) || 3,
            use_mock: useMock,
          }),
        }
      ),
    onSuccess: async (res) => {
      setErrorMsg(null);
      setFeedback(
        `${res.is_mock ? "[MOCK] " : ""}Discovery (${res.provider}) created ${res.created_leads} lead(s) using ${res.credits_used} credit(s).`
      );
      await Promise.all([
        qc.invalidateQueries({ queryKey: ["workspace-companies"] }),
        qc.invalidateQueries({ queryKey: ["workspace-leads"] }),
        qc.invalidateQueries({ queryKey: ["workspace-contacts"] }),
      ]);
    },
    onError: (err) => setErrorMsg(formatApiError(err, "Lead discovery failed.")),
  });

  const enrichMutation = useMutation({
    mutationFn: (companyId: string) =>
      apiFetch<{ company_id: string; url: string; new_contacts_found: number; is_mock: boolean }>(
        `/api/v1/companies/${companyId}/enrich`,
        { method: "POST", body: JSON.stringify({ use_mock: true }) }
      ),
    onSuccess: async (res) => {
      setErrorMsg(null);
      setFeedback(
        `${res.is_mock ? "[MOCK] " : ""}Enriched company from ${res.url} (robots.txt respected, ${res.new_contacts_found} new contact(s)).`
      );
      await Promise.all([
        qc.invalidateQueries({ queryKey: ["workspace-companies"] }),
        qc.invalidateQueries({ queryKey: ["workspace-contacts"] }),
      ]);
    },
    onError: (err) => setErrorMsg(formatApiError(err, "Company enrichment failed.")),
  });

  const scanDupMutation = useMutation({
    mutationFn: () =>
      apiFetch<{
        duplicate_company_clusters: Array<{ key: string }>;
        duplicate_contact_clusters: Array<{ email: string }>;
      }>("/api/v1/crm/duplicates/scan", { method: "POST" }),
    onSuccess: (res) => {
      setErrorMsg(null);
      setDupScan(res);
    },
    onError: (err) => setErrorMsg(formatApiError(err, "Duplicate scan failed.")),
  });

  const mergeDupMutation = useMutation({
    mutationFn: () =>
      apiFetch<{ merged_companies: number; merged_contacts: number }>("/api/v1/crm/duplicates/merge", {
        method: "POST",
      }),
    onSuccess: async (res) => {
      setErrorMsg(null);
      setDupScan(null);
      setFeedback(`Merged ${res.merged_companies} duplicate company record(s) and ${res.merged_contacts} duplicate contact(s).`);
      await Promise.all([
        qc.invalidateQueries({ queryKey: ["workspace-companies"] }),
        qc.invalidateQueries({ queryKey: ["workspace-contacts"] }),
        qc.invalidateQueries({ queryKey: ["workspace-leads"] }),
      ]);
    },
    onError: (err) => setErrorMsg(formatApiError(err, "Duplicate merge failed.")),
  });

  const companies = companiesQuery.data?.items || [];

  return (
    <AppShell
      title="Company Database & Lead Discovery"
      subtitle="Apollo / Google Places adapters (quota-capped), robots.txt website enrichment, and duplicate detection"
    >
      <div className="flex flex-wrap gap-2 text-xs">
        <Link href="/leads">
          <Button size="sm" variant="outline">
            Lead Database
          </Button>
        </Link>
        <Link href="/contacts">
          <Button size="sm" variant="outline">
            Contact Database & Verification →
          </Button>
        </Link>
        <Link href="/integrations">
          <Button size="sm" variant="outline">
            Configure Provider Keys
          </Button>
        </Link>
      </div>

      {!canMutate && (
        <InlineAlert tone="info" message={`Your role (${user?.role}) is read-only for discovery and enrichment.`} />
      )}
      {errorMsg && <InlineAlert tone="error" message={errorMsg} />}
      {feedback && <InlineAlert tone="success" message={feedback} />}

      <div className="grid gap-6 lg:grid-cols-2">
        <Card>
          <CardHeader>
            <CardTitle>Discover Companies (Apollo & Google Places)</CardTitle>
            <CardDescription>
              Live calls require encrypted credentials configured in Integrations; mock mode runs deterministically without external calls.
            </CardDescription>
          </CardHeader>
          <CardContent className="space-y-3">
            <div className="grid gap-3 sm:grid-cols-2">
              <div>
                <label className="mb-1 block text-xs font-medium text-slate-700">Provider</label>
                <Select value={provider} onChange={(e) => setProvider(e.target.value as "apollo" | "google_places")} disabled={!canMutate}>
                  <option value="apollo">Apollo Research (Agent #8)</option>
                  <option value="google_places">Google Places Research (Agent #7)</option>
                </Select>
              </div>
              <div>
                <label className="mb-1 block text-xs font-medium text-slate-700">Mode</label>
                <Select value={useMock ? "mock" : "live"} onChange={(e) => setUseMock(e.target.value === "mock")} disabled={!canMutate}>
                  <option value="mock">Mock Provider Adapter (Safe Offline)</option>
                  <option value="live">Live Provider API (Requires Key)</option>
                </Select>
              </div>
              <div>
                <label className="mb-1 block text-xs font-medium text-slate-700">Industry / Query</label>
                <Input value={queryText} onChange={(e) => setQueryText(e.target.value)} disabled={!canMutate} />
              </div>
              <div>
                <label className="mb-1 block text-xs font-medium text-slate-700">Country / City & Max Credits</label>
                <div className="grid grid-cols-2 gap-2">
                  <Input value={locationText} onChange={(e) => setLocationText(e.target.value)} disabled={!canMutate} />
                  <Input type="number" min={1} max={25} value={limitCount} onChange={(e) => setLimitCount(e.target.value)} disabled={!canMutate} />
                </div>
              </div>
            </div>
            {canMutate && (
              <Button disabled={discoverMutation.isPending} onClick={() => discoverMutation.mutate()}>
                {discoverMutation.isPending ? "Discovering..." : useMock ? "Run MOCK Discovery" : "Run Live Discovery"}
              </Button>
            )}
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <CardTitle>Duplicate Detection & Merge (Agent #12)</CardTitle>
            <CardDescription>
              Detects duplicate domains and normalized email addresses while preserving original provenance URLs.
            </CardDescription>
          </CardHeader>
          <CardContent className="space-y-3">
            <div className="flex flex-wrap gap-2">
              {canMutate && (
                <Button variant="secondary" disabled={scanDupMutation.isPending} onClick={() => scanDupMutation.mutate()}>
                  {scanDupMutation.isPending ? "Scanning..." : "Scan Duplicates"}
                </Button>
              )}
              {canMerge && (
                <Button variant="outline" disabled={mergeDupMutation.isPending} onClick={() => mergeDupMutation.mutate()}>
                  {mergeDupMutation.isPending ? "Merging..." : "Merge Duplicates"}
                </Button>
              )}
            </div>
            {dupScan && (
              <p className="text-xs text-slate-700">
                Scan found {dupScan.duplicate_company_clusters.length} duplicate company cluster(s) and{" "}
                {dupScan.duplicate_contact_clusters.length} duplicate contact cluster(s).
              </p>
            )}
          </CardContent>
        </Card>
      </div>

      <Card>
        <CardHeader>
          <CardTitle>Tenant Companies ({companies.length})</CardTitle>
          <CardDescription>Trigger robots.txt-respecting website enrichment for discovered companies.</CardDescription>
        </CardHeader>
        <CardContent>
          {companiesQuery.isLoading ? (
            <p className="text-sm text-slate-500">Loading companies...</p>
          ) : companies.length === 0 ? (
            <EmptyState
              title="No companies discovered yet"
              description="Import CSV leads or run Apollo / Google Places discovery above."
            />
          ) : (
            <div className="space-y-2.5">
              {companies.map((c) => (
                <div key={c.id} className="flex flex-wrap items-center justify-between gap-3 rounded-md border border-slate-200 bg-slate-50 p-3 text-xs">
                  <div>
                    <div className="flex flex-wrap items-center gap-2">
                      <span className="text-sm font-semibold text-slate-900">{c.name}</span>
                      <StatusBadge status={c.data_quality_status} />
                      <Badge tone="slate">{c.source_provider}</Badge>
                    </div>
                    <p className="mt-0.5 text-slate-600">
                      Domain: {c.domain || "Unknown"} · Industry: {c.industry || "Unknown"} · Country: {c.country || "Unknown"}
                    </p>
                  </div>
                  {canMutate && c.domain && (
                    <Button size="sm" variant="outline" disabled={enrichMutation.isPending} onClick={() => enrichMutation.mutate(c.id)}>
                      Enrich Website (MOCK)
                    </Button>
                  )}
                </div>
              ))}
            </div>
          )}
        </CardContent>
      </Card>
    </AppShell>
  );
}
