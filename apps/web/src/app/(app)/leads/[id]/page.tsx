"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { ArrowLeft, Sparkles } from "lucide-react";
import Link from "next/link";
import { useParams } from "next/navigation";
import * as React from "react";
import { toast } from "sonner";

import { StatusBadge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Label, Select, Textarea } from "@/components/ui/input";
import { Skeleton } from "@/components/ui/misc";
import { useMe } from "@/hooks/use-me";
import { api, ApiError } from "@/lib/api";
import type { Lead, LeadActivity, LeadScore } from "@/lib/types";
import { formatDate, formatDateTime, formatMoney, titleCase } from "@/lib/utils";

const STATUSES = ["new", "contacted", "qualified", "proposal", "negotiation", "won", "lost"];

export default function LeadDetailPage() {
  const { id } = useParams<{ id: string }>();
  const queryClient = useQueryClient();
  const { can, activeMembership } = useMe();
  const currency = activeMembership?.organization.currency ?? "USD";
  const [note, setNote] = React.useState("");

  const { data: lead, isLoading } = useQuery({
    queryKey: ["leads", id],
    queryFn: () => api<Lead>(`/leads/${id}`),
    enabled: !!activeMembership,
  });
  const { data: activities } = useQuery({
    queryKey: ["leads", id, "activities"],
    queryFn: () => api<LeadActivity[]>(`/leads/${id}/activities`),
    enabled: !!activeMembership,
  });

  const invalidate = () => {
    queryClient.invalidateQueries({ queryKey: ["leads", id] });
    queryClient.invalidateQueries({ queryKey: ["leads", id, "activities"] });
  };

  const statusMutation = useMutation({
    mutationFn: (status: string) => api(`/leads/${id}`, { method: "PATCH", body: { status } }),
    onSuccess: () => {
      invalidate();
      toast.success("Status updated");
    },
  });
  const noteMutation = useMutation({
    mutationFn: () =>
      api(`/leads/${id}/activities`, { method: "POST", body: { kind: "note", content: note } }),
    onSuccess: () => {
      setNote("");
      invalidate();
    },
  });
  const scoreMutation = useMutation({
    mutationFn: () => api<LeadScore>(`/leads/${id}/score`, { method: "POST" }),
    onSuccess: () => {
      invalidate();
      toast.success("Lead scored");
    },
    onError: (error) =>
      toast.error(error instanceof ApiError ? error.message : "Scoring failed"),
  });

  if (isLoading || !lead) {
    return <Skeleton className="h-96" />;
  }

  const score = lead.latest_score;

  return (
    <div>
      <Link
        href="/leads"
        className="mb-4 inline-flex items-center gap-1 text-xs text-muted-foreground hover:text-foreground"
      >
        <ArrowLeft className="h-3.5 w-3.5" /> Back to leads
      </Link>
      <div className="mb-6 flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-xl font-semibold tracking-tight">{lead.name}</h1>
          <p className="text-sm text-muted-foreground">
            {lead.company ?? "No company"} · {lead.email ?? "no email"}
          </p>
        </div>
        <div className="flex items-center gap-2">
          <StatusBadge status={lead.status} />
          {can("leads:write") && (
            <Select
              className="w-40"
              value={lead.status}
              onChange={(event) => statusMutation.mutate(event.target.value)}
            >
              {STATUSES.map((s) => (
                <option key={s} value={s}>
                  {titleCase(s)}
                </option>
              ))}
            </Select>
          )}
        </div>
      </div>

      <div className="grid gap-4 lg:grid-cols-3">
        <div className="space-y-4 lg:col-span-2">
          <Card>
            <CardHeader>
              <CardTitle>Details</CardTitle>
            </CardHeader>
            <CardContent className="grid grid-cols-2 gap-4 text-sm md:grid-cols-3">
              {[
                ["Budget", formatMoney(lead.budget, currency)],
                ["Company size", lead.company_size ? String(lead.company_size) : "—"],
                ["Source", lead.source ? titleCase(lead.source) : "—"],
                ["Priority", titleCase(lead.priority)],
                ["Urgency", titleCase(lead.urgency)],
                ["Expected close", formatDate(lead.expected_close_date)],
                ["Industry", lead.industry ? titleCase(lead.industry) : "—"],
                ["Phone", lead.phone ?? "—"],
                ["Created", formatDate(lead.created_at)],
              ].map(([label, value]) => (
                <div key={label}>
                  <p className="text-xs text-muted-foreground">{label}</p>
                  <p className="mt-0.5 font-medium">{value}</p>
                </div>
              ))}
              {lead.requirements && (
                <div className="col-span-full">
                  <p className="text-xs text-muted-foreground">Requirements</p>
                  <p className="mt-0.5 whitespace-pre-wrap text-sm">{lead.requirements}</p>
                </div>
              )}
            </CardContent>
          </Card>

          <Card>
            <CardHeader>
              <CardTitle>Activity timeline</CardTitle>
            </CardHeader>
            <CardContent>
              {can("leads:write") && (
                <form
                  className="mb-4 flex gap-2"
                  onSubmit={(event) => {
                    event.preventDefault();
                    if (note.trim()) noteMutation.mutate();
                  }}
                >
                  <Textarea
                    className="min-h-[40px] flex-1"
                    rows={1}
                    placeholder="Add a note…"
                    value={note}
                    onChange={(event) => setNote(event.target.value)}
                  />
                  <Button type="submit" size="sm" loading={noteMutation.isPending}>
                    Add
                  </Button>
                </form>
              )}
              <div className="space-y-3">
                {(activities ?? []).map((activity) => (
                  <div key={activity.id} className="flex gap-3 text-sm">
                    <div className="mt-1 h-2 w-2 shrink-0 rounded-full bg-primary/50" />
                    <div className="min-w-0">
                      <p className="text-xs text-muted-foreground">
                        {titleCase(activity.kind)} · {formatDateTime(activity.created_at)}
                      </p>
                      {activity.content && <p className="mt-0.5">{activity.content}</p>}
                    </div>
                  </div>
                ))}
                {(activities ?? []).length === 0 && (
                  <p className="text-xs text-muted-foreground">No activity recorded yet.</p>
                )}
              </div>
            </CardContent>
          </Card>
        </div>

        {/* AI score panel */}
        <div className="space-y-4">
          <Card>
            <CardHeader>
              <CardTitle className="flex items-center gap-2">
                <Sparkles className="h-4 w-4 text-primary" /> AI Conversion Score
              </CardTitle>
              <CardDescription>ML prediction from your organization&apos;s deal history</CardDescription>
            </CardHeader>
            <CardContent>
              {score ? (
                <div>
                  <div className="flex items-end gap-2">
                    <span className="text-4xl font-semibold tracking-tight">{score.score}</span>
                    <span className="mb-1 text-sm text-muted-foreground">/100</span>
                    <span className="mb-1 ml-auto">
                      <StatusBadge
                        status={score.risk === "low" ? "healthy" : score.risk === "medium" ? "at_risk" : "critical"}
                      />
                    </span>
                  </div>
                  <div className="mt-3 h-2 overflow-hidden rounded-full bg-muted">
                    <div
                      className={`h-full rounded-full ${
                        score.score >= 65 ? "bg-success" : score.score >= 35 ? "bg-warning" : "bg-destructive"
                      }`}
                      style={{ width: `${score.score}%` }}
                    />
                  </div>
                  {score.explanation.summary && (
                    <p className="mt-3 text-xs leading-relaxed text-muted-foreground">
                      {score.explanation.summary}
                    </p>
                  )}
                  {(score.explanation.top_positive_factors?.length ?? 0) > 0 && (
                    <div className="mt-3">
                      <Label>Working in your favor</Label>
                      <ul className="space-y-1 text-xs">
                        {score.explanation.top_positive_factors!.map((factor) => (
                          <li key={factor} className="text-success">
                            + {factor}
                          </li>
                        ))}
                      </ul>
                    </div>
                  )}
                  {(score.explanation.top_negative_factors?.length ?? 0) > 0 && (
                    <div className="mt-2">
                      <Label>Holding it back</Label>
                      <ul className="space-y-1 text-xs">
                        {score.explanation.top_negative_factors!.map((factor) => (
                          <li key={factor} className="text-destructive">
                            − {factor}
                          </li>
                        ))}
                      </ul>
                    </div>
                  )}
                  <p className="mt-3 text-[10px] text-muted-foreground">
                    Scored {formatDateTime(score.created_at)}
                  </p>
                </div>
              ) : (
                <p className="text-xs text-muted-foreground">
                  This lead hasn&apos;t been scored yet.
                </p>
              )}
              <Button
                className="mt-4 w-full"
                variant="outline"
                size="sm"
                loading={scoreMutation.isPending}
                onClick={() => scoreMutation.mutate()}
              >
                <Sparkles className="h-3.5 w-3.5" /> {score ? "Re-score lead" : "Score this lead"}
              </Button>
            </CardContent>
          </Card>
        </div>
      </div>
    </div>
  );
}
