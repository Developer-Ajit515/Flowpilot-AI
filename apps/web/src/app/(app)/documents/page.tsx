"use client";

import { useQuery, useQueryClient } from "@tanstack/react-query";
import { FileText, Upload } from "lucide-react";
import { useRouter, useSearchParams } from "next/navigation";
import * as React from "react";
import { toast } from "sonner";

import { StatusBadge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { Dialog } from "@/components/ui/dialog";
import { Input, Label, Select } from "@/components/ui/input";
import { EmptyState, Pagination, PageHeader, Table, TableSkeleton, Td, Th } from "@/components/ui/misc";
import { useMe } from "@/hooks/use-me";
import { api, ApiError, API_URL, tokenStore } from "@/lib/api";
import type { Client, Document as Doc, Page } from "@/lib/types";
import { formatDate } from "@/lib/utils";

function formatSize(bytes: number) {
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${Math.round(bytes / 1024)} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(1)} MB`;
}

export default function DocumentsPage() {
  const router = useRouter();
  const searchParams = useSearchParams();
  const queryClient = useQueryClient();
  const { can, activeMembership } = useMe();
  const [page, setPage] = React.useState(1);
  const [showUpload, setShowUpload] = React.useState(searchParams.get("upload") === "1");
  const [uploading, setUploading] = React.useState(false);

  const { data, isLoading } = useQuery({
    queryKey: ["documents", { page }],
    queryFn: () => api<Page<Doc>>("/documents", { params: { page, page_size: 20 } }),
    enabled: !!activeMembership,
    refetchInterval: (query) =>
      query.state.data?.items.some((doc) => doc.status === "processing" || doc.status === "uploaded")
        ? 4000
        : false,
  });
  const { data: clients } = useQuery({
    queryKey: ["clients", "all"],
    queryFn: () => api<Page<Client>>("/clients", { params: { page_size: 100 } }),
    enabled: !!activeMembership && showUpload,
  });

  const upload = async (event: React.FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    const file = form.get("file") as File | null;
    if (!file || file.size === 0) {
      toast.error("Choose a file to upload");
      return;
    }
    setUploading(true);
    try {
      const body = new FormData();
      body.set("file", file);
      const title = form.get("title") as string;
      if (title) body.set("title", title);
      const clientId = form.get("client_id") as string;
      if (clientId) body.set("client_id", clientId);
      const response = await fetch(`${API_URL}/api/v1/documents/upload`, {
        method: "POST",
        headers: {
          Authorization: `Bearer ${tokenStore.access}`,
          "X-Organization-Id": tokenStore.orgId ?? "",
        },
        body,
      });
      if (!response.ok) {
        const data = await response.json().catch(() => null);
        throw new ApiError(response.status, "UPLOAD_FAILED", data?.error?.message ?? "Upload failed");
      }
      toast.success("Document uploaded — processing started");
      setShowUpload(false);
      queryClient.invalidateQueries({ queryKey: ["documents"] });
    } catch (error) {
      toast.error(error instanceof ApiError ? error.message : "Upload failed");
    } finally {
      setUploading(false);
    }
  };

  return (
    <div>
      <PageHeader
        title="Documents"
        description="Contracts and files, indexed for AI retrieval"
        actions={
          can("documents:write") && (
            <Button onClick={() => setShowUpload(true)}>
              <Upload className="h-4 w-4" /> Upload
            </Button>
          )
        }
      />
      <Card className="overflow-hidden p-0">
        {isLoading ? (
          <TableSkeleton />
        ) : (data?.items.length ?? 0) === 0 ? (
          <EmptyState
            icon={FileText}
            title="No documents"
            description="Upload PDF, DOCX, TXT or CSV files. They are chunked and embedded for the AI assistant."
          />
        ) : (
          <>
            <Table>
              <thead>
                <tr>
                  <Th>Title</Th>
                  <Th>Size</Th>
                  <Th>Chunks</Th>
                  <Th>Status</Th>
                  <Th>Uploaded</Th>
                </tr>
              </thead>
              <tbody>
                {data!.items.map((doc) => (
                  <tr
                    key={doc.id}
                    className="cursor-pointer hover:bg-muted/50"
                    onClick={() => router.push(`/documents/${doc.id}`)}
                  >
                    <Td>
                      <span className="flex items-center gap-2 font-medium">
                        <FileText className="h-4 w-4 text-muted-foreground" /> {doc.title}
                      </span>
                    </Td>
                    <Td className="text-xs text-muted-foreground">{formatSize(doc.size_bytes)}</Td>
                    <Td className="text-xs text-muted-foreground">{doc.chunk_count || "—"}</Td>
                    <Td>
                      <StatusBadge status={doc.status} />
                    </Td>
                    <Td className="text-xs text-muted-foreground">{formatDate(doc.created_at)}</Td>
                  </tr>
                ))}
              </tbody>
            </Table>
            <Pagination page={page} pageSize={20} total={data!.total} onPageChange={setPage} />
          </>
        )}
      </Card>

      <Dialog open={showUpload} onClose={() => setShowUpload(false)} title="Upload document">
        <form onSubmit={upload} className="space-y-3">
          <div>
            <Label>File * (PDF, DOCX, TXT, CSV — max 25 MB)</Label>
            <Input name="file" type="file" accept=".pdf,.docx,.txt,.csv" required />
          </div>
          <div>
            <Label>Title</Label>
            <Input name="title" placeholder="Defaults to the file name" />
          </div>
          <div>
            <Label>Link to client</Label>
            <Select name="client_id" defaultValue="">
              <option value="">No client</option>
              {(clients?.items ?? []).map((client) => (
                <option key={client.id} value={client.id}>
                  {client.name}
                </option>
              ))}
            </Select>
          </div>
          <div className="flex justify-end gap-2 pt-1">
            <Button type="button" variant="ghost" onClick={() => setShowUpload(false)}>
              Cancel
            </Button>
            <Button type="submit" loading={uploading}>
              Upload
            </Button>
          </div>
        </form>
      </Dialog>
    </div>
  );
}
