"use client";

import { useMutation, useQuery } from "@tanstack/react-query";
import { ArrowLeft, Download, MessageSquareQuote, Sparkles } from "lucide-react";
import Link from "next/link";
import { useParams } from "next/navigation";
import * as React from "react";
import { toast } from "sonner";

import { StatusBadge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Skeleton } from "@/components/ui/misc";
import { useMe } from "@/hooks/use-me";
import { api, ApiError, API_URL, tokenStore } from "@/lib/api";
import type { Document as Doc, RAGResponse } from "@/lib/types";
import { formatDate } from "@/lib/utils";

export default function DocumentDetailPage() {
  const { id } = useParams<{ id: string }>();
  const { can, activeMembership } = useMe();
  const [question, setQuestion] = React.useState("");
  const [answer, setAnswer] = React.useState<RAGResponse | null>(null);

  const { data: doc, isLoading } = useQuery({
    queryKey: ["documents", id],
    queryFn: () => api<Doc>(`/documents/${id}`),
    enabled: !!activeMembership,
    refetchInterval: (query) =>
      query.state.data?.status === "processing" || query.state.data?.status === "uploaded"
        ? 4000
        : false,
  });

  const ask = useMutation({
    mutationFn: () =>
      api<RAGResponse>("/ai/rag/query", {
        method: "POST",
        body: { question, document_id: id },
      }),
    onSuccess: setAnswer,
    onError: (error) =>
      toast.error(error instanceof ApiError ? error.message : "Question failed"),
  });

  const download = async () => {
    const response = await fetch(`${API_URL}/api/v1/documents/${id}/download`, {
      headers: {
        Authorization: `Bearer ${tokenStore.access}`,
        "X-Organization-Id": tokenStore.orgId ?? "",
      },
    });
    if (!response.ok) {
      toast.error("Download failed");
      return;
    }
    const blob = await response.blob();
    const url = URL.createObjectURL(blob);
    const anchor = document.createElement("a");
    anchor.href = url;
    anchor.download = doc?.filename ?? "document";
    anchor.click();
    URL.revokeObjectURL(url);
  };

  if (isLoading || !doc) return <Skeleton className="h-96" />;

  return (
    <div>
      <Link
        href="/documents"
        className="mb-4 inline-flex items-center gap-1 text-xs text-muted-foreground hover:text-foreground"
      >
        <ArrowLeft className="h-3.5 w-3.5" /> Back to documents
      </Link>
      <div className="mb-6 flex flex-wrap items-center justify-between gap-3">
        <div>
          <div className="flex items-center gap-2">
            <h1 className="text-xl font-semibold tracking-tight">{doc.title}</h1>
            <StatusBadge status={doc.status} />
          </div>
          <p className="mt-1 text-sm text-muted-foreground">
            {doc.filename} · uploaded {formatDate(doc.created_at)} ·{" "}
            {doc.chunk_count > 0 ? `${doc.chunk_count} chunks indexed` : "not indexed yet"}
          </p>
          {doc.error && <p className="mt-1 text-xs text-destructive">Processing error: {doc.error}</p>}
        </div>
        <Button variant="outline" onClick={download}>
          <Download className="h-4 w-4" /> Download
        </Button>
      </div>

      {can("ai:use") && (
        <Card>
          <CardHeader>
            <CardTitle className="flex items-center gap-2">
              <Sparkles className="h-4 w-4 text-primary" /> Ask this document
            </CardTitle>
            <CardDescription>
              Answers are grounded in retrieved passages and cited. If the document doesn&apos;t
              contain the answer, FlowPilot says so.
            </CardDescription>
          </CardHeader>
          <CardContent>
            <form
              className="flex gap-2"
              onSubmit={(event) => {
                event.preventDefault();
                if (question.trim() && doc.status === "ready") ask.mutate();
              }}
            >
              <Input
                placeholder='e.g. "What are the payment terms?"'
                value={question}
                onChange={(event) => setQuestion(event.target.value)}
                disabled={doc.status !== "ready"}
              />
              <Button type="submit" loading={ask.isPending} disabled={doc.status !== "ready"}>
                Ask
              </Button>
            </form>
            {doc.status !== "ready" && (
              <p className="mt-2 text-xs text-muted-foreground">
                {doc.status === "failed"
                  ? "Processing failed — this document can't be queried."
                  : "The document is still being processed. Questions unlock when it's ready."}
              </p>
            )}
            {answer && (
              <div className="mt-4 space-y-3">
                <div className="rounded-lg bg-muted p-4 text-sm leading-relaxed">{answer.answer}</div>
                {answer.citations.length > 0 && (
                  <div>
                    <p className="mb-1.5 flex items-center gap-1 text-xs font-medium text-muted-foreground">
                      <MessageSquareQuote className="h-3.5 w-3.5" /> Sources
                    </p>
                    <div className="space-y-2">
                      {answer.citations.map((citation, index) => (
                        <div key={citation.chunk_id} className="rounded-lg border p-3 text-xs">
                          <p className="font-medium">
                            [{index + 1}] {citation.document_title} · chunk {citation.chunk_index}{" "}
                            <span className="font-normal text-muted-foreground">
                              (similarity {citation.similarity})
                            </span>
                          </p>
                          <p className="mt-1 text-muted-foreground">{citation.snippet}…</p>
                        </div>
                      ))}
                    </div>
                  </div>
                )}
              </div>
            )}
          </CardContent>
        </Card>
      )}
    </div>
  );
}
