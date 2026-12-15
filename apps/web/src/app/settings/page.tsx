"use client";

import React, { useEffect, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { apiFetch, ApiError } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { AppShell } from "@/components/AppShell";
import { Badge, Button, Card, CardContent, CardDescription, CardHeader, CardTitle, InlineAlert, Input, Select } from "@/components/ui/primitives";

interface SettingsData {
  operating_mode: string;
  available_operating_modes: string[];
  global_kill_switch: boolean;
  daily_budget_usd: number;
  monthly_budget_usd: number;
  default_country: string;
  default_timezone: string;
  pipeline_stages: string[];
}

export default function SettingsPage() {
  const { user } = useAuth();
  const qc = useQueryClient();
  const isOwner = user?.role === "owner";

  const settingsQuery = useQuery({
    queryKey: ["control-settings"],
    queryFn: () => apiFetch<SettingsData>("/api/v1/control/settings"),
  });

  const [operatingMode, setOperatingMode] = useState("draft_and_approve");
  const [dailyBudget, setDailyBudget] = useState("5");
  const [monthlyBudget, setMonthlyBudget] = useState("50");
  const [country, setCountry] = useState("IN");
  const [timezone, setTimezone] = useState("Asia/Kolkata");
  const [saveMsg, setSaveMsg] = useState<string | null>(null);

  const [memberEmail, setMemberEmail] = useState("");
  const [memberName, setMemberName] = useState("");
  const [memberPassword, setMemberPassword] = useState("");
  const [memberRole, setMemberRole] = useState("manager");
  const [memberMsg, setMemberMsg] = useState<string | null>(null);
  const [brandName, setBrandName] = useState("");
  const [brandColor, setBrandColor] = useState("#0f172a");
  const [brandDomain, setBrandDomain] = useState("");
  const [whiteLabelEnabled, setWhiteLabelEnabled] = useState(false);
  const [planKey, setPlanKey] = useState("free");
  const [planMsg, setPlanMsg] = useState<string | null>(null);

  const planBrandingQuery = useQuery({
    queryKey: ["tenant-plan-branding"],
    queryFn: () =>
      apiFetch<{
        plan_key: string;
        plan_details: { name: string; monthly_price_usd: number; max_leads: number; max_daily_sends: number; paid_providers_allowed: boolean };
        branding: { brand_name?: string; primary_color?: string; custom_domain?: string; white_label_enabled?: boolean };
      }>("/api/v1/tenant/plan-branding"),
  });

  useEffect(() => {
    const pb = planBrandingQuery.data;
    if (pb) {
      setPlanKey(pb.plan_key);
      setBrandName(pb.branding.brand_name || "");
      setBrandColor(pb.branding.primary_color || "#0f172a");
      setBrandDomain(pb.branding.custom_domain || "");
      setWhiteLabelEnabled(Boolean(pb.branding.white_label_enabled));
    }
  }, [planBrandingQuery.data]);

  const updateBrandingMutation = useMutation({
    mutationFn: () =>
      apiFetch("/api/v1/tenant/branding", {
        method: "PATCH",
        body: JSON.stringify({
          brand_name: brandName.trim() || undefined,
          primary_color: brandColor,
          custom_domain: brandDomain.trim(),
          white_label_enabled: whiteLabelEnabled,
        }),
      }),
    onSuccess: async () => {
      setPlanMsg("White-label branding preferences saved.");
      await qc.invalidateQueries({ queryKey: ["tenant-plan-branding"] });
    },
  });

  const updatePlanMutation = useMutation({
    mutationFn: (confirmPaid: boolean) =>
      apiFetch("/api/v1/tenant/plan", {
        method: "PATCH",
        body: JSON.stringify({ plan_key: planKey, confirm_paid_upgrade: confirmPaid }),
      }),
    onSuccess: async () => {
      setPlanMsg(`Subscription tier updated to ${planKey}.`);
      await qc.invalidateQueries({ queryKey: ["tenant-plan-branding"] });
    },
  });

  useEffect(() => {
    const s = settingsQuery.data;
    if (s) {
      setOperatingMode(s.operating_mode);
      setDailyBudget(String(s.daily_budget_usd));
      setMonthlyBudget(String(s.monthly_budget_usd));
      setCountry(s.default_country);
      setTimezone(s.default_timezone);
    }
  }, [settingsQuery.data]);

  const updateMutation = useMutation({
    mutationFn: () =>
      apiFetch("/api/v1/control/settings", {
        method: "PATCH",
        body: JSON.stringify({
          operating_mode: operatingMode,
          daily_budget_usd: Number(dailyBudget),
          monthly_budget_usd: Number(monthlyBudget),
          default_country: country,
          default_timezone: timezone,
        }),
      }),
    onSuccess: async () => {
      setSaveMsg("Workspace settings saved and audited.");
      await qc.invalidateQueries({ queryKey: ["control-settings"] });
      await qc.invalidateQueries({ queryKey: ["workspace-overview"] });
    },
  });

  const addMemberMutation = useMutation({
    mutationFn: () =>
      apiFetch<{ user_id: string; role: string }>("/api/v1/auth/members", {
        method: "POST",
        body: JSON.stringify({
          email: memberEmail,
          full_name: memberName,
          password: memberPassword,
          role: memberRole,
        }),
      }),
    onSuccess: (res) => {
      setMemberMsg(`Added team member (${res.role}) to shared company workspace.`);
      setMemberEmail("");
      setMemberName("");
      setMemberPassword("");
    },
  });

  return (
    <AppShell
      title="Workspace Settings & Access"
      subtitle="Operating modes, spending caps, default compliance geography, and 4-role RBAC provisioning"
    >
      <div className="grid gap-6 lg:grid-cols-2">
        <Card>
          <CardHeader>
            <CardTitle>Operating Mode & Budget Caps</CardTitle>
            <CardDescription>Default safe mode is draft_and_approve. Only Owners can modify these settings.</CardDescription>
          </CardHeader>
          <CardContent>
            {!isOwner && (
              <InlineAlert tone="info" message={`Your role (${user?.role}) has read-only access to workspace settings.`} />
            )}
            {saveMsg && <InlineAlert tone="success" message={saveMsg} />}
            {updateMutation.isError && (
              <InlineAlert
                tone="error"
                message={updateMutation.error instanceof ApiError ? updateMutation.error.message : "Update failed."}
              />
            )}

            <form
              onSubmit={(e) => {
                e.preventDefault();
                setSaveMsg(null);
                updateMutation.mutate();
              }}
              className="mt-3 space-y-4"
            >
              <div>
                <label className="mb-1 block text-xs font-medium text-slate-700">Operating Mode</label>
                <Select disabled={!isOwner} value={operatingMode} onChange={(e) => setOperatingMode(e.target.value)}>
                  {(settingsQuery.data?.available_operating_modes || ["draft_and_approve"]).map((m) => (
                    <option key={m} value={m}>
                      {m}
                    </option>
                  ))}
                </Select>
              </div>
              <div className="grid grid-cols-2 gap-3">
                <div>
                  <label className="mb-1 block text-xs font-medium text-slate-700">Daily Budget Cap (USD)</label>
                  <Input
                    type="number"
                    step="0.5"
                    min="0"
                    disabled={!isOwner}
                    value={dailyBudget}
                    onChange={(e) => setDailyBudget(e.target.value)}
                  />
                </div>
                <div>
                  <label className="mb-1 block text-xs font-medium text-slate-700">Monthly Budget Cap (USD)</label>
                  <Input
                    type="number"
                    step="1"
                    min="0"
                    disabled={!isOwner}
                    value={monthlyBudget}
                    onChange={(e) => setMonthlyBudget(e.target.value)}
                  />
                </div>
                <div>
                  <label className="mb-1 block text-xs font-medium text-slate-700">Default Country</label>
                  <Select disabled={!isOwner} value={country} onChange={(e) => setCountry(e.target.value)}>
                    <option value="IN">India (IN)</option>
                    <option value="US">USA (US)</option>
                    <option value="UK">UK</option>
                    <option value="UAE">UAE</option>
                  </Select>
                </div>
                <div>
                  <label className="mb-1 block text-xs font-medium text-slate-700">Default Timezone</label>
                  <Input disabled={!isOwner} value={timezone} onChange={(e) => setTimezone(e.target.value)} />
                </div>
              </div>
              {isOwner && (
                <Button type="submit" disabled={updateMutation.isPending}>
                  {updateMutation.isPending ? "Saving..." : "Save Workspace Settings"}
                </Button>
              )}
            </form>
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <CardTitle>Shared Company Team Access (RBAC)</CardTitle>
            <CardDescription>Provision least-privilege members: owner, manager, human_sdr, or viewer</CardDescription>
          </CardHeader>
          <CardContent className="space-y-4">
            {!isOwner ? (
              <InlineAlert tone="info" message="Only Owners can add team members to the shared company workspace." />
            ) : (
              <form
                onSubmit={(e) => {
                  e.preventDefault();
                  setMemberMsg(null);
                  addMemberMutation.mutate();
                }}
                className="space-y-3"
              >
                {memberMsg && <InlineAlert tone="success" message={memberMsg} />}
                {addMemberMutation.isError && (
                  <InlineAlert
                    tone="error"
                    message={addMemberMutation.error instanceof ApiError ? addMemberMutation.error.message : "Failed to add member."}
                  />
                )}
                <div className="grid gap-3 sm:grid-cols-2">
                  <Input required placeholder="Full Name" value={memberName} onChange={(e) => setMemberName(e.target.value)} />
                  <Input required type="email" placeholder="Work Email" value={memberEmail} onChange={(e) => setMemberEmail(e.target.value)} />
                </div>
                <div className="grid gap-3 sm:grid-cols-2">
                  <Input
                    required
                    type="password"
                    minLength={8}
                    placeholder="Initial Password (8+ chars)"
                    value={memberPassword}
                    onChange={(e) => setMemberPassword(e.target.value)}
                  />
                  <Select value={memberRole} onChange={(e) => setMemberRole(e.target.value)}>
                    <option value="manager">manager</option>
                    <option value="human_sdr">human_sdr</option>
                    <option value="viewer">viewer</option>
                    <option value="owner">owner</option>
                  </Select>
                </div>
                <Button type="submit" disabled={addMemberMutation.isPending}>
                  {addMemberMutation.isPending ? "Provisioning..." : "Add Workspace Member"}
                </Button>
              </form>
            )}

            <div className="border-t border-slate-100 pt-3">
              <p className="mb-2 text-xs font-semibold text-slate-700">Default Deal Pipeline Stages</p>
              <div className="flex flex-wrap gap-1.5">
                {(settingsQuery.data?.pipeline_stages || []).map((st) => (
                  <Badge key={st} tone="slate">{st}</Badge>
                ))}
              </div>
            </div>
          </CardContent>
        </Card>
      </div>

      <Card>
        <CardHeader>
          <CardTitle>Subscription Tier & White-Label Branding (Phase 10+)</CardTitle>
          <CardDescription>
            Free tier is enabled by default ($0/mo). Upgrading to paid tiers requires explicit owner confirmation.
          </CardDescription>
        </CardHeader>
        <CardContent className="space-y-4">
          {planMsg && <InlineAlert tone="success" message={planMsg} />}
          {updatePlanMutation.isError && (
            <InlineAlert
              tone="error"
              message={updatePlanMutation.error instanceof ApiError ? updatePlanMutation.error.message : "Plan update rejected."}
            />
          )}
          <div className="grid gap-4 md:grid-cols-2">
            <div className="space-y-2 rounded-md border border-slate-200 bg-slate-50 p-3 text-xs">
              <p className="font-semibold text-slate-900">
                Active Plan: {planBrandingQuery.data?.plan_details.name || "Free Tier"} ($
                {planBrandingQuery.data?.plan_details.monthly_price_usd ?? 0}/mo)
              </p>
              <p className="text-slate-600">
                Quotas: {planBrandingQuery.data?.plan_details.max_leads ?? 200} leads ·{" "}
                {planBrandingQuery.data?.plan_details.max_daily_sends ?? 25} sends/day
              </p>
              {isOwner && (
                <div className="flex flex-wrap items-center gap-2 pt-1">
                  <Select className="w-44" value={planKey} onChange={(e) => setPlanKey(e.target.value)}>
                    <option value="free">Free Tier ($0/mo)</option>
                    <option value="starter_pilot">Starter Pilot ($49/mo)</option>
                    <option value="growth">Growth ($149/mo)</option>
                  </Select>
                  <Button
                    size="sm"
                    variant="secondary"
                    disabled={updatePlanMutation.isPending}
                    onClick={() => updatePlanMutation.mutate(planKey !== "free")}
                  >
                    Confirm Plan Change
                  </Button>
                </div>
              )}
            </div>

            <div className="space-y-2 rounded-md border border-slate-200 bg-slate-50 p-3 text-xs">
              <p className="font-semibold text-slate-900">White-Label Workspace Identity</p>
              <div className="grid gap-2 sm:grid-cols-2">
                <Input placeholder="Brand Name" value={brandName} onChange={(e) => setBrandName(e.target.value)} disabled={!isOwner} />
                <Input placeholder="Custom Domain (optional)" value={brandDomain} onChange={(e) => setBrandDomain(e.target.value)} disabled={!isOwner} />
              </div>
              <div className="flex flex-wrap items-center justify-between gap-2 pt-1">
                <label className="flex items-center gap-2 text-slate-700">
                  <input
                    type="checkbox"
                    checked={whiteLabelEnabled}
                    disabled={!isOwner}
                    onChange={(e) => setWhiteLabelEnabled(e.target.checked)}
                  />
                  Enable White-Label Branding
                </label>
                {isOwner && (
                  <Button size="sm" variant="outline" disabled={updateBrandingMutation.isPending} onClick={() => updateBrandingMutation.mutate()}>
                    Save Branding
                  </Button>
                )}
              </div>
            </div>
          </div>
        </CardContent>
      </Card>
    </AppShell>
  );
}
