"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Plus } from "lucide-react";
import { useSearchParams } from "next/navigation";
import * as React from "react";
import { toast } from "sonner";

import { StatusBadge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { Dialog } from "@/components/ui/dialog";
import { Input, Label, Select, Textarea } from "@/components/ui/input";
import { EmptyState, Pagination, PageHeader, Table, TableSkeleton, Td, Th } from "@/components/ui/misc";
import { useMe } from "@/hooks/use-me";
import { api, ApiError } from "@/lib/api";
import type { Page, Project, Task } from "@/lib/types";
import { cn, formatDate, titleCase } from "@/lib/utils";

const TASK_STATUSES = ["todo", "in_progress", "review", "done"];

export default function TasksPage() {
  const searchParams = useSearchParams();
  const queryClient = useQueryClient();
  const { can, activeMembership } = useMe();
  const [status, setStatus] = React.useState("");
  const [onlyOverdue, setOnlyOverdue] = React.useState(false);
  const [page, setPage] = React.useState(1);
  const [showCreate, setShowCreate] = React.useState(searchParams.get("new") === "1");

  const { data, isLoading } = useQuery({
    queryKey: ["tasks", { status, onlyOverdue, page }],
    queryFn: () =>
      api<Page<Task>>("/tasks", {
        params: { status, only_overdue: onlyOverdue || undefined, page, page_size: 25 },
      }),
    enabled: !!activeMembership,
  });
  const { data: projects } = useQuery({
    queryKey: ["projects", "all"],
    queryFn: () => api<Page<Project>>("/projects", { params: { page_size: 100 } }),
    enabled: !!activeMembership,
  });
  const projectName = (projectId: string | null) =>
    projects?.items.find((p) => p.id === projectId)?.name ?? "—";

  const createMutation = useMutation({
    mutationFn: (body: Record<string, unknown>) => api<Task>("/tasks", { method: "POST", body }),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["tasks"] });
      setShowCreate(false);
      toast.success("Task created");
    },
    onError: (error) => toast.error(error instanceof ApiError ? error.message : "Failed"),
  });
  const updateStatus = useMutation({
    mutationFn: ({ taskId, value }: { taskId: string; value: string }) =>
      api(`/tasks/${taskId}`, { method: "PATCH", body: { status: value } }),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ["tasks"] }),
  });

  return (
    <div>
      <PageHeader
        title="Tasks"
        description="Everything assigned across your projects"
        actions={
          can("tasks:write") && (
            <Button onClick={() => setShowCreate(true)}>
              <Plus className="h-4 w-4" /> New task
            </Button>
          )
        }
      />
      <div className="mb-4 flex flex-wrap items-center gap-3">
        <Select
          className="w-40"
          value={status}
          onChange={(event) => {
            setStatus(event.target.value);
            setPage(1);
          }}
        >
          <option value="">All statuses</option>
          {TASK_STATUSES.map((s) => (
            <option key={s} value={s}>
              {titleCase(s)}
            </option>
          ))}
        </Select>
        <label className="flex items-center gap-2 text-xs text-muted-foreground">
          <input
            type="checkbox"
            checked={onlyOverdue}
            onChange={(event) => {
              setOnlyOverdue(event.target.checked);
              setPage(1);
            }}
            className="h-3.5 w-3.5 accent-[var(--primary)]"
          />
          Only overdue
        </label>
      </div>

      <Card className="overflow-hidden p-0">
        {isLoading ? (
          <TableSkeleton />
        ) : (data?.items.length ?? 0) === 0 ? (
          <EmptyState title="No tasks found" description="Adjust filters or create a task." />
        ) : (
          <>
            <Table>
              <thead>
                <tr>
                  <Th>Task</Th>
                  <Th>Project</Th>
                  <Th>Priority</Th>
                  <Th>Due</Th>
                  <Th>Status</Th>
                </tr>
              </thead>
              <tbody>
                {data!.items.map((task) => {
                  const overdue =
                    task.due_date && new Date(task.due_date) < new Date() && task.status !== "done";
                  return (
                    <tr key={task.id} className="hover:bg-muted/50">
                      <Td>
                        <span className="font-medium">{task.title}</span>
                        {task.created_by_ai && (
                          <span className="ml-1.5 rounded bg-primary/10 px-1 text-[9px] text-primary">
                            AI
                          </span>
                        )}
                        {task.is_blocked && (
                          <span className="ml-1.5 rounded bg-warning/10 px-1 text-[9px] text-warning">
                            blocked
                          </span>
                        )}
                      </Td>
                      <Td className="text-xs text-muted-foreground">{projectName(task.project_id)}</Td>
                      <Td>
                        <StatusBadge status={task.priority} />
                      </Td>
                      <Td className={cn("text-xs", overdue ? "font-medium text-destructive" : "text-muted-foreground")}>
                        {formatDate(task.due_date)}
                      </Td>
                      <Td>
                        {can("tasks:write") ? (
                          <Select
                            className="h-7 w-32 text-xs"
                            value={task.status}
                            onChange={(event) =>
                              updateStatus.mutate({ taskId: task.id, value: event.target.value })
                            }
                          >
                            {TASK_STATUSES.map((s) => (
                              <option key={s} value={s}>
                                {titleCase(s)}
                              </option>
                            ))}
                          </Select>
                        ) : (
                          <StatusBadge status={task.status} />
                        )}
                      </Td>
                    </tr>
                  );
                })}
              </tbody>
            </Table>
            <Pagination page={page} pageSize={25} total={data!.total} onPageChange={setPage} />
          </>
        )}
      </Card>

      <Dialog open={showCreate} onClose={() => setShowCreate(false)} title="New task">
        <form
          onSubmit={(event) => {
            event.preventDefault();
            const form = new FormData(event.currentTarget);
            const body = Object.fromEntries([...form.entries()].filter(([, v]) => v !== ""));
            createMutation.mutate(body);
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
              <Label>Project</Label>
              <Select name="project_id" defaultValue="">
                <option value="">No project</option>
                {(projects?.items ?? []).map((project) => (
                  <option key={project.id} value={project.id}>
                    {project.name}
                  </option>
                ))}
              </Select>
            </div>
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
            <Button type="button" variant="ghost" onClick={() => setShowCreate(false)}>
              Cancel
            </Button>
            <Button type="submit" loading={createMutation.isPending}>
              Create task
            </Button>
          </div>
        </form>
      </Dialog>
    </div>
  );
}
