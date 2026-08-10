"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Check, Sparkles, Video, X } from "lucide-react";
import * as React from "react";
import { toast } from "sonner";

import { StatusBadge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input, Label, Select, Textarea } from "@/components/ui/input";
import { EmptyState } from "@/components/ui/misc";
import { useMe } from "@/hooks/use-me";
import { api, ApiError } from "@/lib/api";
import type { Meeting, MeetingTask, Page, Project } from "@/lib/types";
import { formatDateTime } from "@/lib/utils";

export default function MeetingsPage() {
  const queryClient = useQueryClient();
  const { can, activeMembership } = useMe();
  const [title, setTitle] = React.useState("");
  const [transcript, setTranscript] = React.useState("");
  const [projectId, setProjectId] = React.useState("");
  const [selected, setSelected] = React.useState<Meeting | null>(null);

  const { data: meetings } = useQuery({
    queryKey: ["meetings"],
    queryFn: () => api<Page<Meeting>>("/meetings", { params: { page_size: 20 } }),
    enabled: !!activeMembership,
  });
  const { data: projects } = useQuery({
    queryKey: ["projects", "all"],
    queryFn: () => api<Page<Project>>("/projects", { params: { page_size: 100 } }),
    enabled: !!activeMembership,
  });
  const { data: extractedTasks } = useQuery({
    queryKey: ["meetings", selected?.id, "tasks"],
    queryFn: () => api<MeetingTask[]>(`/meetings/${selected!.id}/tasks`),
    enabled: !!selected,
  });

  const analyze = useMutation({
    mutationFn: () =>
      api<Meeting>("/meetings/analyze", {
        method: "POST",
        body: {
          title,
          transcript,
          project_id: projectId || undefined,
        },
      }),
    onSuccess: (meeting) => {
      queryClient.invalidateQueries({ queryKey: ["meetings"] });
      setSelected(meeting);
      setTitle("");
      setTranscript("");
      toast.success("Meeting analyzed");
    },
    onError: (error) =>
      toast.error(error instanceof ApiError ? error.message : "Analysis failed"),
  });

  const reviewTask = useMutation({
    mutationFn: ({ taskId, decision }: { taskId: string; decision: "approve" | "reject" }) =>
      api<MeetingTask>(`/meetings/${selected!.id}/tasks/${taskId}/${decision}`, { method: "POST" }),
    onSuccess: (task) => {
      queryClient.invalidateQueries({ queryKey: ["meetings", selected?.id, "tasks"] });
      queryClient.invalidateQueries({ queryKey: ["tasks"] });
      toast.success(task.status === "approved" ? "Task created in project" : "Suggestion rejected");
    },
    onError: (error) => toast.error(error instanceof ApiError ? error.message : "Failed"),
  });

  return (
    <div>
      <div className="mb-6">
        <h1 className="text-xl font-semibold tracking-tight">Meeting Intelligence</h1>
        <p className="mt-0.5 text-sm text-muted-foreground">
          Paste a transcript — get a summary, decisions, risks and approvable tasks.
        </p>
      </div>

      <div className="grid gap-4 lg:grid-cols-2">
        <Card>
          <CardHeader>
            <CardTitle className="flex items-center gap-2">
              <Sparkles className="h-4 w-4 text-primary" /> Analyze a transcript
            </CardTitle>
          </CardHeader>
          <CardContent>
            <form
              className="space-y-3"
              onSubmit={(event) => {
                event.preventDefault();
                if (title.trim() && transcript.trim().length >= 20) analyze.mutate();
                else toast.error("Add a title and a transcript of at least 20 characters");
              }}
            >
              <div>
                <Label>Meeting title *</Label>
                <Input
                  value={title}
                  onChange={(event) => setTitle(event.target.value)}
                  placeholder="Sprint planning with client"
                />
              </div>
              <div>
                <Label>Link to project</Label>
                <Select value={projectId} onChange={(event) => setProjectId(event.target.value)}>
                  <option value="">No project</option>
                  {(projects?.items ?? []).map((project) => (
                    <option key={project.id} value={project.id}>
                      {project.name}
                    </option>
                  ))}
                </Select>
              </div>
              <div>
                <Label>Transcript *</Label>
                <Textarea
                  rows={8}
                  value={transcript}
                  onChange={(event) => setTranscript(event.target.value)}
                  placeholder="Paste the meeting transcript or detailed notes…"
                />
              </div>
              <Button type="submit" className="w-full" loading={analyze.isPending}>
                <Sparkles className="h-4 w-4" /> Analyze meeting
              </Button>
            </form>

            <div className="mt-5">
              <Label>Recent meetings</Label>
              <div className="space-y-1.5">
                {(meetings?.items ?? []).map((meeting) => (
                  <button
                    key={meeting.id}
                    onClick={() => setSelected(meeting)}
                    className={`flex w-full items-center gap-2 rounded-lg border px-3 py-2 text-left text-xs hover:bg-muted ${
                      selected?.id === meeting.id ? "border-primary/50 bg-accent" : ""
                    }`}
                  >
                    <Video className="h-3.5 w-3.5 shrink-0 text-muted-foreground" />
                    <span className="flex-1 truncate font-medium">{meeting.title}</span>
                    <span className="text-[10px] text-muted-foreground">
                      {formatDateTime(meeting.created_at)}
                    </span>
                  </button>
                ))}
                {(meetings?.items.length ?? 0) === 0 && (
                  <p className="text-xs text-muted-foreground">No analyzed meetings yet.</p>
                )}
              </div>
            </div>
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <CardTitle>{selected ? selected.title : "Analysis"}</CardTitle>
            <CardDescription>
              {selected ? `Analyzed ${formatDateTime(selected.analyzed_at)}` : "Select or analyze a meeting"}
            </CardDescription>
          </CardHeader>
          <CardContent>
            {!selected ? (
              <EmptyState icon={Video} title="No meeting selected" />
            ) : (
              <div className="space-y-4">
                <div>
                  <Label>Summary</Label>
                  <p className="text-sm leading-relaxed">{selected.analysis.summary}</p>
                </div>
                {(selected.analysis.decisions?.length ?? 0) > 0 && (
                  <div>
                    <Label>Decisions</Label>
                    <ul className="space-y-1 text-sm">
                      {selected.analysis.decisions!.map((decision) => (
                        <li key={decision}>• {decision}</li>
                      ))}
                    </ul>
                  </div>
                )}
                {(selected.analysis.risks?.length ?? 0) > 0 && (
                  <div>
                    <Label>Risks</Label>
                    <ul className="space-y-1 text-sm text-warning">
                      {selected.analysis.risks!.map((risk) => (
                        <li key={risk}>⚠ {risk}</li>
                      ))}
                    </ul>
                  </div>
                )}
                <div>
                  <Label>Extracted action items (require approval)</Label>
                  <div className="space-y-2">
                    {(extractedTasks ?? []).map((task) => (
                      <div key={task.id} className="rounded-lg border p-3">
                        <div className="flex items-start justify-between gap-2">
                          <div>
                            <p className="text-xs font-medium">{task.title}</p>
                            <p className="mt-0.5 text-[11px] text-muted-foreground">
                              {task.owner_hint ? `Owner: ${task.owner_hint} · ` : ""}
                              {task.due_date_hint ? `Due: ${task.due_date_hint} · ` : ""}
                              Priority: {task.priority}
                            </p>
                          </div>
                          <StatusBadge status={task.status} />
                        </div>
                        {task.status === "pending" && can("ai_actions:approve") && (
                          <div className="mt-2 flex gap-1.5">
                            <Button
                              size="sm"
                              className="h-7 text-xs"
                              onClick={() => reviewTask.mutate({ taskId: task.id, decision: "approve" })}
                            >
                              <Check className="h-3 w-3" /> Approve → create task
                            </Button>
                            <Button
                              size="sm"
                              variant="ghost"
                              className="h-7 text-xs"
                              onClick={() => reviewTask.mutate({ taskId: task.id, decision: "reject" })}
                            >
                              <X className="h-3 w-3" /> Reject
                            </Button>
                          </div>
                        )}
                      </div>
                    ))}
                    {(extractedTasks?.length ?? 0) === 0 && (
                      <p className="text-xs text-muted-foreground">No action items extracted.</p>
                    )}
                  </div>
                </div>
              </div>
            )}
          </CardContent>
        </Card>
      </div>
    </div>
  );
}
