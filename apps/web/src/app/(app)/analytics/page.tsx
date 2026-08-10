"use client";

import { useQuery } from "@tanstack/react-query";
import { Sparkles } from "lucide-react";
import {
  Bar,
  BarChart,
  CartesianGrid,
  Line,
  LineChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";

import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { ErrorState, PageHeader, Skeleton, Table, Td, Th } from "@/components/ui/misc";
import { useMe } from "@/hooks/use-me";
import { api } from "@/lib/api";
import type { AIUsageSummary, FullAnalytics, InsightsResponse } from "@/lib/types";
import { formatMoney, titleCase } from "@/lib/utils";

const tooltipStyle = {
  background: "var(--card)",
  border: "1px solid var(--border)",
  borderRadius: 8,
  fontSize: 12,
};

export default function AnalyticsPage() {
  const { activeMembership, can } = useMe();
  const currency = activeMembership?.organization.currency ?? "USD";

  const { data, isLoading, isError, refetch } = useQuery({
    queryKey: ["analytics", "full"],
    queryFn: () => api<FullAnalytics>("/analytics"),
    enabled: !!activeMembership,
  });
  const insights = useQuery({
    queryKey: ["ai", "insights"],
    queryFn: () => api<InsightsResponse>("/ai/insights"),
    enabled: !!activeMembership && can("ai:use"),
    staleTime: 5 * 60_000,
  });
  const usage = useQuery({
    queryKey: ["ai", "usage"],
    queryFn: () => api<AIUsageSummary>("/ai/usage"),
    enabled: !!activeMembership,
  });

  if (isError) return <ErrorState message="Could not load analytics" onRetry={() => refetch()} />;
  if (isLoading || !data) return <Skeleton className="h-96" />;

  const kpis = [
    ["Total revenue", formatMoney(data.total_revenue, currency)],
    ["MRR (this month)", formatMoney(data.revenue_this_month, currency)],
    [
      "Lead conversion",
      data.lead_conversion_rate !== null ? `${data.lead_conversion_rate}%` : "—",
    ],
    ["Avg. deal size", formatMoney(data.average_deal_size, currency)],
    ["Outstanding", formatMoney(data.outstanding_amount, currency)],
    [
      "Project completion",
      data.project_completion_rate !== null ? `${data.project_completion_rate}%` : "—",
    ],
  ];

  return (
    <div>
      <PageHeader title="Analytics" description="Every number is a live database aggregate" />

      <div className="grid grid-cols-2 gap-4 md:grid-cols-3 xl:grid-cols-6">
        {kpis.map(([label, value]) => (
          <Card key={label}>
            <CardContent className="p-4">
              <p className="text-[11px] text-muted-foreground">{label}</p>
              <p className="mt-1 text-lg font-semibold tracking-tight">{value}</p>
            </CardContent>
          </Card>
        ))}
      </div>

      {/* AI narration */}
      {insights.data && (
        <Card className="mt-4 border-primary/20">
          <CardHeader>
            <CardTitle className="flex items-center gap-2">
              <Sparkles className="h-4 w-4 text-primary" /> What changed and what to do
            </CardTitle>
            <CardDescription>
              {insights.data.narrated
                ? "AI narration grounded in the computed signals below"
                : "Signals computed from your data (enable AI for narration)"}
            </CardDescription>
          </CardHeader>
          <CardContent className="grid gap-3 md:grid-cols-2">
            {(insights.data.insights ?? insights.data.signals.map((signal) => ({
              headline: signal.fact,
              detail: "",
              severity: signal.severity,
              kind: signal.kind,
            }))).map((insight, index) => (
              <div key={index} className="rounded-lg border p-3">
                <p className="text-xs font-medium">{insight.headline}</p>
                {insight.detail && (
                  <p className="mt-1 text-[11px] text-muted-foreground">{insight.detail}</p>
                )}
              </div>
            ))}
          </CardContent>
        </Card>
      )}

      <div className="mt-4 grid gap-4 lg:grid-cols-2">
        <Card>
          <CardHeader>
            <CardTitle>Revenue trend</CardTitle>
          </CardHeader>
          <CardContent className="h-64">
            <ResponsiveContainer width="100%" height="100%">
              <LineChart data={data.revenue_over_time}>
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
                  contentStyle={tooltipStyle}
                  formatter={(value) => [formatMoney(Number(value), currency), "Revenue"]}
                />
                <Line
                  type="monotone"
                  dataKey="revenue"
                  stroke="var(--primary)"
                  strokeWidth={2}
                  dot={false}
                />
              </LineChart>
            </ResponsiveContainer>
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <CardTitle>Invoice status</CardTitle>
            <CardDescription>Count and value by status</CardDescription>
          </CardHeader>
          <CardContent className="h-64">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={data.invoice_status}>
                <CartesianGrid strokeDasharray="3 3" stroke="var(--border)" vertical={false} />
                <XAxis dataKey="status" tick={{ fontSize: 11 }} stroke="var(--muted-foreground)" />
                <YAxis tick={{ fontSize: 11 }} stroke="var(--muted-foreground)" />
                <Tooltip contentStyle={tooltipStyle} />
                <Bar dataKey="count" fill="var(--primary)" radius={[4, 4, 0, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <CardTitle>Team productivity (30 days)</CardTitle>
          </CardHeader>
          <CardContent className="p-0">
            <Table>
              <thead>
                <tr>
                  <Th>Member</Th>
                  <Th className="text-right">Tasks touched</Th>
                  <Th className="text-right">Completed</Th>
                </tr>
              </thead>
              <tbody>
                {data.team_productivity.map((row) => (
                  <tr key={row.name}>
                    <Td className="font-medium">{row.name}</Td>
                    <Td className="text-right">{row.tasks_touched}</Td>
                    <Td className="text-right text-success">{row.tasks_completed}</Td>
                  </tr>
                ))}
              </tbody>
            </Table>
            {data.team_productivity.length === 0 && (
              <p className="p-4 text-xs text-muted-foreground">No task activity yet.</p>
            )}
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <CardTitle>AI usage ({usage.data?.period.replaceAll("_", " ") ?? "…"})</CardTitle>
            <CardDescription>
              {usage.data
                ? `${usage.data.total_requests} requests · est. $${usage.data.estimated_cost_usd.toFixed(2)}`
                : "Loading…"}
            </CardDescription>
          </CardHeader>
          <CardContent className="p-0">
            <Table>
              <thead>
                <tr>
                  <Th>Feature</Th>
                  <Th className="text-right">Requests</Th>
                  <Th className="text-right">Tokens</Th>
                  <Th className="text-right">Est. cost</Th>
                </tr>
              </thead>
              <tbody>
                {(usage.data?.by_feature ?? []).map((row) => (
                  <tr key={row.feature}>
                    <Td className="font-medium">{titleCase(row.feature)}</Td>
                    <Td className="text-right">{row.requests}</Td>
                    <Td className="text-right text-muted-foreground">
                      {(row.input_tokens + row.output_tokens).toLocaleString()}
                    </Td>
                    <Td className="text-right">${row.cost_usd.toFixed(3)}</Td>
                  </tr>
                ))}
              </tbody>
            </Table>
            {(usage.data?.by_feature.length ?? 0) === 0 && (
              <p className="p-4 text-xs text-muted-foreground">No AI usage recorded yet.</p>
            )}
          </CardContent>
        </Card>
      </div>
    </div>
  );
}
