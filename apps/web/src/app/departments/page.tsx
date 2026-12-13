"use client";

import React from "react";
import Link from "next/link";
import { useQuery } from "@tanstack/react-query";
import { apiFetch } from "@/lib/api";
import type { DepartmentSummary } from "@/lib/types";
import { AppShell } from "@/components/AppShell";
import { Badge, Button, Card, CardContent, CardDescription, CardHeader, CardTitle, InlineAlert, StatusBadge } from "@/components/ui/primitives";

export default function DepartmentsPage() {
  const query = useQuery({
    queryKey: ["departments"],
    queryFn: () =>
      apiFetch<{ total_departments: number; total_department_managers: number; total_agents: number; departments: DepartmentSummary[] }>(
        "/api/v1/departments"
      ),
  });

  return (
    <AppShell
      title="Departments & Managers"
      subtitle="Four specialist departments managed by four orchestration managers (outside the 50-agent count)"
    >
      {query.isError && <InlineAlert tone="error" message={(query.error as Error).message} />}

      {query.isLoading ? (
        <p className="text-sm text-slate-500">Loading department architecture...</p>
      ) : (
        <div className="grid gap-6 lg:grid-cols-2">
          {(query.data?.departments || []).map((dept) => (
            <Card key={dept.id}>
              <CardHeader>
                <div className="flex items-start justify-between gap-2">
                  <div>
                    <CardTitle className="text-base">{dept.name}</CardTitle>
                    <CardDescription className="mt-1">{dept.objective}</CardDescription>
                  </div>
                  <Badge tone="blue">{dept.registered_count} Agents</Badge>
                </div>
                {dept.manager && (
                  <p className="pt-1 text-xs text-slate-600">
                    Orchestration Manager: <span className="font-medium text-slate-900">{dept.manager.name}</span>
                  </p>
                )}
              </CardHeader>
              <CardContent className="space-y-4">
                <div className="flex flex-wrap gap-2 text-xs">
                  <Badge tone="emerald">ACTIVE: {dept.status_breakdown.ACTIVE}</Badge>
                  <Badge tone="amber">MOCK-ONLY: {dept.status_breakdown["MOCK-ONLY"]}</Badge>
                  <Badge tone="blue">NEEDS-PROVIDER: {dept.status_breakdown["NEEDS-PROVIDER"]}</Badge>
                  <Badge tone="rose">DISABLED-BY-POLICY: {dept.status_breakdown["DISABLED-BY-POLICY"]}</Badge>
                </div>

                <div className="max-h-60 space-y-1.5 overflow-y-auto pr-1">
                  {dept.agents.map((a) => (
                    <div
                      key={a.id}
                      className="flex items-center justify-between rounded border border-slate-100 bg-slate-50/70 px-2.5 py-1.5 text-xs"
                    >
                      <span className="font-medium text-slate-800">
                        #{a.agent_number} {a.name}
                      </span>
                      <StatusBadge status={a.status} />
                    </div>
                  ))}
                </div>

                <Link href={`/agents?department=${dept.id}`} className="block">
                  <Button variant="outline" size="sm" className="w-full">
                    Inspect {dept.name} Agents
                  </Button>
                </Link>
              </CardContent>
            </Card>
          ))}
        </div>
      )}
    </AppShell>
  );
}
