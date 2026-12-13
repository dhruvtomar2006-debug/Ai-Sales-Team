"use client";

import React, { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { apiFetch, ApiError } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { AppShell } from "@/components/AppShell";
import { Badge, Button, Card, CardContent, CardDescription, CardHeader, CardTitle, EmptyState, InlineAlert, Input, Select } from "@/components/ui/primitives";

interface BrainDoc {
  id: string;
  title: string;
  category: string;
  file_name: string;
  file_type: string;
  source_reference: string;
  chunk_count: number;
  created_at: string;
}

interface SearchHit {
  chunk_id: string;
  document_id: string;
  chunk_index: number;
  content: string;
  source_reference: string;
  relevance_score: number;
}

export default function CompanyBrainPage() {
  const { user } = useAuth();
  const qc = useQueryClient();
  const canUpload = user?.role !== "viewer";

  const [title, setTitle] = useState("");
  const [category, setCategory] = useState("pricing");
  const [file, setFile] = useState<File | null>(null);
  const [uploadMsg, setUploadMsg] = useState<string | null>(null);

  const [searchQuery, setSearchQuery] = useState("");
  const [hits, setHits] = useState<SearchHit[] | null>(null);

  const docsQuery = useQuery({
    queryKey: ["brain-documents"],
    queryFn: () => apiFetch<{ items: BrainDoc[] }>("/api/v1/company-brain/documents"),
  });

  const uploadMutation = useMutation({
    mutationFn: async () => {
      if (!file) throw new Error("Select a PDF, DOCX, or TXT file first.");
      const form = new FormData();
      form.append("title", title);
      form.append("category", category);
      form.append("file", file);
      return apiFetch<{ id: string; title: string; chunk_count: number }>("/api/v1/company-brain/documents", {
        method: "POST",
        body: form,
      });
    },
    onSuccess: async (res) => {
      setUploadMsg(`Indexed '${res.title}' (${res.chunk_count} chunks).`);
      setTitle("");
      setFile(null);
      await qc.invalidateQueries({ queryKey: ["brain-documents"] });
    },
  });

  const searchMutation = useMutation({
    mutationFn: () =>
      apiFetch<{ query: string; results: SearchHit[] }>("/api/v1/company-brain/search", {
        method: "POST",
        body: JSON.stringify({ query: searchQuery, limit: 5 }),
      }),
    onSuccess: (res) => setHits(res.results),
  });

  const docs = docsQuery.data?.items || [];

  return (
    <AppShell
      title="Company Brain"
      subtitle="Tenant-isolated knowledge base (PDF, DOCX, TXT) with mandatory source citations"
    >
      <div className="grid gap-6 lg:grid-cols-2">
        <Card>
          <CardHeader>
            <CardTitle>Upload Approved Knowledge Document</CardTitle>
            <CardDescription>Supports TXT, DOCX, and PDF files. Indexed per tenant with SHA-256 verification.</CardDescription>
          </CardHeader>
          <CardContent>
            {!canUpload && (
              <InlineAlert tone="info" message="Viewer role cannot upload documents to Company Brain." />
            )}
            {uploadMsg && <InlineAlert tone="success" message={uploadMsg} />}
            {uploadMutation.isError && (
              <InlineAlert
                tone="error"
                message={uploadMutation.error instanceof ApiError ? uploadMutation.error.message : (uploadMutation.error as Error).message}
              />
            )}
            <form
              onSubmit={(e) => {
                e.preventDefault();
                setUploadMsg(null);
                uploadMutation.mutate();
              }}
              className="mt-3 space-y-3"
            >
              <div>
                <label className="mb-1 block text-xs font-medium text-slate-700">Document Title</label>
                <Input
                  required
                  disabled={!canUpload}
                  value={title}
                  onChange={(e) => setTitle(e.target.value)}
                  placeholder="e.g. 2026 Enterprise Pricing & FAQs"
                />
              </div>
              <div>
                <label className="mb-1 block text-xs font-medium text-slate-700">Category</label>
                <Select disabled={!canUpload} value={category} onChange={(e) => setCategory(e.target.value)}>
                  <option value="pricing">Pricing & Offers</option>
                  <option value="faq">FAQs & Objections</option>
                  <option value="product">Products & Services</option>
                  <option value="case_study">Case Studies</option>
                  <option value="general">General</option>
                </Select>
              </div>
              <div>
                <label className="mb-1 block text-xs font-medium text-slate-700">File (.txt, .docx, .pdf)</label>
                <input
                  type="file"
                  accept=".txt,.docx,.pdf"
                  disabled={!canUpload}
                  onChange={(e) => setFile(e.target.files?.[0] || null)}
                  className="block w-full text-xs text-slate-600 file:mr-3 file:rounded-md file:border file:border-slate-300 file:bg-white file:px-3 file:py-1.5 file:text-xs file:font-medium file:text-slate-700 hover:file:bg-slate-50"
                />
              </div>
              <Button type="submit" disabled={!canUpload || !file || !title.trim() || uploadMutation.isPending}>
                {uploadMutation.isPending ? "Indexing..." : "Upload & Index Document"}
              </Button>
            </form>
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <CardTitle>Tenant-Isolated Citation Search</CardTitle>
            <CardDescription>Verify what facts agents can retrieve from your Company Brain</CardDescription>
          </CardHeader>
          <CardContent className="space-y-4">
            <form
              onSubmit={(e) => {
                e.preventDefault();
                searchMutation.mutate();
              }}
              className="flex gap-2"
            >
              <Input
                required
                value={searchQuery}
                onChange={(e) => setSearchQuery(e.target.value)}
                placeholder="Search pricing, guarantees, product terms..."
              />
              <Button type="submit" disabled={!searchQuery.trim() || searchMutation.isPending}>
                {searchMutation.isPending ? "Searching..." : "Search"}
              </Button>
            </form>

            {searchMutation.isError && (
              <InlineAlert tone="error" message={(searchMutation.error as Error).message} />
            )}

            {hits === null ? (
              <p className="text-xs text-slate-500">Enter a query to inspect matching chunks and source references.</p>
            ) : hits.length === 0 ? (
              <EmptyState
                title="No matching Company Brain sources"
                description="When no source exists in Company Brain, agents must flag the gap rather than inventing claims."
              />
            ) : (
              <div className="space-y-2.5">
                {hits.map((hit) => (
                  <div key={hit.chunk_id} className="rounded-md border border-slate-200 bg-slate-50 p-3 text-xs">
                    <p className="text-slate-800">{hit.content}</p>
                    <p className="mt-1.5 font-mono text-[11px] text-blue-700">{hit.source_reference}</p>
                  </div>
                ))}
              </div>
            )}
          </CardContent>
        </Card>
      </div>

      <Card>
        <CardHeader>
          <CardTitle>Indexed Documents ({docs.length})</CardTitle>
          <CardDescription>Stored documents scoped strictly to your tenant</CardDescription>
        </CardHeader>
        <CardContent>
          {docsQuery.isLoading ? (
            <p className="text-sm text-slate-500">Loading documents...</p>
          ) : docs.length === 0 ? (
            <EmptyState
              title="No Company Brain documents uploaded yet"
              description="Upload TXT, DOCX, or PDF documents above to build your company knowledge base."
            />
          ) : (
            <div className="divide-y divide-slate-100">
              {docs.map((d) => (
                <div key={d.id} className="flex flex-wrap items-center justify-between gap-2 py-3 text-sm">
                  <div>
                    <p className="font-medium text-slate-900">{d.title}</p>
                    <p className="text-xs text-slate-500">
                      {d.file_name} · {d.chunk_count} chunks · {d.source_reference}
                    </p>
                  </div>
                  <div className="flex items-center gap-2">
                    <Badge tone="slate">{d.category}</Badge>
                    <Badge tone="blue">{d.file_type.toUpperCase()}</Badge>
                  </div>
                </div>
              ))}
            </div>
          )}
        </CardContent>
      </Card>
    </AppShell>
  );
}
