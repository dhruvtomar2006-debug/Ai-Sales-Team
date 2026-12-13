"use client";

import React, { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { apiFetch } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import type { AuditLogItem } from "@/lib/types";
import { AppShell } from "@/components/AppShell";
import { Badge, Button, Card, CardContent, CardDescription, CardHeader, CardTitle, EmptyState, InlineAlert } from "@/components/ui/primitives";

export default function AuditLogsPage() {
  const { user } = useAuth();
  const qc = useQueryClient();
  const canPoll = user?.role === "owner" || user?.role === "manager";
  const [pollResult, setPollResult] = useState<string | null>(null);

  const logsQuery = useQuery({
    queryKey: ["audit-logs"],
    queryFn: () => apiFetch<{ items: AuditLogItem[] }>("/api/v1/control/audit-logs"),
  });

  const outboxQuery = useQuery({
    queryKey: ["outbox-events"],
    queryFn: () =>
      apiFetch<{ items: Array<{ id: string; event_type: string; aggregate_type: string; status: string; created_at: string }> }>(
        "/api/v1/control/outbox"
      ),
  });

  const pollMutation = useMutation({
    mutationFn: () =>
      apiFetch<{ scanned: number; processed: number; cancelled_by_kill_switch: number; retried: number; failed: number }>(
        "/api/v1/control/outbox/poll",
        { method: "POST" }
      ),
    onSuccess: async (res) => {
      setPollResult(
        `Outbox poll complete: scanned ${res.scanned}, processed ${res.processed}, cancelled ${res.cancelled_by_kill_switch}, failed ${res.failed}.`
      );
      await qc.invalidateQueries({ queryKey: ["outbox-events"] });
      await qc.invalidateQueries({ queryKey: ["audit-logs"] });
    },
  });

  const logs = logsQuery.data?.items || [];
  const outbox = outboxQuery.data?.items || [];

  return (
    <AppShell
      title="Audit Logs & Outbox"
      subtitle="Immutable compliance/security audit trail (scrubbed) and Phase 1 outbox polling worker"
    >
      {logsQuery.isError && <InlineAlert tone="error" message={(logsQuery.error as Error).message} />}
      {pollResult && <InlineAlert tone="success" message={pollResult} />}

      <Card>
        <CardHeader>
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div>
              <CardTitle>Outbox Events ({outbox.length})</CardTitle>
              <CardDescription>Simple relational outbox polling queue (no premature Celery/Redis)</CardDescription>
            </div>
            {canPoll && (
              <Button size="sm" variant="outline" onClick={() => pollMutation.mutate()} disabled={pollMutation.isPending}>
                {pollMutation.isPending ? "Polling..." : "Run Outbox Poll"}
              </Button>
            )}
          </div>
        </CardHeader>
        <CardContent>
          {outbox.length === 0 ? (
            <p className="text-xs text-slate-500">No outbox events queued yet.</p>
          ) : (
            <div className="divide-y divide-slate-100 text-xs">
              {outbox.slice(0, 10).map((e) => (
                <div key={e.id} className="flex items-center justify-between py-2">
                  <span>
                    <span className="font-medium text-slate-900">{e.event_type}</span> · {e.aggregate_type}
                  </span>
                  <Badge tone={e.status === "processed" ? "emerald" : e.status === "pending" ? "amber" : "rose"}>
                    {e.status}
                  </Badge>
                </div>
              ))}
            </div>
          )}
        </CardContent>
      </Card>

      <Card>
        <CardHeader>
          <CardTitle>Immutable Audit Logs ({logs.length})</CardTitle>
          <CardDescription>Recent tenant-scoped security, compliance, and control actions</CardDescription>
        </CardHeader>
        <CardContent>
          {logsQuery.isLoading ? (
            <p className="text-sm text-slate-500">Loading audit logs...</p>
          ) : logs.length === 0 ? (
            <EmptyState title="No audit events found" description="All tenant actions are recorded here automatically." />
          ) : (
            <div className="divide-y divide-slate-100">
              {logs.map((l) => (
                <div key={l.id} className="py-3 text-xs">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <div className="flex items-center gap-2">
                      <Badge tone="slate">{l.actor_type}</Badge>
                      <span className="font-semibold text-slate-900">{l.action}</span>
                      <span className="text-slate-500">
                        on {l.resource_type}
                        {l.resource_id ? ` (${l.resource_id})` : ""}
                      </span>
                    </div>
                    <span className="text-slate-400">{new Date(l.created_at).toLocaleString()}</span>
                  </div>
                  {Object.keys(l.details || {}).length > 0 && (
                    <pre className="mt-1.5 overflow-x-auto rounded bg-slate-50 p-2 text-[11px] text-slate-600">
                      {JSON.stringify(l.details)}
                    </pre>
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
