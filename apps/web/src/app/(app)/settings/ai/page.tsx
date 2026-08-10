"use client";

import { useQuery } from "@tanstack/react-query";
import { BrainCircuit, Sparkles } from "lucide-react";

import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Table, Td, Th } from "@/components/ui/misc";
import { useMe } from "@/hooks/use-me";
import { api } from "@/lib/api";
import type { AIUsageSummary, MLModelInfo } from "@/lib/types";
import { formatDateTime, titleCase } from "@/lib/utils";

export default function AISettingsPage() {
  const { activeMembership } = useMe();
  const usage = useQuery({
    queryKey: ["ai", "usage"],
    queryFn: () => api<AIUsageSummary>("/ai/usage"),
    enabled: !!activeMembership,
  });
  const model = useQuery({
    queryKey: ["ml", "model"],
    queryFn: () => api<MLModelInfo>("/ml/lead-scoring/model"),
    enabled: !!activeMembership,
  });

  return (
    <div className="max-w-3xl space-y-4">
      <Card>
        <CardHeader>
          <CardTitle className="flex items-center gap-2">
            <Sparkles className="h-4 w-4 text-primary" /> AI provider
          </CardTitle>
          <CardDescription>
            The AI layer is provider-agnostic (any OpenAI-compatible API). Configure LLM_API_KEY,
            LLM_BASE_URL and LLM_MODEL in the backend environment. Without a key, AI features
            fail explicitly — they never fabricate output.
          </CardDescription>
        </CardHeader>
      </Card>

      <Card>
        <CardHeader>
          <CardTitle className="flex items-center gap-2">
            <BrainCircuit className="h-4 w-4 text-primary" /> Lead scoring model
          </CardTitle>
          <CardDescription>
            {model.data?.active
              ? `${titleCase(model.data.algorithm ?? "")} v${model.data.version} (${model.data.scope}) · trained ${formatDateTime(model.data.trained_at ?? null)} on ${model.data.training_rows} closed leads`
              : "No trained model yet — close more leads (won/lost), then train from the API."}
          </CardDescription>
        </CardHeader>
        {model.data?.active && model.data.metrics && (
          <CardContent className="p-0">
            <Table>
              <thead>
                <tr>
                  <Th>Metric</Th>
                  <Th className="text-right">Chosen model</Th>
                  <Th className="text-right">Logistic baseline</Th>
                </tr>
              </thead>
              <tbody>
                {["accuracy", "precision", "recall", "f1", "roc_auc"].map((metric) => (
                  <tr key={metric}>
                    <Td className="font-medium">{metric.toUpperCase()}</Td>
                    <Td className="text-right">{model.data!.metrics!.chosen[metric] ?? "—"}</Td>
                    <Td className="text-right text-muted-foreground">
                      {model.data!.metrics!.baseline_logistic[metric] ?? "—"}
                    </Td>
                  </tr>
                ))}
              </tbody>
            </Table>
          </CardContent>
        )}
      </Card>

      <Card>
        <CardHeader>
          <CardTitle>AI usage (last 30 days)</CardTitle>
          <CardDescription>
            {usage.data
              ? `${usage.data.total_requests.toLocaleString()} requests · estimated cost $${usage.data.estimated_cost_usd.toFixed(2)}`
              : "Loading…"}
          </CardDescription>
        </CardHeader>
        <CardContent className="p-0">
          <Table>
            <thead>
              <tr>
                <Th>Feature</Th>
                <Th className="text-right">Requests</Th>
                <Th className="text-right">Input tokens</Th>
                <Th className="text-right">Output tokens</Th>
                <Th className="text-right">Est. cost</Th>
              </tr>
            </thead>
            <tbody>
              {(usage.data?.by_feature ?? []).map((row) => (
                <tr key={row.feature}>
                  <Td className="font-medium">{titleCase(row.feature)}</Td>
                  <Td className="text-right">{row.requests}</Td>
                  <Td className="text-right text-muted-foreground">
                    {row.input_tokens.toLocaleString()}
                  </Td>
                  <Td className="text-right text-muted-foreground">
                    {row.output_tokens.toLocaleString()}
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
  );
}
