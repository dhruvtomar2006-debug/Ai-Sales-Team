"use client";

import React, { useEffect, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { apiFetch, ApiError } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { AppShell } from "@/components/AppShell";
import { Button, Card, CardContent, CardDescription, CardHeader, CardTitle, InlineAlert, Input, Textarea } from "@/components/ui/primitives";

interface CompanyProfilePayload {
  company_name: string;
  website?: string | null;
  industry?: string | null;
  description?: string | null;
  products_services: Array<{ name: string; description?: string }>;
  pricing_notes?: string | null;
  ideal_customer_summary?: string | null;
  value_propositions: string[];
  differentiators: string[];
  approved_offers: string[];
  prohibited_claims: string[];
  brand_voice?: string | null;
  supported_languages: string[];
}

export default function OnboardingPage() {
  const { user } = useAuth();
  const qc = useQueryClient();
  const canEdit = user?.role === "owner" || user?.role === "manager";

  const profileQuery = useQuery({
    queryKey: ["company-profile"],
    queryFn: () => apiFetch<{ onboarded: boolean; profile: CompanyProfilePayload | null }>("/api/v1/onboarding/company"),
  });

  const [companyName, setCompanyName] = useState("");
  const [website, setWebsite] = useState("");
  const [industry, setIndustry] = useState("");
  const [description, setDescription] = useState("");
  const [productName, setProductName] = useState("");
  const [pricingNotes, setPricingNotes] = useState("");
  const [icpSummary, setIcpSummary] = useState("");
  const [valueProps, setValueProps] = useState("");
  const [differentiators, setDifferentiators] = useState("");
  const [approvedOffers, setApprovedOffers] = useState("");
  const [prohibitedClaims, setProhibitedClaims] = useState("");
  const [brandVoice, setBrandVoice] = useState("");
  const [languages, setLanguages] = useState("English");
  const [savedMsg, setSavedMsg] = useState<string | null>(null);

  useEffect(() => {
    const p = profileQuery.data?.profile;
    if (p) {
      setCompanyName(p.company_name || "");
      setWebsite(p.website || "");
      setIndustry(p.industry || "");
      setDescription(p.description || "");
      setProductName(p.products_services?.[0]?.name || "");
      setPricingNotes(p.pricing_notes || "");
      setIcpSummary(p.ideal_customer_summary || "");
      setValueProps((p.value_propositions || []).join("\n"));
      setDifferentiators((p.differentiators || []).join("\n"));
      setApprovedOffers((p.approved_offers || []).join("\n"));
      setProhibitedClaims((p.prohibited_claims || []).join("\n"));
      setBrandVoice(p.brand_voice || "");
      setLanguages((p.supported_languages || ["English"]).join(", "));
    }
  }, [profileQuery.data]);

  const saveMutation = useMutation({
    mutationFn: () =>
      apiFetch<{ onboarded: boolean; company_name: string }>("/api/v1/onboarding/company", {
        method: "PUT",
        body: JSON.stringify({
          company_name: companyName,
          website: website || null,
          industry: industry || null,
          description: description || null,
          products_services: productName.trim() ? [{ name: productName.trim() }] : [],
          pricing_notes: pricingNotes || null,
          ideal_customer_summary: icpSummary || null,
          value_propositions: valueProps.split("\n").map((s) => s.trim()).filter(Boolean),
          differentiators: differentiators.split("\n").map((s) => s.trim()).filter(Boolean),
          approved_offers: approvedOffers.split("\n").map((s) => s.trim()).filter(Boolean),
          prohibited_claims: prohibitedClaims.split("\n").map((s) => s.trim()).filter(Boolean),
          brand_voice: brandVoice || null,
          supported_languages: languages.split(",").map((s) => s.trim()).filter(Boolean),
        }),
      }),
    onSuccess: async (res) => {
      setSavedMsg(`Saved company profile for ${res.company_name}.`);
      await qc.invalidateQueries({ queryKey: ["company-profile"] });
      await qc.invalidateQueries({ queryKey: ["workspace-overview"] });
    },
  });

  const handleSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    setSavedMsg(null);
    saveMutation.mutate();
  };

  return (
    <AppShell
      title="Company Onboarding"
      subtitle="Grounded business identity, approved offers, and prohibited claims used by the AI Sales Director"
    >
      {!canEdit && (
        <InlineAlert
          tone="info"
          message={`Your role (${user?.role}) has read-only access to company onboarding. Only Owners and Managers can update this profile.`}
        />
      )}
      {savedMsg && <InlineAlert tone="success" message={savedMsg} />}
      {saveMutation.isError && (
        <InlineAlert
          tone="error"
          message={saveMutation.error instanceof ApiError ? saveMutation.error.message : "Failed to save onboarding profile."}
        />
      )}

      <Card>
        <CardHeader>
          <CardTitle>Company Profile & Commercial Guardrails</CardTitle>
          <CardDescription>
            Agents must cite this profile or uploaded Company Brain documents. Unapproved claims are flagged before send.
          </CardDescription>
        </CardHeader>
        <CardContent>
          {profileQuery.isLoading ? (
            <p className="text-sm text-slate-500">Loading company profile...</p>
          ) : (
            <form onSubmit={handleSubmit} className="space-y-4">
              <div className="grid gap-4 sm:grid-cols-2">
                <div>
                  <label className="mb-1 block text-xs font-medium text-slate-700">Company Name *</label>
                  <Input required disabled={!canEdit} value={companyName} onChange={(e) => setCompanyName(e.target.value)} />
                </div>
                <div>
                  <label className="mb-1 block text-xs font-medium text-slate-700">Website</label>
                  <Input disabled={!canEdit} value={website} onChange={(e) => setWebsite(e.target.value)} placeholder="https://company.com" />
                </div>
                <div>
                  <label className="mb-1 block text-xs font-medium text-slate-700">Industry</label>
                  <Input disabled={!canEdit} value={industry} onChange={(e) => setIndustry(e.target.value)} placeholder="B2B AI Automation" />
                </div>
                <div>
                  <label className="mb-1 block text-xs font-medium text-slate-700">Primary Product / Service *</label>
                  <Input required disabled={!canEdit} value={productName} onChange={(e) => setProductName(e.target.value)} placeholder="AI Sales Workflow Automation" />
                </div>
              </div>

              <div>
                <label className="mb-1 block text-xs font-medium text-slate-700">Company Description</label>
                <Textarea disabled={!canEdit} value={description} onChange={(e) => setDescription(e.target.value)} />
              </div>

              <div className="grid gap-4 sm:grid-cols-2">
                <div>
                  <label className="mb-1 block text-xs font-medium text-slate-700">Ideal Customer Profile (ICP) Summary</label>
                  <Textarea disabled={!canEdit} value={icpSummary} onChange={(e) => setIcpSummary(e.target.value)} />
                </div>
                <div>
                  <label className="mb-1 block text-xs font-medium text-slate-700">Approved Pricing & Offers Notes</label>
                  <Textarea disabled={!canEdit} value={pricingNotes} onChange={(e) => setPricingNotes(e.target.value)} />
                </div>
                <div>
                  <label className="mb-1 block text-xs font-medium text-slate-700">Value Propositions (one per line)</label>
                  <Textarea disabled={!canEdit} value={valueProps} onChange={(e) => setValueProps(e.target.value)} />
                </div>
                <div>
                  <label className="mb-1 block text-xs font-medium text-slate-700">Differentiators (one per line)</label>
                  <Textarea disabled={!canEdit} value={differentiators} onChange={(e) => setDifferentiators(e.target.value)} />
                </div>
                <div>
                  <label className="mb-1 block text-xs font-medium text-slate-700">Approved Offers (one per line)</label>
                  <Textarea disabled={!canEdit} value={approvedOffers} onChange={(e) => setApprovedOffers(e.target.value)} />
                </div>
                <div>
                  <label className="mb-1 block text-xs font-medium text-slate-700">Prohibited Claims (one per line)</label>
                  <Textarea
                    disabled={!canEdit}
                    value={prohibitedClaims}
                    onChange={(e) => setProhibitedClaims(e.target.value)}
                    placeholder="guarantee 10x ROI"
                  />
                </div>
              </div>

              <div className="grid gap-4 sm:grid-cols-2">
                <div>
                  <label className="mb-1 block text-xs font-medium text-slate-700">Brand Voice</label>
                  <Input disabled={!canEdit} value={brandVoice} onChange={(e) => setBrandVoice(e.target.value)} placeholder="Concise, evidence-led, consultative" />
                </div>
                <div>
                  <label className="mb-1 block text-xs font-medium text-slate-700">Supported Languages (comma-separated)</label>
                  <Input disabled={!canEdit} value={languages} onChange={(e) => setLanguages(e.target.value)} />
                </div>
              </div>

              {canEdit && (
                <div className="flex justify-end">
                  <Button type="submit" disabled={saveMutation.isPending}>
                    {saveMutation.isPending ? "Saving..." : "Save Company Onboarding"}
                  </Button>
                </div>
              )}
            </form>
          )}
        </CardContent>
      </Card>
    </AppShell>
  );
}
