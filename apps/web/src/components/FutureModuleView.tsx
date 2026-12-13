"use client";

import React from "react";
import { useQuery } from "@tanstack/react-query";
import { apiFetch } from "@/lib/api";
import { AppShell } from "./AppShell";
import { Card, CardContent, CardDescription, CardHeader, CardTitle, EmptyState, InlineAlert, Badge } from "./ui/primitives";

export function FutureModuleView({
  title,
  subtitle,
  phaseLabel,
  endpoint,
  description,
  plannedCapabilities,
}: {
  title: string;
  subtitle: string;
  phaseLabel: string;
  endpoint?: string;
  description: string;
  plannedCapabilities: string[];
}) {
  const query = useQuery({
    queryKey: ["future-module", endpoint],
    queryFn: () => apiFetch<{ items: Array<Record<string, unknown>> }>(endpoint!),
    enabled: Boolean(endpoint),
  });

  const items = query.data?.items ?? [];

  return (
    <AppShell title={title} subtitle={subtitle}>
      <div className="flex items-center justify-between rounded-lg border border-blue-200 bg-blue-50/70 px-4 py-3">
        <div>
          <p className="text-sm font-semibold text-blue-950">Scheduled for {phaseLabel}</p>
          <p className="text-xs text-blue-800">
            Phase 1 renders only genuine database records and never fabricates sample metrics, leads, or activity.
          </p>
        </div>
        <Badge tone="blue">{phaseLabel}</Badge>
      </div>

      {query.isError && (
        <InlineAlert tone="error" title="Unable to fetch backend state" message={(query.error as Error).message} />
      )}

      {query.isLoading ? (
        <Card>
          <CardContent className="py-10 text-center text-sm text-slate-500">
            Checking backend database records...
          </CardContent>
        </Card>
      ) : items.length === 0 ? (
        <EmptyState
          phaseBadge={`${phaseLabel} — 0 Records`}
          title={`No ${title.toLowerCase()} records yet`}
          description={description}
        />
      ) : (
        <Card>
          <CardHeader>
            <CardTitle>Recorded Database Entries ({items.length})</CardTitle>
            <CardDescription>Live tenant records returned by {endpoint}</CardDescription>
          </CardHeader>
          <CardContent>
            <pre className="overflow-x-auto rounded bg-slate-50 p-3 text-xs text-slate-700">
              {JSON.stringify(items, null, 2)}
            </pre>
          </CardContent>
        </Card>
      )}

      <Card>
        <CardHeader>
          <CardTitle>Planned Scope ({phaseLabel})</CardTitle>
          <CardDescription>Capabilities intentionally deferred until their approved phase</CardDescription>
        </CardHeader>
        <CardContent>
          <ul className="list-disc space-y-1.5 pl-5 text-sm text-slate-600">
            {plannedCapabilities.map((cap) => (
              <li key={cap}>{cap}</li>
            ))}
          </ul>
        </CardContent>
      </Card>
    </AppShell>
  );
}
