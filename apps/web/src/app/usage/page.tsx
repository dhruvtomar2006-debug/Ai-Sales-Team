"use client";

import React from "react";
import { useQuery } from "@tanstack/react-query";
import { apiFetch } from "@/lib/api";
import { AppShell } from "@/components/AppShell";
import { Badge, Card, CardContent, CardDescription, CardHeader, CardTitle, EmptyState, InlineAlert } from "@/components/ui/primitives";

interface UsageResponse {
  budget: {
    allowed: boolean;
    reason: string;
    daily_spent_usd: number;
    daily_limit_usd: number;
    monthly_spent_usd: number;
    monthly_limit_usd: number;
  };
  recent_metering: Array<{
    id: string;
    provider_key: string;
    operation: string;
    units: number;
    cost_usd: number;
    is_measured: boolean;
    created_at: string;
  }>;
}

export default function UsageAndCostsPage() {
  const query = useQuery({
    queryKey: ["usage-budget"],
    queryFn: () => apiFetch<UsageResponse>("/api/v1/control/usage"),
  });

  const budget = query.data?.budget;
  const events = query.data?.recent_metering || [];

  return (
    <AppShell
      title="Usage & Costs"
      subtitle="Budget & Rate Governor — hard daily/monthly USD caps and metered cost ledger"
    >
      {query.isError && <InlineAlert tone="error" message={(query.error as Error).message} />}

      <div className="grid gap-4 sm:grid-cols-3">
        <Card>
          <CardHeader className="pb-2">
            <CardDescription>Daily Spend / Cap</CardDescription>
            <CardTitle className="text-2xl tabular-nums">
              {budget ? `$${budget.daily_spent_usd.toFixed(2)} / $${budget.daily_limit_usd.toFixed(2)}` : "—"}
            </CardTitle>
          </CardHeader>
          <CardContent className="pt-2 text-xs text-slate-500">Hard daily budget limit</CardContent>
        </Card>

        <Card>
          <CardHeader className="pb-2">
            <CardDescription>Monthly Spend / Cap</CardDescription>
            <CardTitle className="text-2xl tabular-nums">
              {budget ? `$${budget.monthly_spent_usd.toFixed(2)} / $${budget.monthly_limit_usd.toFixed(2)}` : "—"}
            </CardTitle>
          </CardHeader>
          <CardContent className="pt-2 text-xs text-slate-500">Hard monthly budget limit</CardContent>
        </Card>

        <Card>
          <CardHeader className="pb-2">
            <CardDescription>Budget Governor Status</CardDescription>
            <CardTitle className="pt-1">
              {budget ? (
                <Badge tone={budget.allowed ? "emerald" : "rose"}>
                  {budget.allowed ? "WITHIN LIMITS" : "CAP REACHED"}
                </Badge>
              ) : (
                "—"
              )}
            </CardTitle>
          </CardHeader>
          <CardContent className="pt-2 text-xs text-slate-500">{budget?.reason || "Checking..."}</CardContent>
        </Card>
      </div>

      <Card>
        <CardHeader>
          <CardTitle>Metered Usage Events ({events.length})</CardTitle>
          <CardDescription>Actual recorded LLM and provider metering records (never estimated)</CardDescription>
        </CardHeader>
        <CardContent>
          {query.isLoading ? (
            <p className="text-sm text-slate-500">Loading usage ledger...</p>
          ) : events.length === 0 ? (
            <EmptyState
              title="No metered provider spend recorded yet"
              description="Phase 1 free-tier and mock operations record $0.00 until live metered calls occur."
            />
          ) : (
            <div className="divide-y divide-slate-100">
              {events.map((ev) => (
                <div key={ev.id} className="flex flex-wrap items-center justify-between gap-2 py-2.5 text-xs">
                  <div>
                    <span className="font-medium text-slate-900">{ev.provider_key}</span> · {ev.operation}
                  </div>
                  <div className="flex items-center gap-3 tabular-nums">
                    <span>{ev.units} units</span>
                    <span className="font-semibold">${ev.cost_usd.toFixed(4)}</span>
                    <Badge tone={ev.is_measured ? "emerald" : "amber"}>
                      {ev.is_measured ? "Measured" : "Estimated"}
                    </Badge>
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
