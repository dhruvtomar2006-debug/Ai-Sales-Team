"use client";

import React, { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { apiFetch, ApiError } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import type { ApprovalItem } from "@/lib/types";
import { AppShell } from "@/components/AppShell";
import { Button, Card, CardContent, CardDescription, CardHeader, CardTitle, EmptyState, InlineAlert, Input, StatusBadge } from "@/components/ui/primitives";

export default function ApprovalsPage() {
  const { user } = useAuth();
  const qc = useQueryClient();
  const canDecide = user?.role === "owner" || user?.role === "manager";
  const [note, setNote] = useState("");
  const [feedback, setFeedback] = useState<string | null>(null);

  const query = useQuery({
    queryKey: ["approvals"],
    queryFn: () => apiFetch<{ items: ApprovalItem[] }>("/api/v1/control/approvals"),
  });

  const decideMutation = useMutation({
    mutationFn: ({ id, decision }: { id: string; decision: string }) =>
      apiFetch<{ id: string; status: string }>(`/api/v1/control/approvals/${id}/decide`, {
        method: "POST",
        body: JSON.stringify({ decision, note: note || undefined }),
      }),
    onSuccess: async (res) => {
      setFeedback(`Approval ${res.id} updated to '${res.status}'.`);
      setNote("");
      await qc.invalidateQueries({ queryKey: ["approvals"] });
      await qc.invalidateQueries({ queryKey: ["workspace-overview"] });
    },
  });

  const items = query.data?.items || [];

  return (
    <AppShell
      title="Approval Center"
      subtitle="Human Approval Gate — draft-and-approve default with auditable owner/manager decisions"
    >
      {!canDecide && (
        <InlineAlert
          tone="info"
          message={`Your role (${user?.role}) can view approvals only. Owners and Managers execute decisions.`}
        />
      )}
      {feedback && <InlineAlert tone="success" message={feedback} />}
      {decideMutation.isError && (
        <InlineAlert
          tone="error"
          message={decideMutation.error instanceof ApiError ? decideMutation.error.message : "Decision failed."}
        />
      )}
      {query.isError && <InlineAlert tone="error" message={(query.error as Error).message} />}

      {canDecide && items.some((i) => i.status === "pending") && (
        <Card>
          <CardContent className="pt-5">
            <label className="mb-1 block text-xs font-medium text-slate-700">Decision Note (Optional, recorded in Audit Log)</label>
            <Input
              value={note}
              onChange={(e) => setNote(e.target.value)}
              placeholder="e.g. Verified target segment and budget cap"
            />
          </CardContent>
        </Card>
      )}

      {query.isLoading ? (
        <p className="text-sm text-slate-500">Loading approval queue...</p>
      ) : items.length === 0 ? (
        <EmptyState
          title="No approval requests queued"
          description="Pending campaign launches, outreach sends, discounts, and escalations appear here when queued."
        />
      ) : (
        <div className="space-y-3">
          {items.map((item) => (
            <Card key={item.id}>
              <CardHeader>
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div>
                    <CardTitle>{item.summary}</CardTitle>
                    <CardDescription className="mt-1">
                      Action: {item.action_type} · Resource: {item.resource_type} ({item.resource_id})
                    </CardDescription>
                  </div>
                  <StatusBadge status={item.status} />
                </div>
              </CardHeader>
              <CardContent className="flex flex-wrap items-center justify-between gap-3">
                <span className="text-xs text-slate-500">
                  Created {new Date(item.created_at).toLocaleString()}
                </span>
                {canDecide && item.status === "pending" && (
                  <div className="flex flex-wrap gap-2">
                    <Button
                      size="sm"
                      disabled={decideMutation.isPending}
                      onClick={() => decideMutation.mutate({ id: item.id, decision: "approve" })}
                    >
                      Approve
                    </Button>
                    <Button
                      size="sm"
                      variant="outline"
                      disabled={decideMutation.isPending}
                      onClick={() => decideMutation.mutate({ id: item.id, decision: "pause" })}
                    >
                      Pause
                    </Button>
                    <Button
                      size="sm"
                      variant="outline"
                      disabled={decideMutation.isPending}
                      onClick={() => decideMutation.mutate({ id: item.id, decision: "escalate" })}
                    >
                      Escalate
                    </Button>
                    <Button
                      size="sm"
                      variant="danger"
                      disabled={decideMutation.isPending}
                      onClick={() => decideMutation.mutate({ id: item.id, decision: "reject" })}
                    >
                      Reject
                    </Button>
                  </div>
                )}
              </CardContent>
            </Card>
          ))}
        </div>
      )}
    </AppShell>
  );
}
