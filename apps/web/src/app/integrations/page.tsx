"use client";

import React, { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { apiFetch, ApiError } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import type { ProviderItem } from "@/lib/types";
import { AppShell } from "@/components/AppShell";
import { Badge, Button, Card, CardContent, CardDescription, CardHeader, CardTitle, InlineAlert, Input, Select, StatusBadge } from "@/components/ui/primitives";

export default function IntegrationsPage() {
  const { user } = useAuth();
  const qc = useQueryClient();
  const isOwner = user?.role === "owner";

  const [providerKey, setProviderKey] = useState("gemini_llm");
  const [apiKeyInput, setApiKeyInput] = useState("");
  const [isEnabled, setIsEnabled] = useState(false);
  const [isPaidTier, setIsPaidTier] = useState(false);
  const [confirmPaid, setConfirmPaid] = useState(false);
  const [saveMsg, setSaveMsg] = useState<string | null>(null);

  const query = useQuery({
    queryKey: ["providers"],
    queryFn: () => apiFetch<{ items: ProviderItem[] }>("/api/v1/providers"),
  });

  const saveMutation = useMutation({
    mutationFn: () => {
      const selected = query.data?.items.find((p) => p.provider_key === providerKey);
      return apiFetch<{ provider_key: string; status: string; encrypted: boolean }>("/api/v1/providers/credentials", {
        method: "PUT",
        body: JSON.stringify({
          provider_key: providerKey,
          category: selected?.category || "ai",
          config: { api_key: apiKeyInput },
          is_enabled: isEnabled,
          is_paid_tier: isPaidTier,
          confirm_paid_tier: confirmPaid,
        }),
      });
    },
    onSuccess: async (res) => {
      setSaveMsg(`Saved encrypted configuration for ${res.provider_key} (status: ${res.status}).`);
      setApiKeyInput("");
      await qc.invalidateQueries({ queryKey: ["providers"] });
    },
  });

  return (
    <AppShell
      title="Integrations & Provider Health"
      subtitle="Free-tier-first provider status matrix — secrets encrypted at rest and never returned to the browser"
    >
      {query.isError && <InlineAlert tone="error" message={(query.error as Error).message} />}

      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
        {(query.data?.items || []).map((p) => (
          <Card key={p.provider_key}>
            <CardHeader>
              <div className="flex items-start justify-between gap-2">
                <CardTitle>{p.display_name}</CardTitle>
                <StatusBadge status={p.status} />
              </div>
              <CardDescription>Key: {p.provider_key}</CardDescription>
            </CardHeader>
            <CardContent className="flex flex-wrap gap-2 text-xs">
              <Badge tone="slate">{p.category}</Badge>
              <Badge tone={p.is_paid_tier ? "amber" : "emerald"}>
                {p.is_paid_tier ? "Paid Tier" : "Free Tier Available"}
              </Badge>
            </CardContent>
          </Card>
        ))}
      </div>

      <Card>
        <CardHeader>
          <CardTitle>Store Encrypted Provider Credentials (Owner Only)</CardTitle>
          <CardDescription>
            Phase 1 keeps outreach/voice in mock or disconnected state unless explicitly configured and approved.
          </CardDescription>
        </CardHeader>
        <CardContent>
          {!isOwner ? (
            <InlineAlert tone="info" message="Only workspace Owners can store or enable provider credentials." />
          ) : (
            <form
              onSubmit={(e) => {
                e.preventDefault();
                setSaveMsg(null);
                saveMutation.mutate();
              }}
              className="space-y-4"
            >
              {saveMsg && <InlineAlert tone="success" message={saveMsg} />}
              {saveMutation.isError && (
                <InlineAlert
                  tone="error"
                  message={saveMutation.error instanceof ApiError ? saveMutation.error.message : "Save failed."}
                />
              )}

              <div className="grid gap-4 sm:grid-cols-2">
                <div>
                  <label className="mb-1 block text-xs font-medium text-slate-700">Provider</label>
                  <Select value={providerKey} onChange={(e) => setProviderKey(e.target.value)}>
                    {(query.data?.items || [])
                      .filter((p) => p.status !== "disabled_by_policy")
                      .map((p) => (
                        <option key={p.provider_key} value={p.provider_key}>
                          {p.display_name} ({p.provider_key})
                        </option>
                      ))}
                  </Select>
                </div>
                <div>
                  <label className="mb-1 block text-xs font-medium text-slate-700">API Key / Credential</label>
                  <Input
                    type="password"
                    required
                    value={apiKeyInput}
                    onChange={(e) => setApiKeyInput(e.target.value)}
                    placeholder="Stored encrypted via Fernet"
                  />
                </div>
              </div>

              <div className="flex flex-wrap gap-6 text-xs text-slate-700">
                <label className="flex items-center gap-2">
                  <input type="checkbox" checked={isEnabled} onChange={(e) => setIsEnabled(e.target.checked)} />
                  Enable provider
                </label>
                <label className="flex items-center gap-2">
                  <input type="checkbox" checked={isPaidTier} onChange={(e) => setIsPaidTier(e.target.checked)} />
                  Paid tier service
                </label>
                {isPaidTier && isEnabled && (
                  <label className="flex items-center gap-2 font-medium text-amber-800">
                    <input type="checkbox" checked={confirmPaid} onChange={(e) => setConfirmPaid(e.target.checked)} />
                    Confirm paid-tier activation
                  </label>
                )}
              </div>

              <Button type="submit" disabled={!apiKeyInput.trim() || saveMutation.isPending}>
                {saveMutation.isPending ? "Encrypting & Saving..." : "Save Encrypted Credentials"}
              </Button>
            </form>
          )}
        </CardContent>
      </Card>
    </AppShell>
  );
}
