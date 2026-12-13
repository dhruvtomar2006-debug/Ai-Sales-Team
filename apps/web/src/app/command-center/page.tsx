"use client";

import React, { useState } from "react";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { apiFetch, ApiError } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { AppShell } from "@/components/AppShell";
import { Badge, Button, Card, CardContent, CardDescription, CardHeader, CardTitle, InlineAlert, Textarea } from "@/components/ui/primitives";

interface DirectorPlanResponse {
  intent: string;
  preview_summary: string;
  ready_for_campaign_creation?: boolean;
  missing_information?: string[];
  parsed_parameters?: {
    product_or_service?: string | null;
    geography?: string | null;
    decision_maker_titles?: string[];
    required_lead_count?: number | null;
    channels?: string[];
    operating_mode?: string;
    requires_human_approval?: boolean;
    daily_budget_usd?: number;
  };
  department_assignments?: Array<{
    department: string;
    manager?: string;
    agents: string[];
  }>;
  validation?: {
    valid: boolean;
    can_create_tasks: boolean;
    errors: string[];
    warnings: string[];
    requires_approval: boolean;
    director_has_direct_send_tools: boolean;
  };
}

export default function CommandCenterPage() {
  const { user } = useAuth();
  const qc = useQueryClient();
  const canCommand = user?.role !== "viewer";
  const canCreateDraft = user?.role === "owner" || user?.role === "manager";

  const [command, setCommand] = useState(
    "Find 50 SaaS startups in USA targeting founders and CEOs. Prepare personalized emails but wait for my approval."
  );
  const [plan, setPlan] = useState<DirectorPlanResponse | null>(null);
  const [draftMsg, setDraftMsg] = useState<string | null>(null);

  const parseMutation = useMutation({
    mutationFn: () =>
      apiFetch<DirectorPlanResponse>("/api/v1/director/command", {
        method: "POST",
        body: JSON.stringify({ command }),
      }),
    onSuccess: (data) => {
      setPlan(data);
      setDraftMsg(null);
    },
  });

  const draftCampaignMutation = useMutation({
    mutationFn: () => {
      const p = plan?.parsed_parameters;
      return apiFetch<{ id: string; status: string; approval_request_id: string }>("/api/v1/workspace/campaigns", {
        method: "POST",
        body: JSON.stringify({
          name: `${p?.geography || "Target"} ${p?.product_or_service || "Campaign"}`.slice(0, 120),
          instruction_text: command,
          target_lead_count: p?.required_lead_count || 50,
          budget_limit_usd: p?.daily_budget_usd || 5.0,
          channels: p?.channels || ["email"],
          plan_json: plan || {},
        }),
      });
    },
    onSuccess: async (res) => {
      setDraftMsg(`Campaign draft queued for approval (ID: ${res.id}, Approval ID: ${res.approval_request_id}).`);
      await qc.invalidateQueries({ queryKey: ["workspace-overview"] });
      await qc.invalidateQueries({ queryKey: ["approvals"] });
    },
  });

  return (
    <AppShell
      title="AI Command Center"
      subtitle="Central AI Sales Director — JSON plan preview & deterministic validation (zero direct send tools)"
    >
      {!canCommand && (
        <InlineAlert tone="info" message="Viewer role cannot submit Director commands. Switch to Owner, Manager, or Human SDR." />
      )}

      <Card>
        <CardHeader>
          <CardTitle>Instruct the Central AI Sales Director</CardTitle>
          <CardDescription>
            Commands are parsed into a validated JSON specification. Essential missing fields trigger clarification questions.
          </CardDescription>
        </CardHeader>
        <CardContent className="space-y-4">
          <Textarea
            value={command}
            onChange={(e) => setCommand(e.target.value)}
            disabled={!canCommand}
            placeholder="e.g. Find 50 SaaS startups in USA targeting founders and CTOs. Prepare emails but do not send until I approve."
          />
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div className="flex flex-wrap gap-2">
              <Button
                type="button"
                variant="outline"
                size="sm"
                onClick={() => setCommand("Pause all voice calls.")}
              >
                Pause all voice calls
              </Button>
              <Button
                type="button"
                variant="outline"
                size="sm"
                onClick={() => setCommand("Show my pending approvals.")}
              >
                Pending approvals
              </Button>
            </div>
            <Button
              type="button"
              disabled={!canCommand || parseMutation.isPending || command.trim().length < 2}
              onClick={() => parseMutation.mutate()}
            >
              {parseMutation.isPending ? "Analyzing..." : "Generate Plan Preview"}
            </Button>
          </div>

          {parseMutation.isError && (
            <InlineAlert
              tone="error"
              message={parseMutation.error instanceof ApiError ? parseMutation.error.message : "Failed to parse command."}
            />
          )}
          {draftMsg && <InlineAlert tone="success" message={draftMsg} />}
          {draftCampaignMutation.isError && (
            <InlineAlert
              tone="error"
              message={
                draftCampaignMutation.error instanceof ApiError
                  ? draftCampaignMutation.error.message
                  : "Failed to queue campaign draft."
              }
            />
          )}
        </CardContent>
      </Card>

      {plan && (
        <div className="grid gap-6 lg:grid-cols-2">
          <Card>
            <CardHeader>
              <div className="flex items-center justify-between">
                <CardTitle>Plan Preview & Deterministic Validation</CardTitle>
                <Badge tone={plan.validation?.valid ? "emerald" : "rose"}>
                  {plan.validation?.valid ? "Validated" : "Validation Blocked"}
                </Badge>
              </div>
              <CardDescription>{plan.preview_summary}</CardDescription>
            </CardHeader>
            <CardContent className="space-y-4 text-sm">
              {plan.missing_information && plan.missing_information.length > 0 && (
                <InlineAlert
                  tone="warning"
                  title="Clarification Required Before Execution"
                  message={plan.missing_information.join(" • ")}
                />
              )}

              {plan.validation && plan.validation.errors.length > 0 && (
                <InlineAlert
                  tone="error"
                  title="Validator Errors"
                  message={plan.validation.errors.join(" • ")}
                />
              )}

              {plan.parsed_parameters && (
                <div className="grid grid-cols-2 gap-2 rounded-md bg-slate-50 p-3 text-xs">
                  <div>
                    <span className="text-slate-500">Product:</span>{" "}
                    <span className="font-medium text-slate-900">{plan.parsed_parameters.product_or_service || "Missing"}</span>
                  </div>
                  <div>
                    <span className="text-slate-500">Geography:</span>{" "}
                    <span className="font-medium text-slate-900">{plan.parsed_parameters.geography || "Missing"}</span>
                  </div>
                  <div>
                    <span className="text-slate-500">Lead Count:</span>{" "}
                    <span className="font-medium text-slate-900">{plan.parsed_parameters.required_lead_count ?? "Missing"}</span>
                  </div>
                  <div>
                    <span className="text-slate-500">Channels:</span>{" "}
                    <span className="font-medium text-slate-900">{(plan.parsed_parameters.channels || []).join(", ")}</span>
                  </div>
                  <div>
                    <span className="text-slate-500">Roles:</span>{" "}
                    <span className="font-medium text-slate-900">
                      {(plan.parsed_parameters.decision_maker_titles || []).join(", ") || "Missing"}
                    </span>
                  </div>
                  <div>
                    <span className="text-slate-500">Approval Gate:</span>{" "}
                    <span className="font-medium text-slate-900">
                      {plan.parsed_parameters.requires_human_approval ? "Required" : "Not required"}
                    </span>
                  </div>
                </div>
              )}

              {plan.intent === "campaign_plan" && plan.validation?.valid && canCreateDraft && (
                <Button
                  type="button"
                  onClick={() => draftCampaignMutation.mutate()}
                  disabled={draftCampaignMutation.isPending}
                >
                  {draftCampaignMutation.isPending ? "Queuing..." : "Save Draft & Request Owner Approval"}
                </Button>
              )}
            </CardContent>
          </Card>

          <Card>
            <CardHeader>
              <CardTitle>Department Manager Delegation</CardTitle>
              <CardDescription>Orchestration mapping across departments (no auto-execution in Phase 1)</CardDescription>
            </CardHeader>
            <CardContent className="space-y-3">
              {(plan.department_assignments || []).length === 0 ? (
                <p className="text-sm text-slate-500">No department delegation required for this query.</p>
              ) : (
                (plan.department_assignments || []).map((d) => (
                  <div key={d.department} className="rounded-md border border-slate-200 p-3">
                    <div className="flex items-center justify-between">
                      <span className="text-sm font-semibold capitalize text-slate-900">
                        {d.department.replace("_", " ")}
                      </span>
                      {d.manager && <Badge tone="slate">{d.manager}</Badge>}
                    </div>
                    <p className="mt-1.5 text-xs text-slate-600">{d.agents.join(", ")}</p>
                  </div>
                ))
              )}
            </CardContent>
          </Card>
        </div>
      )}
    </AppShell>
  );
}
