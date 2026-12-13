"use client";

import React from "react";
import Link from "next/link";
import { useQuery } from "@tanstack/react-query";
import { Bar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { apiFetch } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import type { DepartmentSummary, OverviewResponse, ProviderItem } from "@/lib/types";
import { AppShell } from "@/components/AppShell";
import { Button, Card, CardContent, CardDescription, CardHeader, CardTitle, InlineAlert, StatusBadge } from "@/components/ui/primitives";

export default function OverviewDashboardPage() {
  const { user } = useAuth();

  const overviewQuery = useQuery({
    queryKey: ["workspace-overview"],
    queryFn: () => apiFetch<OverviewResponse>("/api/v1/workspace/overview"),
    enabled: Boolean(user),
  });

  const departmentsQuery = useQuery({
    queryKey: ["departments"],
    queryFn: () => apiFetch<{ departments: DepartmentSummary[]; total_agents: number }>("/api/v1/departments"),
    enabled: Boolean(user),
  });

  const providersQuery = useQuery({
    queryKey: ["providers"],
    queryFn: () => apiFetch<{ items: ProviderItem[] }>("/api/v1/providers"),
    enabled: Boolean(user),
  });

  const counts = overviewQuery.data?.counts;
  const chartData = (departmentsQuery.data?.departments || []).map((d) => ({
    name: d.name,
    ACTIVE: d.status_breakdown.ACTIVE,
    "MOCK-ONLY": d.status_breakdown["MOCK-ONLY"],
    "NEEDS-PROVIDER": d.status_breakdown["NEEDS-PROVIDER"],
    "DISABLED-BY-POLICY": d.status_breakdown["DISABLED-BY-POLICY"],
  }));

  return (
    <AppShell
      title="Overview Dashboard"
      subtitle="Live PostgreSQL state — strictly real database counts and honest capability readiness"
    >
      {overviewQuery.isError && (
        <InlineAlert tone="error" title="Failed to load dashboard overview" message={(overviewQuery.error as Error).message} />
      )}

      {/* Real Database Counts */}
      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <Card>
          <CardHeader className="pb-2">
            <CardDescription>Specialist Agents Registered</CardDescription>
            <CardTitle className="text-2xl tabular-nums">{overviewQuery.data?.agents_registered ?? "—"}</CardTitle>
          </CardHeader>
          <CardContent className="pt-2 text-xs text-slate-500">
            Across {overviewQuery.data?.departments_count ?? 4} departments + 4 managers
          </CardContent>
        </Card>

        <Card>
          <CardHeader className="pb-2">
            <CardDescription>Pending Human Approvals</CardDescription>
            <CardTitle className="text-2xl tabular-nums">{counts?.pending_approvals ?? "—"}</CardTitle>
          </CardHeader>
          <CardContent className="pt-2 text-xs text-slate-500">
            Mode: {overviewQuery.data?.operating_mode ?? "draft_and_approve"}
          </CardContent>
        </Card>

        <Card>
          <CardHeader className="pb-2">
            <CardDescription>Campaigns / Leads (Real DB)</CardDescription>
            <CardTitle className="text-2xl tabular-nums">
              {counts ? `${counts.campaigns} / ${counts.leads}` : "—"}
            </CardTitle>
          </CardHeader>
          <CardContent className="pt-2 text-xs text-slate-500">
            0 leads until Phase 2/3 discovery runs
          </CardContent>
        </Card>

        <Card>
          <CardHeader className="pb-2">
            <CardDescription>Meetings / Open Deals (Real DB)</CardDescription>
            <CardTitle className="text-2xl tabular-nums">
              {counts ? `${counts.meetings} / ${counts.deals}` : "—"}
            </CardTitle>
          </CardHeader>
          <CardContent className="pt-2 text-xs text-slate-500">
            No fabricated pipeline or meeting metrics
          </CardContent>
        </Card>
      </div>

      {/* Real Registry Chart + Quick Actions */}
      <div className="grid gap-6 lg:grid-cols-3">
        <Card className="lg:col-span-2">
          <CardHeader>
            <CardTitle>50-Agent Registry Readiness by Department</CardTitle>
            <CardDescription>
              Actual launch status classification from `docs/SPEC.md` Section 3 (registry verified)
            </CardDescription>
          </CardHeader>
          <CardContent>
            {departmentsQuery.isLoading ? (
              <p className="py-16 text-center text-sm text-slate-500">Loading department breakdown...</p>
            ) : (
              <div className="h-64 w-full">
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart data={chartData} margin={{ top: 10, right: 16, left: -12, bottom: 0 }}>
                    <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                    <XAxis dataKey="name" tick={{ fontSize: 12, fill: "#475569" }} />
                    <YAxis allowDecimals={false} tick={{ fontSize: 12, fill: "#475569" }} />
                    <Tooltip />
                    <Bar dataKey="ACTIVE" stackId="a" fill="#059669" />
                    <Bar dataKey="MOCK-ONLY" stackId="a" fill="#d97706" />
                    <Bar dataKey="NEEDS-PROVIDER" stackId="a" fill="#1d4ed8" />
                    <Bar dataKey="DISABLED-BY-POLICY" stackId="a" fill="#e11d48" />
                  </BarChart>
                </ResponsiveContainer>
              </div>
            )}
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <CardTitle>Phase 1 Control Shortcuts</CardTitle>
            <CardDescription>Operational controls active in Phase 1</CardDescription>
          </CardHeader>
          <CardContent className="space-y-2.5">
            <Link href="/command-center" className="block">
              <Button variant="outline" className="w-full justify-start">
                Open AI Director Command Center
              </Button>
            </Link>
            <Link href="/company-brain" className="block">
              <Button variant="outline" className="w-full justify-start">
                Upload & Search Company Brain
              </Button>
            </Link>
            <Link href="/agents" className="block">
              <Button variant="outline" className="w-full justify-start">
                Inspect All 50 Specialist Agents
              </Button>
            </Link>
            <Link href="/compliance" className="block">
              <Button variant="outline" className="w-full justify-start">
                Compliance Gate & Kill Switches
              </Button>
            </Link>
            <Link href="/audit-logs" className="block">
              <Button variant="outline" className="w-full justify-start">
                View Immutable Audit Logs
              </Button>
            </Link>
          </CardContent>
        </Card>
      </div>

      {/* Honest Provider Status Matrix */}
      <Card>
        <CardHeader>
          <CardTitle>Provider Integration Health</CardTitle>
          <CardDescription>Live health reporting from `/api/v1/providers` — all external sending remains off in Phase 1</CardDescription>
        </CardHeader>
        <CardContent>
          <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
            {(providersQuery.data?.items || []).map((p) => (
              <div key={p.provider_key} className="flex items-center justify-between rounded-md border border-slate-200 px-3 py-2.5">
                <div className="min-w-0 pr-2">
                  <p className="truncate text-sm font-medium text-slate-900">{p.display_name}</p>
                  <p className="text-xs text-slate-500">
                    {p.category} · {p.is_paid_tier ? "Paid tier" : "Free-tier compatible"}
                  </p>
                </div>
                <StatusBadge status={p.status} />
              </div>
            ))}
          </div>
        </CardContent>
      </Card>
    </AppShell>
  );
}
