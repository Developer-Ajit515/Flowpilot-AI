"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { ArrowRight, Play, Plus, Workflow } from "lucide-react";
import * as React from "react";
import { toast } from "sonner";

import { StatusBadge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Dialog } from "@/components/ui/dialog";
import { Input, Label, Select } from "@/components/ui/input";
import { EmptyState } from "@/components/ui/misc";
import { useMe } from "@/hooks/use-me";
import { api, ApiError } from "@/lib/api";
import type { AutomationRule, AutomationRun } from "@/lib/types";
import { formatDateTime, titleCase } from "@/lib/utils";

const TRIGGERS = [
  { value: "lead_inactive", label: "Lead inactive for N days" },
  { value: "invoice_overdue", label: "Invoice overdue" },
  { value: "project_critical", label: "Project health critical" },
];
const ACTIONS: Record<string, { value: string; label: string }[]> = {
  lead_inactive: [{ value: "draft_followup_email", label: "Draft follow-up email (needs approval)" }],
  invoice_overdue: [{ value: "draft_payment_reminder", label: "Draft payment reminder (needs approval)" }],
  project_critical: [{ value: "notify_manager", label: "Notify managers" }],
};

export default function AutomationPage() {
  const queryClient = useQueryClient();
  const { activeMembership } = useMe();
  const [showCreate, setShowCreate] = React.useState(false);
  const [trigger, setTrigger] = React.useState("lead_inactive");

  const { data: rules } = useQuery({
    queryKey: ["automation", "rules"],
    queryFn: () => api<AutomationRule[]>("/automation/rules"),
    enabled: !!activeMembership,
  });
  const { data: runs } = useQuery({
    queryKey: ["automation", "runs"],
    queryFn: () => api<AutomationRun[]>("/automation/runs"),
    enabled: !!activeMembership,
  });

  const createRule = useMutation({
    mutationFn: (body: Record<string, unknown>) =>
      api<AutomationRule>("/automation/rules", { method: "POST", body }),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["automation"] });
      setShowCreate(false);
      toast.success("Rule created");
    },
    onError: (error) => toast.error(error instanceof ApiError ? error.message : "Failed"),
  });
  const toggleRule = useMutation({
    mutationFn: ({ ruleId, enabled }: { ruleId: string; enabled: boolean }) =>
      api(`/automation/rules/${ruleId}`, { method: "PATCH", body: { is_enabled: enabled } }),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ["automation"] }),
  });
  const runRule = useMutation({
    mutationFn: (ruleId: string) =>
      api<AutomationRun>(`/automation/rules/${ruleId}/run`, { method: "POST" }),
    onSuccess: (run) => {
      queryClient.invalidateQueries({ queryKey: ["automation"] });
      queryClient.invalidateQueries({ queryKey: ["ai", "actions"] });
      toast.success(
        run.status === "matched"
          ? `Rule matched ${run.matched_count} item(s) — check the AI Action Center`
          : "Rule ran — nothing matched",
      );
    },
    onError: (error) => toast.error(error instanceof ApiError ? error.message : "Run failed"),
  });

  return (
    <div>
      <div className="mb-6 flex items-center justify-between">
        <div>
          <h1 className="text-xl font-semibold tracking-tight">Automation</h1>
          <p className="mt-0.5 text-sm text-muted-foreground">
            Trigger → conditions → action. Drafting actions always go through the approval queue.
          </p>
        </div>
        <Button onClick={() => setShowCreate(true)}>
          <Plus className="h-4 w-4" /> New rule
        </Button>
      </div>

      <div className="grid gap-4 lg:grid-cols-3">
        <div className="space-y-3 lg:col-span-2">
          {(rules ?? []).map((rule) => (
            <Card key={rule.id}>
              <CardContent className="p-4">
                <div className="flex flex-wrap items-center justify-between gap-3">
                  <div className="min-w-0">
                    <p className="text-sm font-medium">{rule.name}</p>
                    <div className="mt-1.5 flex flex-wrap items-center gap-1.5 text-[11px] text-muted-foreground">
                      <span className="rounded-full bg-muted px-2 py-0.5">
                        {titleCase(rule.trigger)}
                      </span>
                      {Object.entries(rule.conditions).map(([key, value]) => (
                        <span key={key} className="rounded-full bg-muted px-2 py-0.5">
                          {titleCase(key)}: {String(value)}
                        </span>
                      ))}
                      <ArrowRight className="h-3 w-3" />
                      <span className="rounded-full bg-accent px-2 py-0.5 text-accent-foreground">
                        {titleCase(rule.action)}
                      </span>
                      {rule.requires_approval && (
                        <span className="rounded-full bg-warning/10 px-2 py-0.5 text-warning">
                          approval required
                        </span>
                      )}
                    </div>
                    {rule.last_run_at && (
                      <p className="mt-1.5 text-[10px] text-muted-foreground">
                        Last run {formatDateTime(rule.last_run_at)}
                      </p>
                    )}
                  </div>
                  <div className="flex items-center gap-2">
                    <Button
                      size="sm"
                      variant="outline"
                      loading={runRule.isPending}
                      onClick={() => runRule.mutate(rule.id)}
                    >
                      <Play className="h-3.5 w-3.5" /> Run now
                    </Button>
                    <label className="flex cursor-pointer items-center gap-1.5 text-xs text-muted-foreground">
                      <input
                        type="checkbox"
                        checked={rule.is_enabled}
                        onChange={(event) =>
                          toggleRule.mutate({ ruleId: rule.id, enabled: event.target.checked })
                        }
                        className="h-3.5 w-3.5 accent-[var(--primary)]"
                      />
                      Enabled
                    </label>
                  </div>
                </div>
              </CardContent>
            </Card>
          ))}
          {(rules?.length ?? 0) === 0 && (
            <EmptyState
              icon={Workflow}
              title="No automation rules"
              description="Create a rule to automate follow-ups and reminders — with human approval built in."
            />
          )}
        </div>

        <Card className="h-fit">
          <CardHeader>
            <CardTitle>Recent runs</CardTitle>
            <CardDescription>What the engine matched</CardDescription>
          </CardHeader>
          <CardContent className="space-y-2">
            {(runs ?? []).slice(0, 15).map((run) => {
              const rule = rules?.find((r) => r.id === run.rule_id);
              return (
                <div key={run.id} className="rounded-lg border p-2.5 text-xs">
                  <div className="flex items-center justify-between">
                    <span className="truncate font-medium">{rule?.name ?? "Rule"}</span>
                    <StatusBadge
                      status={run.status === "matched" ? "ready" : run.status === "error" ? "failed" : "draft"}
                    />
                  </div>
                  <p className="mt-0.5 text-[10px] text-muted-foreground">
                    {run.matched_count} matched · {formatDateTime(run.created_at)}
                  </p>
                </div>
              );
            })}
            {(runs?.length ?? 0) === 0 && (
              <p className="text-xs text-muted-foreground">No runs yet.</p>
            )}
          </CardContent>
        </Card>
      </div>

      <Dialog open={showCreate} onClose={() => setShowCreate(false)} title="New automation rule">
        <form
          onSubmit={(event) => {
            event.preventDefault();
            const form = new FormData(event.currentTarget);
            const conditions: Record<string, unknown> = {};
            if (trigger === "lead_inactive") {
              conditions.days_inactive = Number(form.get("days_inactive") || 7);
              const leadStatus = form.get("lead_status");
              if (leadStatus) conditions.lead_status = leadStatus;
            } else if (trigger === "invoice_overdue") {
              conditions.min_days_overdue = Number(form.get("min_days_overdue") || 7);
            } else if (trigger === "project_critical") {
              conditions.health_levels = [form.get("health_level") || "critical"];
            }
            createRule.mutate({
              name: form.get("name"),
              trigger,
              conditions,
              action: form.get("action"),
            });
          }}
          className="space-y-3"
        >
          <div>
            <Label>Rule name *</Label>
            <Input name="name" required placeholder="Chase overdue invoices" />
          </div>
          <div>
            <Label>Trigger</Label>
            <Select value={trigger} onChange={(event) => setTrigger(event.target.value)}>
              {TRIGGERS.map((t) => (
                <option key={t.value} value={t.value}>
                  {t.label}
                </option>
              ))}
            </Select>
          </div>
          {trigger === "lead_inactive" && (
            <div className="grid grid-cols-2 gap-3">
              <div>
                <Label>Days inactive</Label>
                <Input name="days_inactive" type="number" min="1" defaultValue="7" />
              </div>
              <div>
                <Label>Only status</Label>
                <Select name="lead_status" defaultValue="">
                  <option value="">Any open status</option>
                  {["new", "contacted", "qualified", "proposal", "negotiation"].map((s) => (
                    <option key={s} value={s}>
                      {titleCase(s)}
                    </option>
                  ))}
                </Select>
              </div>
            </div>
          )}
          {trigger === "invoice_overdue" && (
            <div>
              <Label>Minimum days overdue</Label>
              <Input name="min_days_overdue" type="number" min="1" defaultValue="7" />
            </div>
          )}
          {trigger === "project_critical" && (
            <div>
              <Label>Health level</Label>
              <Select name="health_level" defaultValue="critical">
                <option value="critical">Critical only</option>
                <option value="at_risk">At risk or worse</option>
              </Select>
            </div>
          )}
          <div>
            <Label>Action</Label>
            <Select name="action" defaultValue={ACTIONS[trigger][0].value}>
              {ACTIONS[trigger].map((action) => (
                <option key={action.value} value={action.value}>
                  {action.label}
                </option>
              ))}
            </Select>
          </div>
          <div className="flex justify-end gap-2 pt-1">
            <Button type="button" variant="ghost" onClick={() => setShowCreate(false)}>
              Cancel
            </Button>
            <Button type="submit" loading={createRule.isPending}>
              Create rule
            </Button>
          </div>
        </form>
      </Dialog>
    </div>
  );
}
