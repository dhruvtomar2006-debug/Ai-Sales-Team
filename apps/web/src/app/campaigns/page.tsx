"use client";

import React, { useState } from "react";
import Link from "next/link";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { apiFetch, formatApiError } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import type { CampaignItem } from "@/lib/types";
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
  Input,
  Select,
  StatusBadge,
  Textarea,
} from "@/components/ui/primitives";

export default function CampaignsPage() {
  const { user } = useAuth();
  const qc = useQueryClient();
  const canManage = user?.role === "owner" || user?.role === "manager";

  const [name, setName] = useState("");
  const [product, setProduct] = useState("");
  const [businessDesc, setBusinessDesc] = useState("");
  const [industry, setIndustry] = useState("SaaS");
  const [audience, setAudience] = useState("B2B SaaS Founders & CTOs");
  const [country, setCountry] = useState("IN");
  const [companySize, setCompanySize] = useState("10-100 employees");
  const [roles, setRoles] = useState("Founder, CEO, CTO");
  const [leadCount, setLeadCount] = useState("50");
  const [minScore, setMinScore] = useState("50");
  const [dailyLimit, setDailyLimit] = useState("25");
  const [budgetUsd, setBudgetUsd] = useState("5");
  const [approvalMode, setApprovalMode] = useState("draft_and_approve");
  const [saveMode, setSaveMode] = useState<"draft" | "template" | "submit_for_approval">("submit_for_approval");
  const [feedback, setFeedback] = useState<string | null>(null);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  const query = useQuery({
    queryKey: ["workspace-campaigns"],
    queryFn: () => apiFetch<{ items: CampaignItem[] }>("/api/v1/workspace/campaigns"),
  });

  const buildMutation = useMutation({
    mutationFn: () =>
      apiFetch<{ id: string; name: string; status: string; approval_request_id: string | null }>(
        "/api/v1/campaigns/builder",
        {
          method: "POST",
          body: JSON.stringify({
            name,
            product: product || undefined,
            business_description: businessDesc || undefined,
            industry,
            audience,
            country,
            company_size: companySize,
            roles: roles.split(",").map((s) => s.trim()).filter(Boolean),
            lead_count: Number(leadCount) || 50,
            sources: ["csv_import", "apollo"],
            min_score: Number(minScore) || 50,
            channels: ["email"],
            daily_limit: Number(dailyLimit) || 25,
            budget_usd: Number(budgetUsd) || 5,
            approval_mode: approvalMode,
            save_mode: saveMode,
          }),
        }
      ),
    onSuccess: async (res) => {
      setErrorMsg(null);
      setFeedback(
        res.approval_request_id
          ? `Campaign '${res.name}' created (${res.status}) and queued for human approval (${res.approval_request_id}).`
          : `Campaign '${res.name}' saved as '${res.status}'.`
      );
      setName("");
      await Promise.all([
        qc.invalidateQueries({ queryKey: ["workspace-campaigns"] }),
        qc.invalidateQueries({ queryKey: ["approvals"] }),
        qc.invalidateQueries({ queryKey: ["workspace-overview"] }),
      ]);
    },
    onError: (err) => setErrorMsg(formatApiError(err, "Failed to save campaign.")),
  });

  const stateMutation = useMutation({
    mutationFn: ({ id, action }: { id: string; action: "activate" | "pause" | "resume" | "stop" }) =>
      apiFetch<{ id: string; status: string; cancelled_jobs: number }>(`/api/v1/campaigns/${id}/state`, {
        method: "POST",
        body: JSON.stringify({ action }),
      }),
    onSuccess: async (res) => {
      setErrorMsg(null);
      setFeedback(
        `Campaign updated to '${res.status}'.` +
          (res.cancelled_jobs > 0 ? ` Cancelled ${res.cancelled_jobs} queued job(s).` : "")
      );
      await Promise.all([
        qc.invalidateQueries({ queryKey: ["workspace-campaigns"] }),
        qc.invalidateQueries({ queryKey: ["planner-queue"] }),
      ]);
    },
    onError: (err) => setErrorMsg(formatApiError(err, "Campaign state update failed.")),
  });

  const campaigns = query.data?.items || [];

  return (
    <AppShell
      title="Campaign Management & Builder"
      subtitle="Build targeted multi-channel sales campaigns, templates, budgets, and pause/stop controls"
    >
      <div className="flex flex-wrap gap-2 text-xs">
        <Link href="/command-center">
          <Button size="sm" variant="outline">
            AI Command Center
          </Button>
        </Link>
        <Link href="/daily-planner">
          <Button size="sm" variant="outline">
            Daily Sales Planner →
          </Button>
        </Link>
        <Link href="/approvals">
          <Button size="sm" variant="outline">
            Approval Center
          </Button>
        </Link>
      </div>

      {!canManage && (
        <InlineAlert
          tone="info"
          message={`Your role (${user?.role}) is view-only for Campaign Builder and lifecycle transitions.`}
        />
      )}
      {errorMsg && <InlineAlert tone="error" message={errorMsg} />}
      {feedback && <InlineAlert tone="success" message={feedback} />}

      <Card>
        <CardHeader>
          <CardTitle>Campaign Builder</CardTitle>
          <CardDescription>
            Every campaign enforces explicit lead counts, daily budget caps, and human approval defaults.
          </CardDescription>
        </CardHeader>
        <CardContent>
          <form
            onSubmit={(e) => {
              e.preventDefault();
              buildMutation.mutate();
            }}
            className="space-y-4"
          >
            <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
              <div>
                <label className="mb-1 block text-xs font-medium text-slate-700">Campaign Name *</label>
                <Input required disabled={!canManage} value={name} onChange={(e) => setName(e.target.value)} placeholder="Q1 India SaaS Founders" />
              </div>
              <div>
                <label className="mb-1 block text-xs font-medium text-slate-700">Product / Offering</label>
                <Input disabled={!canManage} value={product} onChange={(e) => setProduct(e.target.value)} placeholder="AI Sales Automation" />
              </div>
              <div>
                <label className="mb-1 block text-xs font-medium text-slate-700">Target Industry</label>
                <Input disabled={!canManage} value={industry} onChange={(e) => setIndustry(e.target.value)} />
              </div>
              <div>
                <label className="mb-1 block text-xs font-medium text-slate-700">Country</label>
                <Select disabled={!canManage} value={country} onChange={(e) => setCountry(e.target.value)}>
                  <option value="IN">India (IN)</option>
                  <option value="US">USA (US)</option>
                  <option value="UK">United Kingdom (UK)</option>
                  <option value="UAE">UAE</option>
                </Select>
              </div>
              <div>
                <label className="mb-1 block text-xs font-medium text-slate-700">Company Size</label>
                <Input disabled={!canManage} value={companySize} onChange={(e) => setCompanySize(e.target.value)} />
              </div>
              <div>
                <label className="mb-1 block text-xs font-medium text-slate-700">Decision-Maker Roles</label>
                <Input disabled={!canManage} value={roles} onChange={(e) => setRoles(e.target.value)} />
              </div>
              <div>
                <label className="mb-1 block text-xs font-medium text-slate-700">Target Lead Count</label>
                <Input type="number" min={1} max={5000} disabled={!canManage} value={leadCount} onChange={(e) => setLeadCount(e.target.value)} />
              </div>
              <div>
                <label className="mb-1 block text-xs font-medium text-slate-700">Min Qualification Score</label>
                <Input type="number" min={0} max={100} disabled={!canManage} value={minScore} onChange={(e) => setMinScore(e.target.value)} />
              </div>
              <div>
                <label className="mb-1 block text-xs font-medium text-slate-700">Daily Limit / Budget ($)</label>
                <div className="grid grid-cols-2 gap-2">
                  <Input type="number" min={1} max={500} disabled={!canManage} value={dailyLimit} onChange={(e) => setDailyLimit(e.target.value)} />
                  <Input type="number" min={0} step="0.5" disabled={!canManage} value={budgetUsd} onChange={(e) => setBudgetUsd(e.target.value)} />
                </div>
              </div>
            </div>

            <div className="grid gap-4 sm:grid-cols-2">
              <div>
                <label className="mb-1 block text-xs font-medium text-slate-700">Target Audience Summary</label>
                <Textarea disabled={!canManage} value={audience} onChange={(e) => setAudience(e.target.value)} />
              </div>
              <div>
                <label className="mb-1 block text-xs font-medium text-slate-700">Business / Campaign Notes</label>
                <Textarea disabled={!canManage} value={businessDesc} onChange={(e) => setBusinessDesc(e.target.value)} placeholder="Describe campaign goal and approved offer..." />
              </div>
            </div>

            <div className="flex flex-wrap items-end justify-between gap-4">
              <div className="grid gap-3 sm:grid-cols-2">
                <div>
                  <label className="mb-1 block text-xs font-medium text-slate-700">Approval Mode</label>
                  <Select disabled={!canManage} value={approvalMode} onChange={(e) => setApprovalMode(e.target.value)}>
                    <option value="draft_and_approve">Draft & Approve (Default)</option>
                    <option value="simulation_only">Simulation Only</option>
                    <option value="draft_only">Draft / Research Only</option>
                    <option value="approved_campaign_execution">Approved Campaign Execution</option>
                  </Select>
                </div>
                <div>
                  <label className="mb-1 block text-xs font-medium text-slate-700">Save Action</label>
                  <Select disabled={!canManage} value={saveMode} onChange={(e) => setSaveMode(e.target.value as "draft" | "template" | "submit_for_approval")}>
                    <option value="submit_for_approval">Submit for Human Approval</option>
                    <option value="draft">Save as Draft</option>
                    <option value="template">Save as Reusable Template</option>
                  </Select>
                </div>
              </div>

              {canManage && (
                <Button type="submit" disabled={buildMutation.isPending || name.trim().length < 2}>
                  {buildMutation.isPending ? "Saving..." : "Save Campaign"}
                </Button>
              )}
            </div>
          </form>
        </CardContent>
      </Card>

      <Card>
        <CardHeader>
          <CardTitle>Tenant Campaigns ({campaigns.length})</CardTitle>
          <CardDescription>Manage active, draft, template, paused, and stopped campaigns.</CardDescription>
        </CardHeader>
        <CardContent>
          {query.isLoading ? (
            <p className="text-sm text-slate-500">Loading campaigns...</p>
          ) : campaigns.length === 0 ? (
            <EmptyState
              title="No campaigns configured yet"
              description="Create a campaign above or convert a Director command from AI Command Center."
            />
          ) : (
            <div className="space-y-3">
              {campaigns.map((camp) => (
                <div key={camp.id} className="flex flex-wrap items-center justify-between gap-3 rounded-lg border border-slate-200 bg-slate-50 p-4 text-xs">
                  <div className="space-y-1">
                    <div className="flex flex-wrap items-center gap-2">
                      <span className="text-sm font-semibold text-slate-900">{camp.name}</span>
                      <StatusBadge status={camp.status} />
                      <Badge tone="slate">{camp.operating_mode}</Badge>
                    </div>
                    <p className="text-slate-600">
                      Target: {camp.target_lead_count} leads · Budget Cap: ${camp.budget_limit_usd} · Channels:{" "}
                      {camp.channels.join(", ")}
                    </p>
                  </div>
                  {canManage && (
                    <div className="flex flex-wrap gap-2">
                      {camp.status !== "active" && (
                        <Button
                          size="sm"
                          disabled={stateMutation.isPending}
                          onClick={() => stateMutation.mutate({ id: camp.id, action: camp.status === "paused" ? "resume" : "activate" })}
                        >
                          {camp.status === "paused" ? "Resume" : "Activate"}
                        </Button>
                      )}
                      {camp.status === "active" && (
                        <Button
                          size="sm"
                          variant="outline"
                          disabled={stateMutation.isPending}
                          onClick={() => stateMutation.mutate({ id: camp.id, action: "pause" })}
                        >
                          Pause
                        </Button>
                      )}
                      {camp.status !== "stopped" && (
                        <Button
                          size="sm"
                          variant="danger"
                          disabled={stateMutation.isPending}
                          onClick={() => stateMutation.mutate({ id: camp.id, action: "stop" })}
                        >
                          Stop
                        </Button>
                      )}
                    </div>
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
