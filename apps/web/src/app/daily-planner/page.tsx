"use client";

import React, { useState } from "react";
import Link from "next/link";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { apiFetch, formatApiError } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import type { PlannerQueueResponse } from "@/lib/types";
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
  StatusBadge,
} from "@/components/ui/primitives";

interface DailyBriefing {
  operating_mode: string;
  global_kill_switch: boolean;
  snapshot: {
    active_campaigns: number;
    pending_approvals: number;
    total_leads: number;
    open_deals: number;
  };
  schedule_blocks: Array<{ window: string; focus: string; department: string }>;
}

export default function DailyPlannerPage() {
  const { user } = useAuth();
  const qc = useQueryClient();
  const canManage = user?.role === "owner" || user?.role === "manager";

  const [feedback, setFeedback] = useState<string | null>(null);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  const briefingQuery = useQuery({
    queryKey: ["daily-plan-briefing"],
    queryFn: () => apiFetch<DailyBriefing>("/api/v1/director/daily-plan"),
  });

  const queueQuery = useQuery({
    queryKey: ["planner-queue"],
    queryFn: () => apiFetch<PlannerQueueResponse>("/api/v1/planner/queue"),
  });

  const generateQueueMutation = useMutation({
    mutationFn: () =>
      apiFetch<{
        blocked_by_safety: boolean;
        safe_outreach_window_utc: string;
        created_task_ids: string[];
      }>("/api/v1/planner/daily/generate", {
        method: "POST",
        body: JSON.stringify({ enqueue_tasks: true }),
      }),
    onSuccess: async (res) => {
      setErrorMsg(null);
      setFeedback(
        res.blocked_by_safety
          ? "Daily plan evaluated, but task queuing is blocked by active kill switch or budget cap."
          : `Queued ${res.created_task_ids.length} department tasks; outreach window validated for ${new Date(res.safe_outreach_window_utc).toLocaleString()}.`
      );
      await qc.invalidateQueries({ queryKey: ["planner-queue"] });
    },
    onError: (err) => setErrorMsg(formatApiError(err, "Failed to generate daily plan.")),
  });

  const schedulerTickMutation = useMutation({
    mutationFn: () =>
      apiFetch<{ scanned: number; executed: number; cancelled_by_kill_switch: number }>(
        "/api/v1/planner/scheduler/tick",
        { method: "POST" }
      ),
    onSuccess: async (res) => {
      setErrorMsg(null);
      setFeedback(
        `Scheduler tick scanned ${res.scanned} due job(s): executed ${res.executed}, cancelled by kill switch ${res.cancelled_by_kill_switch}.`
      );
      await qc.invalidateQueries({ queryKey: ["planner-queue"] });
    },
    onError: (err) => setErrorMsg(formatApiError(err, "Scheduler tick failed.")),
  });

  const briefing = briefingQuery.data;
  const queue = queueQuery.data;

  return (
    <AppShell
      title="Daily Sales Planner & Queues"
      subtitle="Timezone-safe daily work allocation across all 4 departments, scheduled actions, and execution history"
    >
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex gap-2">
          <Link href="/campaigns">
            <Button size="sm" variant="outline">
              Campaign Management
            </Button>
          </Link>
          <Link href="/command-center">
            <Button size="sm" variant="outline">
              AI Command Center
            </Button>
          </Link>
        </div>
        {canManage && (
          <div className="flex flex-wrap gap-2">
            <Button
              disabled={generateQueueMutation.isPending}
              onClick={() => generateQueueMutation.mutate()}
            >
              {generateQueueMutation.isPending ? "Planning..." : "Generate & Queue Daily Plan"}
            </Button>
            <Button
              variant="secondary"
              disabled={schedulerTickMutation.isPending}
              onClick={() => schedulerTickMutation.mutate()}
            >
              {schedulerTickMutation.isPending ? "Running..." : "Run Due Scheduler Tick"}
            </Button>
          </div>
        )}
      </div>

      {!canManage && (
        <InlineAlert
          tone="info"
          message={`Your role (${user?.role}) can inspect planner queues only. Owners and Managers generate/dispatch queues.`}
        />
      )}
      {errorMsg && <InlineAlert tone="error" message={errorMsg} />}
      {feedback && <InlineAlert tone="success" message={feedback} />}

      {briefing && (
        <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
          <Card>
            <CardHeader className="pb-2">
              <CardDescription>Active Campaigns</CardDescription>
              <CardTitle className="text-2xl tabular-nums">{briefing.snapshot.active_campaigns}</CardTitle>
            </CardHeader>
            <CardContent className="pt-2 text-xs text-slate-500">Mode: {briefing.operating_mode}</CardContent>
          </Card>
          <Card>
            <CardHeader className="pb-2">
              <CardDescription>Total Tenant Leads</CardDescription>
              <CardTitle className="text-2xl tabular-nums">{briefing.snapshot.total_leads}</CardTitle>
            </CardHeader>
            <CardContent className="pt-2 text-xs text-slate-500">Real DB count</CardContent>
          </Card>
          <Card>
            <CardHeader className="pb-2">
              <CardDescription>Pending Approvals</CardDescription>
              <CardTitle className="text-2xl tabular-nums">{briefing.snapshot.pending_approvals}</CardTitle>
            </CardHeader>
            <CardContent className="pt-2 text-xs text-slate-500">Awaiting human review</CardContent>
          </Card>
          <Card>
            <CardHeader className="pb-2">
              <CardDescription>Open Deals</CardDescription>
              <CardTitle className="text-2xl tabular-nums">{briefing.snapshot.open_deals}</CardTitle>
            </CardHeader>
            <CardContent className="pt-2 text-xs text-slate-500">Pipeline opportunities</CardContent>
          </Card>
        </div>
      )}

      {queue && (
        <div className="grid gap-6 lg:grid-cols-2">
          <Card>
            <CardHeader>
              <CardTitle>Department Task Queue ({queue.tasks.length})</CardTitle>
              <CardDescription>Work allocated cleanly across Lead Gen, Outreach, Calling, and CRM Ops.</CardDescription>
            </CardHeader>
            <CardContent>
              {queue.tasks.length === 0 ? (
                <EmptyState
                  title="No tasks queued"
                  description="Click 'Generate & Queue Daily Plan' above to populate today's tasks."
                />
              ) : (
                <div className="space-y-2">
                  {queue.tasks.map((t) => (
                    <div key={t.id} className="flex items-center justify-between rounded-md border border-slate-200 bg-slate-50 px-3 py-2 text-xs">
                      <div>
                        <span className="font-semibold text-slate-900">{t.agent_id}</span>
                        <span className="ml-2 text-slate-500">({t.department})</span>
                      </div>
                      <div className="flex items-center gap-2">
                        <Badge tone="slate">P{t.priority}</Badge>
                        <StatusBadge status={t.status} />
                      </div>
                    </div>
                  ))}
                </div>
              )}
            </CardContent>
          </Card>

          <Card>
            <CardHeader>
              <CardTitle>Scheduled Actions & Execution History ({queue.scheduled_actions.length})</CardTitle>
              <CardDescription>Outreach schedules strictly honor local country calling/sending windows.</CardDescription>
            </CardHeader>
            <CardContent>
              {queue.scheduled_actions.length === 0 ? (
                <EmptyState
                  title="No scheduled actions"
                  description="Window-checked scheduled executions appear here once queued."
                />
              ) : (
                <div className="space-y-2">
                  {queue.scheduled_actions.map((s) => (
                    <div key={s.id} className="flex items-center justify-between rounded-md border border-slate-200 bg-slate-50 px-3 py-2 text-xs">
                      <div>
                        <p className="font-semibold text-slate-900">{s.action_type}</p>
                        <p className="text-[11px] text-slate-500">Run at: {new Date(s.run_at).toLocaleString()}</p>
                      </div>
                      <StatusBadge status={s.status} />
                    </div>
                  ))}
                </div>
              )}
            </CardContent>
          </Card>
        </div>
      )}
    </AppShell>
  );
}
