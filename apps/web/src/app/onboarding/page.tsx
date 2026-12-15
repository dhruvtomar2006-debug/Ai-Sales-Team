"use client";

import React, { useEffect, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { apiFetch, ApiError } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { AppShell } from "@/components/AppShell";
import { Badge, Button, Card, CardContent, CardDescription, CardHeader, CardTitle, InlineAlert, Input, Textarea } from "@/components/ui/primitives";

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
  const [portfolioSamplesText, setPortfolioSamplesText] = useState("");
  const [techStackText, setTechStackText] = useState("");
  const [supportScopeText, setSupportScopeText] = useState("");
  const [starterPricing, setStarterPricing] = useState("");
  const [starterTimeline, setStarterTimeline] = useState("");

  const webdevConfigQuery = useQuery({
    queryKey: ["webdev-service-config"],
    queryFn: () =>
      apiFetch<{
        configured: boolean;
        company_name: string;
        catalog: {
          packages?: Array<{ name: string; pricing_notes?: string; delivery_timeline?: string }>;
          technologies?: string[];
          support_maintenance_plans?: Array<{ name: string; scope_items?: string[]; pricing_notes?: string }>;
          portfolio_samples?: string[];
        };
        unfilled_owner_fields: string[];
      }>("/api/v1/business/webdev-config"),
  });

  useEffect(() => {
    const wc = webdevConfigQuery.data;
    if (wc) {
      setPortfolioSamplesText((wc.catalog.portfolio_samples || []).join("\n"));
      setTechStackText((wc.catalog.technologies || []).join(", "));
      setSupportScopeText((wc.catalog.support_maintenance_plans?.[0]?.scope_items || []).join(", "));
      setStarterPricing(wc.catalog.packages?.[0]?.pricing_notes || "");
      setStarterTimeline(wc.catalog.packages?.[0]?.delivery_timeline || "");
    }
  }, [webdevConfigQuery.data]);

  const presetMutation = useMutation({
    mutationFn: () =>
      apiFetch<{ campaign: { name: string; status: string } }>("/api/v1/business/webdev-preset", {
        method: "POST",
        body: JSON.stringify({ company_name: companyName.trim() || undefined }),
      }),
    onSuccess: async (res) => {
      setSavedMsg(
        `Loaded Web Development Service Catalog, Company Brain brief & draft campaign "${res.campaign.name}" (${res.campaign.status}).`
      );
      await Promise.all([
        qc.invalidateQueries({ queryKey: ["company-profile"] }),
        qc.invalidateQueries({ queryKey: ["webdev-service-config"] }),
        qc.invalidateQueries({ queryKey: ["workspace-campaigns"] }),
      ]);
    },
  });

  const saveWebdevMutation = useMutation({
    mutationFn: () => {
      const baseCatalog = webdevConfigQuery.data?.catalog || {};
      const pkgs = [...(baseCatalog.packages || [])];
      if (pkgs[0]) {
        pkgs[0] = { ...pkgs[0], pricing_notes: starterPricing.trim(), delivery_timeline: starterTimeline.trim() };
      }
      return apiFetch("/api/v1/business/webdev-config", {
        method: "PUT",
        body: JSON.stringify({
          company_name: companyName.trim() || "My Web Development Studio",
          website: website || null,
          pricing_notes: pricingNotes || null,
          brand_voice: brandVoice || null,
          catalog: {
            ...baseCatalog,
            packages: pkgs,
            technologies: techStackText.split(",").map((s) => s.trim()).filter(Boolean),
            portfolio_samples: portfolioSamplesText.split("\n").map((s) => s.trim()).filter(Boolean),
            support_maintenance_plans: [
              {
                name: "Monthly Care & Maintenance Plan",
                scope_items: supportScopeText.split(",").map((s) => s.trim()).filter(Boolean),
                pricing_notes: pricingNotes || "",
              },
            ],
          },
        }),
      });
    },
    onSuccess: async () => {
      setSavedMsg("Saved editable Web Development Service Catalog (zero invented metrics).");
      await Promise.all([
        qc.invalidateQueries({ queryKey: ["webdev-service-config"] }),
        qc.invalidateQueries({ queryKey: ["company-profile"] }),
      ]);
    },
  });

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

      <Card>
        <CardHeader>
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div>
              <CardTitle>Web Development Business Setup (Step 3–4)</CardTitle>
              <CardDescription>
                Editable service packages, verified portfolio links, timelines, tech stack &amp; Hyderabad-first campaign preset. Never pre-fills fake pricing or case studies.
              </CardDescription>
            </div>
            {canEdit && (
              <Button size="sm" variant="secondary" disabled={presetMutation.isPending} onClick={() => presetMutation.mutate()}>
                {presetMutation.isPending ? "Loading Setup..." : "Load Hyderabad Web-Dev Setup"}
              </Button>
            )}
          </div>
        </CardHeader>
        <CardContent className="space-y-4 text-xs">
          {(webdevConfigQuery.data?.unfilled_owner_fields || []).length > 0 && (
            <InlineAlert
              tone="warning"
              title="Owner Input Required Before Real Outreach"
              message={`Missing owner-verified details: ${webdevConfigQuery.data?.unfilled_owner_fields.join(" | ")}`}
            />
          )}

          <div className="grid gap-3 md:grid-cols-2">
            <div>
              <label className="mb-1 block font-medium text-slate-700">Package Pricing Notes (Owner-Verified Only)</label>
              <Input
                disabled={!canEdit}
                placeholder="Leave blank until finalized by owner"
                value={starterPricing}
                onChange={(e) => setStarterPricing(e.target.value)}
              />
            </div>
            <div>
              <label className="mb-1 block font-medium text-slate-700">Estimated Delivery Timeline Range (No Fake Guarantees)</label>
              <Input
                disabled={!canEdit}
                placeholder="e.g. Depends on scope after discovery"
                value={starterTimeline}
                onChange={(e) => setStarterTimeline(e.target.value)}
              />
            </div>
            <div>
              <label className="mb-1 block font-medium text-slate-700">Technologies &amp; Capabilities (comma-separated)</label>
              <Input disabled={!canEdit} value={techStackText} onChange={(e) => setTechStackText(e.target.value)} />
            </div>
            <div>
              <label className="mb-1 block font-medium text-slate-700">Support &amp; Maintenance Scope (comma-separated)</label>
              <Input disabled={!canEdit} value={supportScopeText} onChange={(e) => setSupportScopeText(e.target.value)} />
            </div>
          </div>

          <div>
            <label className="mb-1 block font-medium text-slate-700">Verified Live Portfolio Work Samples (one URL per line — add only genuine links)</label>
            <Textarea
              disabled={!canEdit}
              placeholder="https://verified-client-project.example (leave empty if none yet)"
              value={portfolioSamplesText}
              onChange={(e) => setPortfolioSamplesText(e.target.value)}
            />
          </div>

          <div className="flex flex-wrap items-center justify-between gap-2">
            <div className="flex flex-wrap gap-1.5">
              {(webdevConfigQuery.data?.catalog.packages || []).map((pkg) => (
                <Badge key={pkg.name} tone="slate">{pkg.name}</Badge>
              ))}
            </div>
            {canEdit && (
              <Button size="sm" disabled={saveWebdevMutation.isPending} onClick={() => saveWebdevMutation.mutate()}>
                {saveWebdevMutation.isPending ? "Saving..." : "Save Service Catalog"}
              </Button>
            )}
          </div>
        </CardContent>
      </Card>
    </AppShell>
  );
}
