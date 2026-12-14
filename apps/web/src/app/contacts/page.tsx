"use client";

import React, { useState } from "react";
import Link from "next/link";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { apiFetch, formatApiError } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import type { ContactItem } from "@/lib/types";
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
  StatusBadge,
} from "@/components/ui/primitives";

export default function ContactsPage() {
  const { user } = useAuth();
  const qc = useQueryClient();
  const canMutate = user?.role !== "viewer";
  const [feedback, setFeedback] = useState<string | null>(null);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  const contactsQuery = useQuery({
    queryKey: ["workspace-contacts"],
    queryFn: () => apiFetch<{ items: ContactItem[] }>("/api/v1/workspace/contacts"),
  });

  const verifyMutation = useMutation({
    mutationFn: (contactId: string) =>
      apiFetch<{ contact_id: string; email: string | null; status: string; method: string | null; is_mock: boolean }>(
        `/api/v1/contacts/${contactId}/verify-email`,
        { method: "POST", body: JSON.stringify({ use_mock: true }) }
      ),
    onSuccess: async (res) => {
      setErrorMsg(null);
      setFeedback(
        `${res.is_mock ? "[MOCK] " : ""}Verification status for ${res.email || res.contact_id}: '${res.status}' (${res.method || "n/a"}).`
      );
      await qc.invalidateQueries({ queryKey: ["workspace-contacts"] });
    },
    onError: (err) => setErrorMsg(formatApiError(err, "Verification check failed.")),
  });

  const contacts = contactsQuery.data?.items || [];

  return (
    <AppShell
      title="Contact Database & Email Verification"
      subtitle="Verified business contacts without invented addresses — treats unknown strictly as unverified"
    >
      <div className="flex flex-wrap gap-2 text-xs">
        <Link href="/companies">
          <Button size="sm" variant="outline">
            ← Company Database
          </Button>
        </Link>
        <Link href="/leads">
          <Button size="sm" variant="outline">
            Lead Database
          </Button>
        </Link>
      </div>

      {!canMutate && (
        <InlineAlert tone="info" message={`Your role (${user?.role}) is read-only for email verification checks.`} />
      )}
      {errorMsg && <InlineAlert tone="error" message={errorMsg} />}
      {feedback && <InlineAlert tone="success" message={feedback} />}

      <Card>
        <CardHeader>
          <CardTitle>Contacts ({contacts.length})</CardTitle>
          <CardDescription>
            Every email maintains explicit verification status (`unknown`, `invalid`, `risky`, `mock_valid`, `valid`).
          </CardDescription>
        </CardHeader>
        <CardContent>
          {contactsQuery.isLoading ? (
            <p className="text-sm text-slate-500">Loading contacts...</p>
          ) : contacts.length === 0 ? (
            <EmptyState
              title="No contacts stored yet"
              description="Import CSV leads or run Company Enrichment / Lead Discovery to populate contacts."
            />
          ) : (
            <div className="space-y-2.5">
              {contacts.map((ct) => (
                <div key={ct.id} className="flex flex-wrap items-center justify-between gap-3 rounded-md border border-slate-200 bg-slate-50 p-3 text-xs">
                  <div>
                    <div className="flex flex-wrap items-center gap-2">
                      <span className="text-sm font-semibold text-slate-900">{ct.full_name || "Unnamed Contact"}</span>
                      {ct.title && <Badge tone="slate">{ct.title}</Badge>}
                      <StatusBadge status={ct.email_verification_status} />
                    </div>
                    <p className="mt-0.5 text-slate-600">
                      Email: {ct.email || "Missing (not fabricated)"} · Source: {ct.source_provider}
                    </p>
                  </div>
                  {canMutate && ct.email && (
                    <Button size="sm" variant="outline" disabled={verifyMutation.isPending} onClick={() => verifyMutation.mutate(ct.id)}>
                      Verify Email (MOCK)
                    </Button>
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
