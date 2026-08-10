"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { AlertTriangle, ArrowLeft, Plus, Sparkles } from "lucide-react";
import Link from "next/link";
import { useParams } from "next/navigation";
import * as React from "react";
import { toast } from "sonner";

import { StatusBadge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Dialog } from "@/components/ui/dialog";
import { Input, Label, Select, Textarea } from "@/components/ui/input";
import { Skeleton } from "@/components/ui/misc";
import { useMe } from "@/hooks/use-me";
import { api, ApiError } from "@/lib/api";
import type { Page, Project, Task } from "@/lib/types";
import { cn, formatDate, titleCase } from "@/lib/utils";

const TASK_COLUMNS = ["todo", "in_progress", "review", "done"] as const;

interface AIAnalysis {
  health: string;
  risk_score: number;
  risks: string[];
  recommendations: string[];
  priority_actions: string[];
}

export default function ProjectDetailPage() {
  const { id } = useParams<{ id: string }>();
  const queryClient = useQueryClient();
  const { can, activeMembership } = useMe();
  const [showTask, setShowTask] = React.useState(false);
  const [analysis, setAnalysis] = React.useState<AIAnalysis | null>(null);

  const { data: project, isLoading } = useQuery({
    queryKey: ["projects", id],
    queryFn: () => api<Project>(`/projects/${id}`),
    enabled: !!activeMembership,
  });
  const { data: tasks } = useQuery({
    queryKey: ["tasks", { project_id: id }],
    queryFn: () => api<Page<Task>>("/tasks", { params: { project_id: id, page_size: 100 } }),
    enabled: !!activeMembership,
  });

  const invalidate = () => {
    queryClient.invalidateQueries({ queryKey: ["projects", id] });
    queryClient.invalidateQueries({ queryKey: ["tasks", { project_id: id }] });
  };

  const createTask = useMutation({
    mutationFn: (body: Record<string, unknown>) =>
      api<Task>("/tasks", { method: "POST", body: { ...body, project_id: id } }),
    onSuccess: () => {
      invalidate();
      setShowTask(false);
      toast.success("Task created");
    },
    onError: (error) => toast.error(error instanceof ApiError ? error.message : "Failed"),
  });
  const moveTask = useMutation({
    mutationFn: ({ taskId, status }: { taskId: string; status: string }) =>
      api(`/tasks/${taskId}`, { method: "PATCH", body: { status } }),
    onSuccess: invalidate,
  });
  const analyze = useMutation({
    mutationFn: () => api<AIAnalysis>(`/projects/${id}/analyze`, { method: "POST" }),
    onSuccess: (result) => setAnalysis(result),
    onError: (error) =>
      toast.error(error instanceof ApiError ? error.message : "AI analysis failed"),
  });

  if (isLoading || !project) return <Skeleton className="h-96" />;

  const grouped: Record<string, Task[]> = { todo: [], in_progress: [], review: [], done: [] };
  for (const task of tasks?.items ?? []) {
    (grouped[task.status] ?? grouped.todo).push(task);
  }

  return (
    <div>
      <Link
        href="/projects"
        className="mb-4 inline-flex items-center gap-1 text-xs text-muted-foreground hover:text-foreground"
      >
        <ArrowLeft className="h-3.5 w-3.5" /> Back to projects
      </Link>
      <div className="mb-6 flex flex-wrap items-start justify-between gap-3">
        <div>
          <div className="flex items-center gap-2">
            <h1 className="text-xl font-semibold tracking-tight">{project.name}</h1>
            <StatusBadge status={project.status} />
            <StatusBadge status={project.health} />
          </div>
          <p className="mt-1 text-sm text-muted-foreground">
            {project.description ?? "No description"} · Due {formatDate(project.due_date)}
          </p>
          {(project.health_details.factors?.length ?? 0) > 0 && (
            <div className="mt-2 flex flex-wrap gap-1.5">
              {project.health_details.factors!.map((factor) => (
                <span
                  key={factor}
                  className="rounded-full bg-muted px-2 py-0.5 text-[11px] text-muted-foreground"
                >
                  {factor}
                </span>
              ))}
            </div>
          )}
        </div>
        <div className="flex gap-2">
          {can("ai:use") && (
            <Button variant="outline" loading={analyze.isPending} onClick={() => analyze.mutate()}>
              <Sparkles className="h-4 w-4" /> Analyze project
            </Button>
          )}
          {can("tasks:write") && (
            <Button onClick={() => setShowTask(true)}>
              <Plus className="h-4 w-4" /> Add task
            </Button>
          )}
        </div>
      </div>

      {analysis && (
        <Card className="mb-6 border-primary/30">
          <CardHeader>
            <CardTitle className="flex items-center gap-2">
              <Sparkles className="h-4 w-4 text-primary" /> AI Risk Analysis
            </CardTitle>
            <CardDescription>
              Health: <span className="font-semibold">{analysis.health}</span> · Risk score{" "}
              <span className="font-semibold">{analysis.risk_score}/100</span>
            </CardDescription>
          </CardHeader>
          <CardContent className="grid gap-4 md:grid-cols-3">
            <div>
              <p className="mb-1.5 flex items-center gap-1 text-xs font-medium text-destructive">
                <AlertTriangle className="h-3.5 w-3.5" /> Risks
              </p>
              <ul className="space-y-1 text-xs text-muted-foreground">
                {analysis.risks.map((risk) => (
                  <li key={risk}>• {risk}</li>
                ))}
              </ul>
            </div>
            <div>
              <p className="mb-1.5 text-xs font-medium">Recommendations</p>
              <ul className="space-y-1 text-xs text-muted-foreground">
                {analysis.recommendations.map((rec) => (
                  <li key={rec}>• {rec}</li>
                ))}
              </ul>
            </div>
            <div>
              <p className="mb-1.5 text-xs font-medium text-primary">Priority actions</p>
              <ul className="space-y-1 text-xs text-muted-foreground">
                {analysis.priority_actions.map((action) => (
                  <li key={action}>• {action}</li>
                ))}
              </ul>
            </div>
          </CardContent>
        </Card>
      )}

      {/* Kanban board */}
      <div className="grid gap-3 md:grid-cols-2 xl:grid-cols-4">
        {TASK_COLUMNS.map((column) => (
          <div key={column} className="rounded-xl bg-muted/50 p-2">
            <div className="mb-2 flex items-center justify-between px-2 pt-1">
              <span className="text-xs font-medium">{titleCase(column)}</span>
              <span className="text-[11px] text-muted-foreground">{grouped[column].length}</span>
            </div>
            <div className="space-y-2">
              {grouped[column].map((task) => (
                <div key={task.id} className="rounded-lg border bg-card p-3 shadow-sm">
                  <p className="text-xs font-medium leading-snug">
                    {task.title}
                    {task.created_by_ai && (
                      <span className="ml-1.5 rounded bg-primary/10 px-1 text-[9px] text-primary">AI</span>
                    )}
                  </p>
                  <div className="mt-2 flex items-center justify-between">
                    <StatusBadge status={task.priority} />
                    <span
                      className={cn(
                        "text-[10px] text-muted-foreground",
                        task.due_date &&
                          new Date(task.due_date) < new Date() &&
                          task.status !== "done" &&
                          "font-medium text-destructive",
                      )}
                    >
                      {formatDate(task.due_date)}
                    </span>
                  </div>
                  {task.is_blocked && (
                    <p className="mt-1.5 flex items-center gap-1 text-[10px] text-warning">
                      <AlertTriangle className="h-3 w-3" /> {task.blocked_reason ?? "Blocked"}
                    </p>
                  )}
                  {can("tasks:write") && (
                    <Select
                      className="mt-2 h-7 text-[11px]"
                      value={task.status}
                      onChange={(event) =>
                        moveTask.mutate({ taskId: task.id, status: event.target.value })
                      }
                    >
                      {TASK_COLUMNS.map((s) => (
                        <option key={s} value={s}>
                          {titleCase(s)}
                        </option>
                      ))}
                    </Select>
                  )}
                </div>
              ))}
              {grouped[column].length === 0 && (
                <p className="px-2 py-4 text-center text-[11px] text-muted-foreground">No tasks</p>
              )}
            </div>
          </div>
        ))}
      </div>

      <Dialog open={showTask} onClose={() => setShowTask(false)} title="Add task">
        <form
          onSubmit={(event) => {
            event.preventDefault();
            const form = new FormData(event.currentTarget);
            const body = Object.fromEntries([...form.entries()].filter(([, v]) => v !== ""));
            createTask.mutate(body);
          }}
          className="space-y-3"
        >
          <div>
            <Label>Title *</Label>
            <Input name="title" required />
          </div>
          <div>
            <Label>Description</Label>
            <Textarea name="description" rows={2} />
          </div>
          <div className="grid grid-cols-2 gap-3">
            <div>
              <Label>Priority</Label>
              <Select name="priority" defaultValue="medium">
                {["low", "medium", "high"].map((p) => (
                  <option key={p} value={p}>
                    {titleCase(p)}
                  </option>
                ))}
              </Select>
            </div>
            <div>
              <Label>Due date</Label>
              <Input name="due_date" type="date" />
            </div>
          </div>
          <div className="flex justify-end gap-2 pt-1">
            <Button type="button" variant="ghost" onClick={() => setShowTask(false)}>
              Cancel
            </Button>
            <Button type="submit" loading={createTask.isPending}>
              Add task
            </Button>
          </div>
        </form>
      </Dialog>
    </div>
  );
}
