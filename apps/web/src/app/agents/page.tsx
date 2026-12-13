"use client";

import React, { Suspense, useMemo, useState } from "react";
import { useSearchParams } from "next/navigation";
import { useQuery } from "@tanstack/react-query";
import { apiFetch } from "@/lib/api";
import type { AgentSpecStatus, AgentSummary } from "@/lib/types";
import { AppShell } from "@/components/AppShell";
import { Badge, Card, CardContent, CardDescription, CardHeader, CardTitle, InlineAlert, Input, Select, StatusBadge } from "@/components/ui/primitives";

function AgentsRegistryContent() {
  const searchParams = useSearchParams();
  const initialDept = searchParams.get("department") || "all";

  const [department, setDepartment] = useState(initialDept);
  const [statusFilter, setStatusFilter] = useState<string>("all");
  const [search, setSearch] = useState("");
  const [selectedId, setSelectedId] = useState<string | null>(null);

  const query = useQuery({
    queryKey: ["agents-all"],
    queryFn: () => apiFetch<{ total: number; items: AgentSummary[] }>("/api/v1/agents"),
  });

  const filtered = useMemo(() => {
    return (query.data?.items || []).filter((a) => {
      if (department !== "all" && a.department !== department) return false;
      if (statusFilter !== "all" && a.status !== (statusFilter as AgentSpecStatus)) return false;
      if (search.trim()) {
        const q = search.toLowerCase();
        return a.name.toLowerCase().includes(q) || a.id.toLowerCase().includes(q) || String(a.agent_number) === q;
      }
      return true;
    });
  }, [query.data, department, statusFilter, search]);

  const selected = useMemo(
    () => filtered.find((a) => a.id === selectedId) || filtered[0] || null,
    [filtered, selectedId]
  );

  return (
    <AppShell
      title="All 50 Specialist Agents"
      subtitle="Canonical registry with honest launch statuses, build readiness, allowed tools, and dependencies"
    >
      {query.isError && <InlineAlert tone="error" message={(query.error as Error).message} />}

      <Card>
        <CardContent className="grid gap-3 pt-5 sm:grid-cols-3">
          <div>
            <label className="mb-1 block text-xs font-medium text-slate-600">Department</label>
            <Select value={department} onChange={(e) => setDepartment(e.target.value)}>
              <option value="all">All 4 Departments (50)</option>
              <option value="lead_generation">Lead Generation (13)</option>
              <option value="outreach">Outreach (13)</option>
              <option value="sales_calling">Sales Calling (12)</option>
              <option value="crm_operations">CRM Operations (12)</option>
            </Select>
          </div>
          <div>
            <label className="mb-1 block text-xs font-medium text-slate-600">Launch Status</label>
            <Select value={statusFilter} onChange={(e) => setStatusFilter(e.target.value)}>
              <option value="all">All Statuses</option>
              <option value="ACTIVE">ACTIVE</option>
              <option value="MOCK-ONLY">MOCK-ONLY</option>
              <option value="NEEDS-PROVIDER">NEEDS-PROVIDER</option>
              <option value="DISABLED-BY-POLICY">DISABLED-BY-POLICY</option>
            </Select>
          </div>
          <div>
            <label className="mb-1 block text-xs font-medium text-slate-600">Search Agent # or Name</label>
            <Input value={search} onChange={(e) => setSearch(e.target.value)} placeholder="e.g. Verification or 11" />
          </div>
        </CardContent>
      </Card>

      {query.isLoading ? (
        <p className="text-sm text-slate-500">Loading 50-agent registry...</p>
      ) : (
        <div className="grid gap-6 lg:grid-cols-3">
          <Card className="lg:col-span-2">
            <CardHeader>
              <CardTitle>Registered Capabilities ({filtered.length} / {query.data?.total ?? 50})</CardTitle>
              <CardDescription>Click any agent to inspect schemas, tools, and compliance boundaries</CardDescription>
            </CardHeader>
            <CardContent className="divide-y divide-slate-100 p-0">
              {filtered.map((a) => (
                <button
                  key={a.id}
                  type="button"
                  onClick={() => setSelectedId(a.id)}
                  className={`flex w-full items-center justify-between gap-3 px-5 py-3 text-left transition-colors ${
                    selected?.id === a.id ? "bg-blue-50/80" : "hover:bg-slate-50"
                  }`}
                >
                  <div className="min-w-0">
                    <p className="truncate text-sm font-medium text-slate-900">
                      #{a.agent_number} {a.name}
                    </p>
                    <p className="text-xs text-slate-500">
                      {a.department.replace("_", " ")} · Build: {a.implementation_status} · Tests: {a.test_status}
                    </p>
                  </div>
                  <StatusBadge status={a.status} />
                </button>
              ))}
            </CardContent>
          </Card>

          <Card>
            <CardHeader>
              <CardTitle>{selected ? `#${selected.agent_number} ${selected.name}` : "Agent Details"}</CardTitle>
              <CardDescription>{selected ? selected.id : "Select an agent from the list"}</CardDescription>
            </CardHeader>
            <CardContent className="space-y-4 text-xs">
              {selected ? (
                <>
                  <div className="flex flex-wrap gap-1.5">
                    <StatusBadge status={selected.status} />
                    <Badge tone="slate">Model: {selected.model}</Badge>
                    <Badge tone="slate">Prompt: {selected.prompt_version}</Badge>
                  </div>
                  <div>
                    <p className="font-semibold text-slate-800">Responsibilities</p>
                    <ul className="mt-1 list-disc space-y-1 pl-4 text-slate-600">
                      {selected.responsibilities.map((r) => (
                        <li key={r}>{r}</li>
                      ))}
                    </ul>
                  </div>
                  <div>
                    <p className="font-semibold text-slate-800">Allowed Tools</p>
                    <div className="mt-1 flex flex-wrap gap-1">
                      {selected.allowed_tools.map((t) => (
                        <Badge key={t} tone="slate">{t}</Badge>
                      ))}
                    </div>
                  </div>
                  <div>
                    <p className="font-semibold text-slate-800">Trigger → Emitted Events</p>
                    <p className="mt-1 text-slate-600">
                      In: {selected.trigger_events.join(", ") || "—"}
                    </p>
                    <p className="text-slate-600">
                      Out: {selected.emitted_events.join(", ") || "—"}
                    </p>
                  </div>
                  <div>
                    <p className="font-semibold text-slate-800">Dependencies & Approvals</p>
                    <p className="mt-1 text-slate-600">
                      Deps: {selected.dependencies.join(", ") || "None"}
                    </p>
                    <p className="text-slate-600">
                      Approvals: {selected.approval_requirements.join(", ") || "Per tenant operating mode"}
                    </p>
                  </div>
                  <div className="rounded bg-slate-50 p-2.5 text-slate-600">
                    Readiness: <span className="font-medium">{selected.implementation_status}</span> · Tests:{" "}
                    <span className="font-medium">{selected.test_status}</span> · Provider:{" "}
                    <span className="font-medium">{selected.provider_status}</span>
                  </div>
                </>
              ) : (
                <p className="text-slate-500">No agents match your current filters.</p>
              )}
            </CardContent>
          </Card>
        </div>
      )}
    </AppShell>
  );
}

export default function AgentsPage() {
  return (
    <Suspense fallback={<div className="p-8 text-sm text-slate-500">Loading 50-agent registry...</div>}>
      <AgentsRegistryContent />
    </Suspense>
  );
}
