"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Plus } from "lucide-react";
import { useRouter, useSearchParams } from "next/navigation";
import * as React from "react";
import { toast } from "sonner";

import { StatusBadge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
import { Dialog } from "@/components/ui/dialog";
import { Input, Label, Select, Textarea } from "@/components/ui/input";
import { EmptyState, Pagination, PageHeader, Skeleton } from "@/components/ui/misc";
import { useMe } from "@/hooks/use-me";
import { api, ApiError } from "@/lib/api";
import type { Client, Page, Project } from "@/lib/types";
import { formatDate, titleCase } from "@/lib/utils";

const STATUSES = ["planning", "in_progress", "review", "completed", "on_hold"];

export default function ProjectsPage() {
  const router = useRouter();
  const searchParams = useSearchParams();
  const queryClient = useQueryClient();
  const { can, activeMembership } = useMe();
  const [status, setStatus] = React.useState("");
  const [page, setPage] = React.useState(1);
  const [showCreate, setShowCreate] = React.useState(searchParams.get("new") === "1");

  const { data, isLoading } = useQuery({
    queryKey: ["projects", { status, page }],
    queryFn: () => api<Page<Project>>("/projects", { params: { status, page, page_size: 12 } }),
    enabled: !!activeMembership,
  });
  const { data: clients } = useQuery({
    queryKey: ["clients", "all"],
    queryFn: () => api<Page<Client>>("/clients", { params: { page_size: 100 } }),
    enabled: !!activeMembership && showCreate,
  });

  const createMutation = useMutation({
    mutationFn: (body: Record<string, unknown>) => api<Project>("/projects", { method: "POST", body }),
    onSuccess: (project) => {
      queryClient.invalidateQueries({ queryKey: ["projects"] });
      setShowCreate(false);
      toast.success("Project created");
      router.push(`/projects/${project.id}`);
    },
    onError: (error) => toast.error(error instanceof ApiError ? error.message : "Failed"),
  });

  return (
    <div>
      <PageHeader
        title="Projects"
        description="Delivery status and health at a glance"
        actions={
          can("projects:write") && (
            <Button onClick={() => setShowCreate(true)}>
              <Plus className="h-4 w-4" /> New project
            </Button>
          )
        }
      />
      <div className="mb-4">
        <Select
          className="w-44"
          value={status}
          onChange={(event) => {
            setStatus(event.target.value);
            setPage(1);
          }}
        >
          <option value="">All statuses</option>
          {STATUSES.map((s) => (
            <option key={s} value={s}>
              {titleCase(s)}
            </option>
          ))}
        </Select>
      </div>

      {isLoading ? (
        <div className="grid gap-4 md:grid-cols-2 xl:grid-cols-3">
          {Array.from({ length: 6 }).map((_, i) => (
            <Skeleton key={i} className="h-40" />
          ))}
        </div>
      ) : (data?.items.length ?? 0) === 0 ? (
        <EmptyState title="No projects" description="Create a project to start tracking delivery." />
      ) : (
        <>
          <div className="grid gap-4 md:grid-cols-2 xl:grid-cols-3">
            {data!.items.map((project) => {
              const counts = project.task_counts ?? {};
              const total = Object.values(counts).reduce((a, b) => a + b, 0);
              const done = counts.done ?? 0;
              const pct = total ? Math.round((done / total) * 100) : 0;
              return (
                <Card
                  key={project.id}
                  className="cursor-pointer transition-shadow hover:shadow-md"
                  onClick={() => router.push(`/projects/${project.id}`)}
                >
                  <CardContent className="p-5">
                    <div className="flex items-start justify-between gap-2">
                      <h3 className="font-medium leading-tight">{project.name}</h3>
                      <StatusBadge status={project.health} />
                    </div>
                    <p className="mt-1 line-clamp-2 text-xs text-muted-foreground">
                      {project.description ?? "No description"}
                    </p>
                    <div className="mt-4">
                      <div className="mb-1 flex justify-between text-[11px] text-muted-foreground">
                        <span>
                          {done}/{total} tasks done
                        </span>
                        <span>{pct}%</span>
                      </div>
                      <div className="h-1.5 overflow-hidden rounded-full bg-muted">
                        <div className="h-full rounded-full bg-primary" style={{ width: `${pct}%` }} />
                      </div>
                    </div>
                    <div className="mt-3 flex items-center justify-between text-xs text-muted-foreground">
                      <StatusBadge status={project.status} />
                      <span>Due {formatDate(project.due_date)}</span>
                    </div>
                  </CardContent>
                </Card>
              );
            })}
          </div>
          <div className="mt-4">
            <Pagination page={page} pageSize={12} total={data!.total} onPageChange={setPage} />
          </div>
        </>
      )}

      <Dialog open={showCreate} onClose={() => setShowCreate(false)} title="New project">
        <form
          onSubmit={(event) => {
            event.preventDefault();
            const form = new FormData(event.currentTarget);
            const body: Record<string, unknown> = Object.fromEntries(
              [...form.entries()].filter(([, v]) => v !== ""),
            );
            if (body.budget) body.budget = Number(body.budget);
            createMutation.mutate(body);
          }}
          className="space-y-3"
        >
          <div>
            <Label>Name *</Label>
            <Input name="name" required placeholder="Website redesign" />
          </div>
          <div>
            <Label>Description</Label>
            <Textarea name="description" rows={2} />
          </div>
          <div className="grid grid-cols-2 gap-3">
            <div>
              <Label>Client</Label>
              <Select name="client_id" defaultValue="">
                <option value="">No client</option>
                {(clients?.items ?? []).map((client) => (
                  <option key={client.id} value={client.id}>
                    {client.name}
                  </option>
                ))}
              </Select>
            </div>
            <div>
              <Label>Budget</Label>
              <Input name="budget" type="number" min="0" />
            </div>
            <div>
              <Label>Start date</Label>
              <Input name="start_date" type="date" />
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
              Create project
            </Button>
          </div>
        </form>
      </Dialog>
    </div>
  );
}
