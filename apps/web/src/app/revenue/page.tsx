"use client";

import React, { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { apiFetch, formatApiError } from "@/lib/api";
import { useAuth } from "@/lib/auth";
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
  InlineAlert,
} from "@/components/ui/primitives";

interface RevenueIntelligenceResponse {
  actual_metrics: {
    actual_closed_revenue_usd: number;
    real_pipeline_value_usd: number;
    total_leads: number;
    total_meetings: number;
    real_deals_count: number;
  };
  mock_metrics: {
    mock_closed_revenue_usd: number;
    mock_weighted_forecast_usd: number;
    mock_deals_count: number;
  };
  labeled_forecast: {
    real_weighted_forecast_usd: number;
    assumptions: string;
  };
  stage_breakdown: Record<string, { count: number; real_count: number; mock_count: number; total_value_usd: number }>;
  unavailable_metrics: string[];
}

interface OperationalAlertItem {
  severity: string;
  category: string;
  message: string;
  count: number;
}

export default function RevenueIntelligencePage() {
  const { user } = useAuth();
  const qc = useQueryClient();
  const canMutate = user?.role !== "viewer";
  const isManagerOrOwner = user?.role === "owner" || user?.role === "manager";

  const [feedback, setFeedback] = useState<string | null>(null);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  const revenueQuery = useQuery({
    queryKey: ["revenue-intelligence"],
    queryFn: () => apiFetch<RevenueIntelligenceResponse>("/api/v1/revenue/intelligence"),
  });

  const alertsQuery = useQuery({
    queryKey: ["operational-alerts"],
    queryFn: () => apiFetch<{ alert_count: number; alerts: OperationalAlertItem[] }>("/api/v1/control/alerts"),
  });

  const qualityMutation = useMutation({
    mutationFn: () =>
      apiFetch<{ issue_count: number; total_companies: number; total_contacts: number; total_deals: number }>(
        "/api/v1/crm/data-quality",
        { method: "POST", body: JSON.stringify({ create_cleanup_tasks: false }) }
      ),
    onSuccess: (res) => {
      setErrorMsg(null);
      setFeedback(
        `CRM Quality Scan (Agent #47): ${res.issue_count} issue(s) detected across ${res.total_companies} companies, ${res.total_contacts} contacts, and ${res.total_deals} deals.`
      );
    },
    onError: (err) => setErrorMsg(formatApiError(err, "CRM quality audit failed.")),
  });

  const crmSyncMutation = useMutation({
    mutationFn: (useMock: boolean) =>
      apiFetch<{ provider: string; status: string; leads_synced: number; deals_synced: number; is_mock: boolean }>(
        "/api/v1/crm/sync",
        { method: "POST", body: JSON.stringify({ use_mock: useMock }) }
      ),
    onSuccess: (res) => {
      setErrorMsg(null);
      setFeedback(
        `${res.is_mock ? "[MOCK] " : ""}Synced ${res.leads_synced} lead(s) & ${res.deals_synced} deal(s) via ${res.provider} (${res.status}).`
      );
    },
    onError: (err) => setErrorMsg(formatApiError(err, "External CRM sync blocked.")),
  });

  const replayOutboxMutation = useMutation({
    mutationFn: () =>
      apiFetch<{ requeued: number; processed: number }>("/api/v1/control/outbox/replay", {
        method: "POST",
        body: JSON.stringify({ max_events: 20 }),
      }),
    onSuccess: async (res) => {
      setErrorMsg(null);
      setFeedback(`Outbox replay: requeued ${res.requeued}, processed ${res.processed} event(s).`);
      await qc.invalidateQueries({ queryKey: ["operational-alerts"] });
    },
    onError: (err) => setErrorMsg(formatApiError(err, "Outbox replay failed.")),
  });

  const rev = revenueQuery.data;
  const alerts = alertsQuery.data?.alerts || [];

  return (
    <AppShell
      title="Revenue Intelligence & Operations (Phase 7–8)"
      subtitle="Agent #49 Revenue Intelligence, Agent #47 CRM Data Quality, External CRM Sync & Phase 8 Operational Alerts"
    >
      <MockModeBanner context="Real closed revenue is strictly isolated from MOCK simulated deal metrics and weighted forecast estimates." />

      {feedback && <InlineAlert tone="success" message={feedback} />}
      {errorMsg && <InlineAlert tone="error" message={errorMsg} />}

      {rev && (
        <div className="grid gap-4 md:grid-cols-4">
          <Card>
            <CardHeader className="pb-2">
              <CardDescription>Actual Closed Revenue</CardDescription>
              <CardTitle className="text-2xl tabular-nums">${rev.actual_metrics.actual_closed_revenue_usd.toLocaleString()}</CardTitle>
            </CardHeader>
            <CardContent className="pt-1 text-xs text-slate-500">
              Non-mock deals: {rev.actual_metrics.real_deals_count}
            </CardContent>
          </Card>
          <Card>
            <CardHeader className="pb-2">
              <CardDescription>Labeled Weighted Forecast</CardDescription>
              <CardTitle className="text-2xl tabular-nums">${rev.labeled_forecast.real_weighted_forecast_usd.toLocaleString()}</CardTitle>
            </CardHeader>
            <CardContent className="pt-1 text-xs text-slate-500">Stage-weighted open non-mock deals</CardContent>
          </Card>
          <Card>
            <CardHeader className="pb-2">
              <CardDescription>MOCK Closed Revenue</CardDescription>
              <CardTitle className="text-2xl tabular-nums text-amber-800">${rev.mock_metrics.mock_closed_revenue_usd.toLocaleString()}</CardTitle>
            </CardHeader>
            <CardContent className="pt-1 text-xs text-amber-700">
              Simulated deals only ({rev.mock_metrics.mock_deals_count})
            </CardContent>
          </Card>
          <Card>
            <CardHeader className="pb-2">
              <CardDescription>Operational Alerts</CardDescription>
              <CardTitle className="text-2xl tabular-nums">{alerts.length}</CardTitle>
            </CardHeader>
            <CardContent className="pt-1 text-xs text-slate-500">Outbox, deliverability & budget checks</CardContent>
          </Card>
        </div>
      )}

      {rev && (
        <Card>
          <CardHeader>
            <CardTitle>Pipeline Stage Breakdown & CRM Actions</CardTitle>
            <CardDescription>{rev.labeled_forecast.assumptions}</CardDescription>
          </CardHeader>
          <CardContent className="space-y-4">
            {canMutate && (
              <div className="flex flex-wrap gap-2">
                <Button size="sm" variant="secondary" disabled={qualityMutation.isPending} onClick={() => qualityMutation.mutate()}>
                  {qualityMutation.isPending ? "Scanning..." : "Run CRM Data Quality Audit (#47)"}
                </Button>
                <Button size="sm" variant="outline" disabled={crmSyncMutation.isPending} onClick={() => crmSyncMutation.mutate(true)}>
                  Sync MOCK External CRM
                </Button>
                <Button size="sm" variant="outline" disabled={crmSyncMutation.isPending} onClick={() => crmSyncMutation.mutate(false)}>
                  Sync Live External CRM
                </Button>
              </div>
            )}

            <div className="grid gap-2 md:grid-cols-3 text-xs">
              {Object.entries(rev.stage_breakdown).map(([stage, stats]) => (
                <div key={stage} className="rounded border border-slate-200 bg-slate-50 p-3">
                  <div className="flex items-center justify-between font-semibold text-slate-900">
                    <span>{stage}</span>
                    <Badge tone="slate">{stats.count} deals</Badge>
                  </div>
                  <p className="mt-1 text-slate-600">
                    Real: {stats.real_count} · MOCK: {stats.mock_count} · Value: ${stats.total_value_usd.toLocaleString()}
                  </p>
                </div>
              ))}
            </div>
          </CardContent>
        </Card>
      )}

      <Card>
        <CardHeader>
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div>
              <CardTitle>Phase 8 Operational Alerts & Recovery</CardTitle>
              <CardDescription>Live inspection of dead-letter outbox events, failed tasks, budget caps, and deliverability auto-pauses.</CardDescription>
            </div>
            {isManagerOrOwner && (
              <Button size="sm" variant="outline" disabled={replayOutboxMutation.isPending} onClick={() => replayOutboxMutation.mutate()}>
                {replayOutboxMutation.isPending ? "Replaying..." : "Replay Failed Outbox Events"}
              </Button>
            )}
          </div>
        </CardHeader>
        <CardContent>
          {alerts.length === 0 ? (
            <InlineAlert tone="success" message="No active operational alerts detected across this tenant." />
          ) : (
            <div className="space-y-2 text-xs">
              {alerts.map((al, i) => (
                <div key={i} className="flex items-center justify-between rounded border border-amber-200 bg-amber-50 p-3">
                  <div>
                    <span className="font-semibold uppercase text-amber-900">[{al.severity}] {al.category}: </span>
                    <span className="text-slate-800">{al.message}</span>
                  </div>
                  <Badge tone="amber">{al.count}</Badge>
                </div>
              ))}
            </div>
          )}
        </CardContent>
      </Card>
    </AppShell>
  );
}
