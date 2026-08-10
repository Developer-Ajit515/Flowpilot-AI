"use client";

import { useQuery } from "@tanstack/react-query";
import {
  AlertTriangle,
  ArrowDownRight,
  ArrowUpRight,
  Briefcase,
  CheckCircle2,
  Info,
  Receipt,
  Sparkles,
  Target,
  Users,
} from "lucide-react";
import Link from "next/link";
import {
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  Pie,
  PieChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";

import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { ErrorState, PageHeader, Skeleton } from "@/components/ui/misc";
import { useMe } from "@/hooks/use-me";
import { api } from "@/lib/api";
import type { FullAnalytics, InsightsResponse } from "@/lib/types";
import { formatMoney } from "@/lib/utils";

const SEVERITY_ICONS = {
  positive: CheckCircle2,
  info: Info,
  warning: AlertTriangle,
  critical: AlertTriangle,
} as const;

const SEVERITY_COLORS = {
  positive: "text-success",
  info: "text-sky-500",
  warning: "text-warning",
  critical: "text-destructive",
} as const;

const PIE_COLORS = ["#6366f1", "#22c55e", "#f59e0b", "#ef4444", "#94a3b8"];

export default function DashboardPage() {
  const { activeMembership, can } = useMe();
  const currency = activeMembership?.organization.currency ?? "USD";

  const analytics = useQuery({
    queryKey: ["analytics", "full"],
    queryFn: () => api<FullAnalytics>("/analytics"),
    enabled: !!activeMembership && can("analytics:view"),
  });
  const basic = useQuery({
    queryKey: ["analytics", "dashboard"],
    queryFn: () => api<FullAnalytics>("/analytics/dashboard"),
    enabled: !!activeMembership && !can("analytics:view"),
  });
  const insights = useQuery({
    queryKey: ["ai", "insights"],
    queryFn: () => api<InsightsResponse>("/ai/insights"),
    enabled: !!activeMembership && can("ai:use"),
    staleTime: 5 * 60_000,
  });

  const data = analytics.data ?? basic.data;
  const isLoading = analytics.isLoading || basic.isLoading;

  if (analytics.isError && basic.isError) {
    return <ErrorState message="Could not load dashboard metrics" onRetry={() => analytics.refetch()} />;
  }

  const stats = data
    ? [
        {
          label: "Revenue (this month)",
          value: formatMoney(data.revenue_this_month, currency),
          change: data.revenue_change_pct,
          icon: Receipt,
          href: "/invoices",
        },
        {
          label: "Open leads",
          value: String(data.open_leads),
          sub:
            data.lead_conversion_rate !== null
              ? `${data.lead_conversion_rate}% conversion`
              : "no closed leads yet",
          icon: Target,
          href: "/leads",
        },
        {
          label: "Active clients",
          value: String(data.active_clients),
          icon: Users,
          href: "/clients",
        },
        {
          label: "Active projects",
          value: String(data.active_projects),
          sub: `${data.overdue_tasks} overdue tasks`,
          icon: Briefcase,
          href: "/projects",
        },
      ]
    : [];

  return (
    <div>
      <PageHeader
        title="Dashboard"
        description={`Live overview for ${activeMembership?.organization.name ?? "your organization"}`}
      />

      {/* Stat cards */}
      <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
        {isLoading
          ? Array.from({ length: 4 }).map((_, i) => <Skeleton key={i} className="h-28" />)
          : stats.map((stat) => (
              <Link key={stat.label} href={stat.href}>
                <Card className="transition-shadow hover:shadow-md">
                  <CardContent className="p-5">
                    <div className="flex items-center justify-between">
                      <p className="text-xs text-muted-foreground">{stat.label}</p>
                      <stat.icon className="h-4 w-4 text-muted-foreground" />
                    </div>
                    <p className="mt-2 text-2xl font-semibold tracking-tight">{stat.value}</p>
                    {"change" in stat && stat.change !== null && stat.change !== undefined ? (
                      <p
                        className={`mt-1 flex items-center gap-1 text-xs ${
                          stat.change >= 0 ? "text-success" : "text-destructive"
                        }`}
                      >
                        {stat.change >= 0 ? (
                          <ArrowUpRight className="h-3 w-3" />
                        ) : (
                          <ArrowDownRight className="h-3 w-3" />
                        )}
                        {Math.abs(stat.change)}% vs last month
                      </p>
                    ) : (
                      stat.sub && <p className="mt-1 text-xs text-muted-foreground">{stat.sub}</p>
                    )}
                  </CardContent>
                </Card>
              </Link>
            ))}
      </div>

      {/* Alert strip */}
      {data && (data.overdue_invoices > 0 || (data.project_health?.critical ?? 0) > 0) && (
        <div className="mt-4 flex flex-wrap gap-3">
          {data.overdue_invoices > 0 && (
            <Link
              href="/invoices?overdue=1"
              className="flex items-center gap-2 rounded-lg border border-warning/40 bg-warning/10 px-3 py-2 text-xs text-warning"
            >
              <AlertTriangle className="h-3.5 w-3.5" />
              {data.overdue_invoices} overdue invoice(s) ·{" "}
              {formatMoney(data.outstanding_amount, currency)} outstanding
            </Link>
          )}
          {(data.project_health?.critical ?? 0) > 0 && (
            <Link
              href="/projects"
              className="flex items-center gap-2 rounded-lg border border-destructive/40 bg-destructive/10 px-3 py-2 text-xs text-destructive"
            >
              <AlertTriangle className="h-3.5 w-3.5" />
              {data.project_health.critical} project(s) in critical state
            </Link>
          )}
        </div>
      )}

      <div className="mt-6 grid gap-4 lg:grid-cols-3">
        {/* Revenue chart */}
        <Card className="lg:col-span-2">
          <CardHeader>
            <CardTitle>Revenue over time</CardTitle>
            <CardDescription>Payments received, by month</CardDescription>
          </CardHeader>
          <CardContent className="h-64">
            {analytics.data ? (
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={analytics.data.revenue_over_time}>
                  <CartesianGrid strokeDasharray="3 3" stroke="var(--border)" vertical={false} />
                  <XAxis dataKey="month" tick={{ fontSize: 11 }} stroke="var(--muted-foreground)" />
                  <YAxis
                    tick={{ fontSize: 11 }}
                    stroke="var(--muted-foreground)"
                    tickFormatter={(value: number) =>
                      value >= 1000 ? `${Math.round(value / 1000)}k` : String(value)
                    }
                  />
                  <Tooltip
                    contentStyle={{
                      background: "var(--card)",
                      border: "1px solid var(--border)",
                      borderRadius: 8,
                      fontSize: 12,
                    }}
                    formatter={(value) => [formatMoney(Number(value), currency), "Revenue"]}
                  />
                  <Bar dataKey="revenue" fill="var(--primary)" radius={[4, 4, 0, 0]} />
                </BarChart>
              </ResponsiveContainer>
            ) : (
              <Skeleton className="h-full" />
            )}
          </CardContent>
        </Card>

        {/* AI insights */}
        <Card>
          <CardHeader>
            <CardTitle className="flex items-center gap-2">
              <Sparkles className="h-4 w-4 text-primary" /> AI Insights
            </CardTitle>
            <CardDescription>
              {insights.data?.narrated
                ? "Narrated by AI from database facts"
                : "Signals computed from your data"}
            </CardDescription>
          </CardHeader>
          <CardContent className="space-y-3">
            {insights.isLoading && <Skeleton className="h-40" />}
            {insights.data &&
              (insights.data.insights ?? insights.data.signals.map((signal) => ({
                headline: signal.fact,
                detail: "",
                severity: signal.severity as "info",
                kind: signal.kind,
              }))).slice(0, 5).map((insight, index) => {
                const Icon = SEVERITY_ICONS[insight.severity as keyof typeof SEVERITY_ICONS] ?? Info;
                const color =
                  SEVERITY_COLORS[insight.severity as keyof typeof SEVERITY_COLORS] ?? "text-sky-500";
                return (
                  <div key={index} className="flex gap-2.5">
                    <Icon className={`mt-0.5 h-4 w-4 shrink-0 ${color}`} />
                    <div>
                      <p className="text-xs font-medium leading-snug">{insight.headline}</p>
                      {insight.detail && (
                        <p className="mt-0.5 text-[11px] text-muted-foreground">{insight.detail}</p>
                      )}
                    </div>
                  </div>
                );
              })}
            {insights.isError && (
              <p className="text-xs text-muted-foreground">
                AI insights unavailable. Check the AI configuration in Settings.
              </p>
            )}
          </CardContent>
        </Card>
      </div>

      {analytics.data && (
        <div className="mt-4 grid gap-4 md:grid-cols-2 xl:grid-cols-3">
          <Card>
            <CardHeader>
              <CardTitle>Lead funnel</CardTitle>
            </CardHeader>
            <CardContent className="h-56">
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={analytics.data.lead_funnel} layout="vertical">
                  <XAxis type="number" hide />
                  <YAxis
                    type="category"
                    dataKey="status"
                    width={80}
                    tick={{ fontSize: 11 }}
                    stroke="var(--muted-foreground)"
                  />
                  <Tooltip
                    contentStyle={{
                      background: "var(--card)",
                      border: "1px solid var(--border)",
                      borderRadius: 8,
                      fontSize: 12,
                    }}
                  />
                  <Bar dataKey="count" fill="var(--primary)" radius={[0, 4, 4, 0]} />
                </BarChart>
              </ResponsiveContainer>
            </CardContent>
          </Card>
          <Card>
            <CardHeader>
              <CardTitle>Leads by source</CardTitle>
            </CardHeader>
            <CardContent className="h-56">
              <ResponsiveContainer width="100%" height="100%">
                <PieChart>
                  <Pie
                    data={analytics.data.leads_by_source}
                    dataKey="count"
                    nameKey="source"
                    innerRadius={45}
                    outerRadius={75}
                    paddingAngle={3}
                  >
                    {analytics.data.leads_by_source.map((_, index) => (
                      <Cell key={index} fill={PIE_COLORS[index % PIE_COLORS.length]} />
                    ))}
                  </Pie>
                  <Tooltip
                    contentStyle={{
                      background: "var(--card)",
                      border: "1px solid var(--border)",
                      borderRadius: 8,
                      fontSize: 12,
                    }}
                  />
                </PieChart>
              </ResponsiveContainer>
            </CardContent>
          </Card>
          <Card>
            <CardHeader>
              <CardTitle>Project health</CardTitle>
              <CardDescription>Active projects by computed health</CardDescription>
            </CardHeader>
            <CardContent className="space-y-3">
              {(["healthy", "at_risk", "critical"] as const).map((level) => {
                const count = data?.project_health?.[level] ?? 0;
                const total = Object.values(data?.project_health ?? {}).reduce((a, b) => a + b, 0) || 1;
                const colors = {
                  healthy: "bg-success",
                  at_risk: "bg-warning",
                  critical: "bg-destructive",
                };
                return (
                  <div key={level}>
                    <div className="mb-1 flex justify-between text-xs">
                      <span className="capitalize">{level.replace("_", " ")}</span>
                      <span className="text-muted-foreground">{count}</span>
                    </div>
                    <div className="h-2 overflow-hidden rounded-full bg-muted">
                      <div
                        className={`h-full rounded-full ${colors[level]}`}
                        style={{ width: `${(count / total) * 100}%` }}
                      />
                    </div>
                  </div>
                );
              })}
            </CardContent>
          </Card>
        </div>
      )}
    </div>
  );
}
