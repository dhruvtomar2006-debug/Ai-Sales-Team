"use client";

import React, { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { apiFetch, formatApiError } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { AppShell } from "@/components/AppShell";
import { MockModeBanner } from "@/components/MockModeBanner";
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

interface ContactSummary {
  id: string;
  full_name?: string | null;
  email?: string | null;
}

interface ChannelMsgItem {
  id: string;
  channel: string;
  direction: string;
  template_name?: string | null;
  body_text: string;
  status: string;
  provider_message_id?: string | null;
  is_mock: boolean;
}

export default function MessagingPage() {
  const { user } = useAuth();
  const qc = useQueryClient();
  const canMutate = user?.role !== "viewer";

  const [contactId, setContactId] = useState("");
  const [channel, setChannel] = useState<"whatsapp" | "sms">("whatsapp");
  const [templateName, setTemplateName] = useState("discovery_intro_v1");
  const [countryCode, setCountryCode] = useState("IN");
  const [dltTemplateId, setDltTemplateId] = useState("");
  const [dltSenderId, setDltSenderId] = useState("");
  const [bodyText, setBodyText] = useState("Namaste, quick follow up on automating your outbound sales workflow.");
  const [feedback, setFeedback] = useState<string | null>(null);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  const contactsQuery = useQuery({
    queryKey: ["workspace-contacts"],
    queryFn: () => apiFetch<{ items: ContactSummary[] }>("/api/v1/workspace/contacts"),
  });

  const messagesQuery = useQuery({
    queryKey: ["messaging-messages"],
    queryFn: () => apiFetch<{ items: ChannelMsgItem[] }>("/api/v1/messaging/messages"),
  });

  const sendMutation = useMutation({
    mutationFn: (useMock: boolean) =>
      apiFetch<{ id: string; status: string; provider_message_id: string; is_mock: boolean }>("/api/v1/messaging/send", {
        method: "POST",
        body: JSON.stringify({
          contact_id: contactId,
          channel,
          template_name: templateName.trim(),
          body_text: bodyText.trim(),
          dlt_template_id: dltTemplateId.trim() || null,
          dlt_sender_id: dltSenderId.trim() || null,
          country_code: countryCode,
          use_mock: useMock,
        }),
      }),
    onSuccess: async (res) => {
      setErrorMsg(null);
      setFeedback(`${res.is_mock ? "[MOCK] " : ""}Message dispatched (${res.status}) · ID: ${res.provider_message_id}`);
      await qc.invalidateQueries({ queryKey: ["messaging-messages"] });
    },
    onError: (err) => setErrorMsg(formatApiError(err, "Message dispatch blocked by compliance or NEEDS-PROVIDER.")),
  });

  const contacts = contactsQuery.data?.items || [];
  const messages = messagesQuery.data?.items || [];

  return (
    <AppShell
      title="WhatsApp & SMS Outreach (Phase 10+)"
      subtitle="Official WhatsApp Business API templates & India DLT SMS foundation strictly gated by opt-in and can_send"
    >
      <MockModeBanner context="WhatsApp Business API & SMS live sends fail closed with NEEDS-PROVIDER unless official Business/DLT credentials and explicit opt-in consent are recorded." />

      {feedback && <InlineAlert tone="success" message={feedback} />}
      {errorMsg && <InlineAlert tone="error" message={errorMsg} />}

      {canMutate && (
        <Card>
          <CardHeader>
            <CardTitle>Send Approved Template Message</CardTitle>
            <CardDescription>Explicit contact opt-in, approved template name, and India DLT IDs (for IN SMS) are mandatory.</CardDescription>
          </CardHeader>
          <CardContent className="space-y-3">
            <div className="grid gap-3 md:grid-cols-3">
              <Select value={contactId} onChange={(e) => setContactId(e.target.value)}>
                <option value="">Select contact...</option>
                {contacts.map((c) => (
                  <option key={c.id} value={c.id}>{c.full_name || c.email || c.id}</option>
                ))}
              </Select>
              <Select value={channel} onChange={(e) => setChannel(e.target.value as "whatsapp" | "sms")}>
                <option value="whatsapp">WhatsApp Business API</option>
                <option value="sms">SMS (DLT-Compliant)</option>
              </Select>
              <Select value={countryCode} onChange={(e) => setCountryCode(e.target.value)}>
                <option value="IN">India (IN)</option>
                <option value="US">United States (US)</option>
                <option value="GB">United Kingdom (GB)</option>
                <option value="AE">UAE (AE)</option>
              </Select>
            </div>
            <div className="grid gap-3 md:grid-cols-3">
              <Input placeholder="Approved template name" value={templateName} onChange={(e) => setTemplateName(e.target.value)} />
              <Input placeholder="DLT Template ID (mandatory for IN SMS)" value={dltTemplateId} onChange={(e) => setDltTemplateId(e.target.value)} />
              <Input placeholder="DLT 6-char Sender ID (e.g. AISALE)" value={dltSenderId} onChange={(e) => setDltSenderId(e.target.value)} />
            </div>
            <Textarea value={bodyText} onChange={(e) => setBodyText(e.target.value)} />
            <div className="flex flex-wrap gap-2">
              <Button disabled={!contactId || sendMutation.isPending} onClick={() => sendMutation.mutate(true)}>
                Execute MOCK {channel.toUpperCase()} Send
              </Button>
              <Button variant="outline" disabled={!contactId || sendMutation.isPending} onClick={() => sendMutation.mutate(false)}>
                Send Live {channel.toUpperCase()} (NEEDS-PROVIDER)
              </Button>
            </div>
          </CardContent>
        </Card>
      )}

      <Card>
        <CardHeader>
          <CardTitle>WhatsApp & SMS Dispatch Log ({messages.length})</CardTitle>
        </CardHeader>
        <CardContent>
          {messages.length === 0 ? (
            <EmptyState title="No messages yet" description="Select an opted-in contact above to test compliant template outreach." />
          ) : (
            <div className="space-y-2 text-xs">
              {messages.map((m) => (
                <div key={m.id} className="rounded border border-slate-200 bg-slate-50 p-3">
                  <div className="flex flex-wrap items-center gap-2">
                    <Badge tone="blue">{m.channel.toUpperCase()}</Badge>
                    <StatusBadge status={m.status} />
                    {m.is_mock && <Badge tone="amber">MOCK</Badge>}
                    {m.template_name && <span className="font-mono text-[11px] text-slate-600">{m.template_name}</span>}
                  </div>
                  <p className="mt-1.5 text-slate-800">{m.body_text}</p>
                </div>
              ))}
            </div>
          )}
        </CardContent>
      </Card>
    </AppShell>
  );
}
