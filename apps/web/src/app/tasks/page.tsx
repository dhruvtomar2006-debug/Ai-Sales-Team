"use client";

import React, { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { apiFetch, formatApiError } from "@/lib/api";
import { useAuth } from "@/lib/auth";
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

interface TaskItem {
  id: string;
  lead_id?: string | null;
  title: string;
  description?: string | null;
  assignee_type?: string;
  priority: string;
  status: string;
  due_at?: string | null;
  created_at?: string | null;
}

export default function TasksPage() {
  const { user } = useAuth();
  const qc = useQueryClient();
  const canMutate = user?.role !== "viewer";

  const [title, setTitle] = useState("");
  const [description, setDescription] = useState("");
  const [priority, setPriority] = useState("medium");
  const [dueAt, setDueAt] = useState("");
  const [feedback, setFeedback] = useState<string | null>(null);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  const tasksQuery = useQuery({
    queryKey: ["workspace-tasks"],
    queryFn: () => apiFetch<{ items: TaskItem[] }>("/api/v1/workspace/tasks"),
  });

  const createMutation = useMutation({
    mutationFn: () =>
      apiFetch<TaskItem>("/api/v1/tasks", {
        method: "POST",
        body: JSON.stringify({
          title: title.trim(),
          description: description.trim() || null,
          priority,
          due_at: dueAt ? new Date(dueAt).toISOString() : null,
        }),
      }),
    onSuccess: async (res) => {
      setErrorMsg(null);
      setFeedback(`Created task "${res.title}".`);
      setTitle("");
      setDescription("");
      await qc.invalidateQueries({ queryKey: ["workspace-tasks"] });
    },
    onError: (err) => setErrorMsg(formatApiError(err, "Failed to create task.")),
  });

  const statusMutation = useMutation({
    mutationFn: ({ id, status }: { id: string; status: string }) =>
      apiFetch<TaskItem>(`/api/v1/tasks/${id}`, {
        method: "PATCH",
        body: JSON.stringify({ status }),
      }),
    onSuccess: async () => {
      setErrorMsg(null);
      await qc.invalidateQueries({ queryKey: ["workspace-tasks"] });
    },
    onError: (err) => setErrorMsg(formatApiError(err, "Failed to update task status.")),
  });

  const escalateMutation = useMutation({
    mutationFn: () =>
      apiFetch<{ escalated_count: number }>("/api/v1/tasks/escalate-overdue", {
        method: "POST",
      }),
    onSuccess: async (res) => {
      setErrorMsg(null);
      setFeedback(`Overdue scan complete: ${res.escalated_count} task(s) escalated.`);
      await qc.invalidateQueries({ queryKey: ["workspace-tasks"] });
    },
    onError: (err) => setErrorMsg(formatApiError(err, "Failed to escalate overdue tasks.")),
  });

  const tasks = tasksQuery.data?.items || [];

  return (
    <AppShell
      title="Tasks & Activities (Phase 7)"
      subtitle="Agent #45 Task Management — track sales tasks, deadlines, and automated overdue escalations"
    >
      {feedback && <InlineAlert tone="success" message={feedback} />}
      {errorMsg && <InlineAlert tone="error" message={errorMsg} />}

      {canMutate && (
        <Card>
          <CardHeader>
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div>
                <CardTitle>Create Sales Task</CardTitle>
                <CardDescription>Assign follow-ups, call prep, or customer handover actions cleanly.</CardDescription>
              </div>
              <Button size="sm" variant="outline" disabled={escalateMutation.isPending} onClick={() => escalateMutation.mutate()}>
                {escalateMutation.isPending ? "Scanning..." : "Scan & Escalate Overdue"}
              </Button>
            </div>
          </CardHeader>
          <CardContent className="space-y-3">
            <div className="grid gap-3 md:grid-cols-4">
              <div className="md:col-span-2">
                <Input placeholder="Task title (e.g. Send tailored security deck)" value={title} onChange={(e) => setTitle(e.target.value)} />
              </div>
              <Select value={priority} onChange={(e) => setPriority(e.target.value)}>
                <option value="low">Low priority</option>
                <option value="medium">Medium priority</option>
                <option value="high">High priority</option>
                <option value="urgent">Urgent</option>
              </Select>
              <Input type="datetime-local" value={dueAt} onChange={(e) => setDueAt(e.target.value)} />
            </div>
            <Textarea placeholder="Task notes or checklist..." value={description} onChange={(e) => setDescription(e.target.value)} />
            <Button disabled={title.trim().length < 2 || createMutation.isPending} onClick={() => createMutation.mutate()}>
              {createMutation.isPending ? "Saving..." : "Create Task"}
            </Button>
          </CardContent>
        </Card>
      )}

      <Card>
        <CardHeader>
          <CardTitle>Sales Task Queue ({tasks.length})</CardTitle>
        </CardHeader>
        <CardContent>
          {tasksQuery.isLoading ? (
            <p className="text-sm text-slate-500">Loading tasks...</p>
          ) : tasks.length === 0 ? (
            <EmptyState title="No tasks queued" description="Create a sales task above or close a Won deal to trigger Customer Handover tasks." />
          ) : (
            <div className="space-y-3">
              {tasks.map((t) => (
                <div key={t.id} className="flex flex-wrap items-center justify-between gap-3 rounded-md border border-slate-200 bg-slate-50 p-3 text-xs">
                  <div className="space-y-1">
                    <div className="flex flex-wrap items-center gap-2">
                      <span className="text-sm font-semibold text-slate-900">{t.title}</span>
                      <Badge tone={t.priority === "urgent" || t.priority === "high" ? "amber" : "slate"}>{t.priority}</Badge>
                      <StatusBadge status={t.status} />
                    </div>
                    {t.description && <p className="text-slate-600">{t.description}</p>}
                    {t.due_at && <p className="text-slate-500">Due: {new Date(t.due_at).toLocaleString()}</p>}
                  </div>
                  {canMutate && (
                    <div className="flex gap-2">
                      {t.status === "pending" && (
                        <Button size="sm" variant="outline" onClick={() => statusMutation.mutate({ id: t.id, status: "in_progress" })}>
                          Start
                        </Button>
                      )}
                      {t.status !== "completed" && (
                        <Button size="sm" onClick={() => statusMutation.mutate({ id: t.id, status: "completed" })}>
                          Mark Completed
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
