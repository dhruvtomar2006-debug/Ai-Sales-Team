"use client";

import React, { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { apiFetch, ApiError } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import type { KillSwitchItem } from "@/lib/types";
import { AppShell } from "@/components/AppShell";
import { Badge, Button, Card, CardContent, CardDescription, CardHeader, CardTitle, InlineAlert, Input, Select, StatusBadge } from "@/components/ui/primitives";

interface CanSendResponse {
  decision: "allow" | "deny" | "needs_approval";
  allowed: boolean;
  reasons: string[];
  country_code: string;
  rule_version: string;
}

export default function ComplianceCenterPage() {
  const { user } = useAuth();
  const qc = useQueryClient();
  const isOwner = user?.role === "owner";
  const canManageChannelSwitch = user?.role === "owner" || user?.role === "manager";
  const canSuppress = user?.role !== "viewer";

  const [scopeType, setScopeType] = useState<"global" | "tenant" | "channel" | "campaign">("channel");
  const [scopeId, setScopeId] = useState("email");
  const [reason, setReason] = useState("Manual safety pause");

  const [testChannel, setTestChannel] = useState("email");
  const [testRecipient, setTestRecipient] = useState("prospect@example.com");
  const [testCountry, setTestCountry] = useState("IN");
  const [testApprovalGranted, setTestApprovalGranted] = useState(false);
  const [canSendResult, setCanSendResult] = useState<CanSendResponse | null>(null);

  const [supChannel, setSupChannel] = useState("all");
  const [supId, setSupId] = useState("");
  const [supReason, setSupReason] = useState("Opt-out requested");

  const ksQuery = useQuery({
    queryKey: ["kill-switches"],
    queryFn: () => apiFetch<{ items: KillSwitchItem[] }>("/api/v1/control/kill-switches"),
  });

  const supQuery = useQuery({
    queryKey: ["suppression"],
    queryFn: () => apiFetch<{ items: Array<{ id: string; channel: string; identifier: string; reason: string }> }>("/api/v1/control/suppression"),
  });

  const settingsQuery = useQuery({
    queryKey: ["control-settings"],
    queryFn: () => apiFetch<{ effective_country_rules: Record<string, Record<string, unknown>> }>("/api/v1/control/settings"),
  });

  const activateKs = useMutation({
    mutationFn: () =>
      apiFetch<{ id: string; cancelled_jobs: number }>("/api/v1/control/kill-switches", {
        method: "POST",
        body: JSON.stringify({
          scope_type: scopeType,
          scope_id: scopeType === "channel" || scopeType === "campaign" ? scopeId : null,
          reason,
        }),
      }),
    onSuccess: async () => {
      await qc.invalidateQueries({ queryKey: ["kill-switches"] });
      await qc.invalidateQueries({ queryKey: ["workspace-overview"] });
    },
  });

  const deactivateKs = useMutation({
    mutationFn: (id: string) =>
      apiFetch(`/api/v1/control/kill-switches/${id}`, { method: "DELETE" }),
    onSuccess: async () => {
      await qc.invalidateQueries({ queryKey: ["kill-switches"] });
      await qc.invalidateQueries({ queryKey: ["workspace-overview"] });
    },
  });

  const canSendMutation = useMutation({
    mutationFn: () =>
      apiFetch<CanSendResponse>("/api/v1/control/can-send", {
        method: "POST",
        body: JSON.stringify({
          channel: testChannel,
          recipient_identifier: testRecipient,
          country_code: testCountry,
          has_unsubscribe_mechanism: true,
          approval_granted: testApprovalGranted,
        }),
      }),
    onSuccess: (res) => setCanSendResult(res),
  });

  const addSupMutation = useMutation({
    mutationFn: () =>
      apiFetch("/api/v1/control/suppression", {
        method: "POST",
        body: JSON.stringify({ channel: supChannel, identifier: supId, reason: supReason }),
      }),
    onSuccess: async () => {
      setSupId("");
      await qc.invalidateQueries({ queryKey: ["suppression"] });
    },
  });

  return (
    <AppShell
      title="Compliance Center"
      subtitle="Multi-scope kill switches, fail-closed can_send gate, suppression list, and starter country rules"
    >
      <div className="grid gap-6 lg:grid-cols-2">
        {/* Kill Switch Controls */}
        <Card>
          <CardHeader>
            <CardTitle>Emergency Kill Switches</CardTitle>
            <CardDescription>
              Stops queued jobs immediately across global, tenant, channel, or campaign scopes.
            </CardDescription>
          </CardHeader>
          <CardContent className="space-y-4">
            {activateKs.isError && (
              <InlineAlert
                tone="error"
                message={activateKs.error instanceof ApiError ? activateKs.error.message : "Kill switch failed."}
              />
            )}
            <div className="grid gap-3 sm:grid-cols-3">
              <div>
                <label className="mb-1 block text-xs font-medium text-slate-700">Scope</label>
                <Select
                  disabled={!canManageChannelSwitch}
                  value={scopeType}
                  onChange={(e) => setScopeType(e.target.value as "global" | "tenant" | "channel" | "campaign")}
                >
                  <option value="channel">Channel</option>
                  <option value="campaign">Campaign</option>
                  {isOwner && <option value="tenant">Tenant-Wide</option>}
                  {isOwner && <option value="global">Global</option>}
                </Select>
              </div>
              <div>
                <label className="mb-1 block text-xs font-medium text-slate-700">Target ID</label>
                <Input
                  disabled={!canManageChannelSwitch || scopeType === "global" || scopeType === "tenant"}
                  value={scopeId}
                  onChange={(e) => setScopeId(e.target.value)}
                  placeholder="email / voice / campaign_id"
                />
              </div>
              <div>
                <label className="mb-1 block text-xs font-medium text-slate-700">Reason</label>
                <Input disabled={!canManageChannelSwitch} value={reason} onChange={(e) => setReason(e.target.value)} />
              </div>
            </div>
            <Button
              type="button"
              variant="danger"
              disabled={!canManageChannelSwitch || activateKs.isPending}
              onClick={() => activateKs.mutate()}
            >
              {activateKs.isPending ? "Activating..." : "Activate Kill Switch"}
            </Button>

            <div className="space-y-2 border-t border-slate-100 pt-3">
              {(ksQuery.data?.items || []).length === 0 ? (
                <p className="text-xs text-slate-500">No kill switches recorded.</p>
              ) : (
                (ksQuery.data?.items || []).map((k) => (
                  <div key={k.id} className="flex items-center justify-between rounded border border-slate-200 px-3 py-2 text-xs">
                    <div>
                      <span className="font-semibold">{k.scope_type}</span>
                      {k.scope_id ? ` (${k.scope_id})` : ""} — {k.reason}
                    </div>
                    <div className="flex items-center gap-2">
                      <Badge tone={k.is_active ? "rose" : "slate"}>{k.is_active ? "ACTIVE" : "INACTIVE"}</Badge>
                      {k.is_active && isOwner && (
                        <Button size="sm" variant="outline" onClick={() => deactivateKs.mutate(k.id)}>
                          Deactivate
                        </Button>
                      )}
                    </div>
                  </div>
                ))
              )}
            </div>
          </CardContent>
        </Card>

        {/* Central can_send Tester */}
        <Card>
          <CardHeader>
            <CardTitle>Central `can_send` Gate Verification</CardTitle>
            <CardDescription>Tests real compliance evaluation (`allow` / `deny` / `needs_approval`)</CardDescription>
          </CardHeader>
          <CardContent className="space-y-4">
            <div className="grid gap-3 sm:grid-cols-3">
              <div>
                <label className="mb-1 block text-xs font-medium text-slate-700">Channel</label>
                <Select value={testChannel} onChange={(e) => setTestChannel(e.target.value)}>
                  <option value="email">email</option>
                  <option value="voice">voice</option>
                  <option value="whatsapp">whatsapp</option>
                  <option value="sms">sms</option>
                </Select>
              </div>
              <div>
                <label className="mb-1 block text-xs font-medium text-slate-700">Country</label>
                <Select value={testCountry} onChange={(e) => setTestCountry(e.target.value)}>
                  <option value="IN">India (IN)</option>
                  <option value="US">USA (US)</option>
                  <option value="UK">UK</option>
                  <option value="UAE">UAE</option>
                </Select>
              </div>
              <div>
                <label className="mb-1 block text-xs font-medium text-slate-700">Recipient</label>
                <Input value={testRecipient} onChange={(e) => setTestRecipient(e.target.value)} />
              </div>
            </div>
            <label className="flex items-center gap-2 text-xs text-slate-700">
              <input
                type="checkbox"
                checked={testApprovalGranted}
                onChange={(e) => setTestApprovalGranted(e.target.checked)}
              />
              Simulate owner approval granted
            </label>
            <Button type="button" onClick={() => canSendMutation.mutate()} disabled={canSendMutation.isPending}>
              {canSendMutation.isPending ? "Evaluating..." : "Run can_send Check"}
            </Button>

            {canSendResult && (
              <div className="rounded-md border border-slate-200 bg-slate-50 p-3 text-xs space-y-1.5">
                <div className="flex items-center gap-2">
                  <span className="font-semibold">Decision:</span>
                  <StatusBadge status={canSendResult.decision} />
                  <span className="text-slate-500">Rule v{canSendResult.rule_version}</span>
                </div>
                <ul className="list-disc pl-4 text-slate-700">
                  {canSendResult.reasons.map((r) => (
                    <li key={r}>{r}</li>
                  ))}
                </ul>
              </div>
            )}
          </CardContent>
        </Card>
      </div>

      {/* Suppression List + Starter Country Rules */}
      <div className="grid gap-6 lg:grid-cols-2">
        <Card>
          <CardHeader>
            <CardTitle>Suppression List ({supQuery.data?.items.length ?? 0})</CardTitle>
            <CardDescription>Opted-out or blocked identifiers enforced before every send/call</CardDescription>
          </CardHeader>
          <CardContent className="space-y-3">
            {addSupMutation.isError && (
              <InlineAlert
                tone="error"
                message={addSupMutation.error instanceof ApiError ? addSupMutation.error.message : "Failed to add suppression."}
              />
            )}
            <form
              onSubmit={(e) => {
                e.preventDefault();
                addSupMutation.mutate();
              }}
              className="grid gap-2 sm:grid-cols-3"
            >
              <Select disabled={!canSuppress} value={supChannel} onChange={(e) => setSupChannel(e.target.value)}>
                <option value="all">All Channels</option>
                <option value="email">Email</option>
                <option value="voice">Voice</option>
                <option value="whatsapp">WhatsApp</option>
              </Select>
              <Input
                required
                disabled={!canSuppress}
                value={supId}
                onChange={(e) => setSupId(e.target.value)}
                placeholder="email or phone"
              />
              <Button type="submit" disabled={!canSuppress || !supId.trim() || addSupMutation.isPending}>
                Add
              </Button>
            </form>
            <div className="space-y-1.5 text-xs">
              {(supQuery.data?.items || []).map((s) => (
                <div key={s.id} className="flex items-center justify-between rounded border border-slate-100 bg-slate-50 px-3 py-1.5">
                  <span className="font-medium">{s.identifier}</span>
                  <span className="text-slate-500">{s.channel} · {s.reason}</span>
                </div>
              ))}
            </div>
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <CardTitle>Versioned Starter Country Rules</CardTitle>
            <CardDescription>Starter only — verify with a qualified lawyer before real outreach</CardDescription>
          </CardHeader>
          <CardContent className="space-y-2 text-xs">
            {Object.entries(settingsQuery.data?.effective_country_rules || {}).map(([code, rule]) => (
              <div key={code} className="rounded border border-slate-200 p-3">
                <div className="flex items-center justify-between">
                  <span className="font-semibold text-slate-900">
                    {code} — {String(rule.name || "")}
                  </span>
                  <Badge tone="slate">v{String(rule.version || "1")}</Badge>
                </div>
                <p className="mt-1 text-slate-600">
                  Calling window:{" "}
                  {JSON.stringify(rule.calling_window_local)} · Verified: {String(rule.last_verified || "—")}
                </p>
              </div>
            ))}
          </CardContent>
        </Card>
      </div>
    </AppShell>
  );
}
