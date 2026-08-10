"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { ArrowLeft, HeartPulse } from "lucide-react";
import Link from "next/link";
import { useParams } from "next/navigation";
import * as React from "react";

import { StatusBadge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Textarea } from "@/components/ui/input";
import { Skeleton, Table, Td, Th } from "@/components/ui/misc";
import { useMe } from "@/hooks/use-me";
import { api } from "@/lib/api";
import type {
  Client,
  ClientHealth,
  ClientNote,
  Document as Doc,
  Invoice,
  Page,
  Project,
} from "@/lib/types";
import { formatDate, formatDateTime, formatMoney } from "@/lib/utils";

export default function ClientDetailPage() {
  const { id } = useParams<{ id: string }>();
  const queryClient = useQueryClient();
  const { can, activeMembership } = useMe();
  const currency = activeMembership?.organization.currency ?? "USD";
  const [note, setNote] = React.useState("");

  const { data: client, isLoading } = useQuery({
    queryKey: ["clients", id],
    queryFn: () => api<Client>(`/clients/${id}`),
    enabled: !!activeMembership,
  });
  const { data: health } = useQuery({
    queryKey: ["clients", id, "health"],
    queryFn: () => api<ClientHealth>(`/clients/${id}/health`),
    enabled: !!activeMembership,
  });
  const { data: projects } = useQuery({
    queryKey: ["projects", { client_id: id }],
    queryFn: () => api<Page<Project>>("/projects", { params: { client_id: id, page_size: 50 } }),
    enabled: !!activeMembership,
  });
  const { data: invoices } = useQuery({
    queryKey: ["invoices", { client_id: id }],
    queryFn: () => api<Page<Invoice>>("/invoices", { params: { client_id: id, page_size: 50 } }),
    enabled: !!activeMembership && can("invoices:read"),
  });
  const { data: documents } = useQuery({
    queryKey: ["documents", { client_id: id }],
    queryFn: () => api<Page<Doc>>("/documents", { params: { client_id: id, page_size: 50 } }),
    enabled: !!activeMembership,
  });
  const { data: notes } = useQuery({
    queryKey: ["clients", id, "notes"],
    queryFn: () => api<ClientNote[]>(`/clients/${id}/notes`),
    enabled: !!activeMembership && can("clients:read"),
  });

  const noteMutation = useMutation({
    mutationFn: () => api(`/clients/${id}/notes`, { method: "POST", body: { content: note } }),
    onSuccess: () => {
      setNote("");
      queryClient.invalidateQueries({ queryKey: ["clients", id, "notes"] });
    },
  });

  if (isLoading || !client) return <Skeleton className="h-96" />;

  const healthEmoji =
    health?.status === "healthy" ? "🟢" : health?.status === "at_risk" ? "🟡" : "🔴";

  return (
    <div>
      <Link
        href="/clients"
        className="mb-4 inline-flex items-center gap-1 text-xs text-muted-foreground hover:text-foreground"
      >
        <ArrowLeft className="h-3.5 w-3.5" /> Back to clients
      </Link>
      <div className="mb-6">
        <h1 className="text-xl font-semibold tracking-tight">{client.name}</h1>
        <p className="text-sm text-muted-foreground">
          {client.email ?? "no email"} · {client.website ?? "no website"}
        </p>
      </div>

      <div className="grid gap-4 lg:grid-cols-3">
        <div className="space-y-4 lg:col-span-2">
          <Card>
            <CardHeader>
              <CardTitle>Projects</CardTitle>
            </CardHeader>
            <CardContent className="p-0">
              <Table>
                <thead>
                  <tr>
                    <Th>Name</Th>
                    <Th>Status</Th>
                    <Th>Health</Th>
                    <Th>Due</Th>
                  </tr>
                </thead>
                <tbody>
                  {(projects?.items ?? []).map((project) => (
                    <tr key={project.id} className="hover:bg-muted/50">
                      <Td>
                        <Link href={`/projects/${project.id}`} className="font-medium hover:text-primary">
                          {project.name}
                        </Link>
                      </Td>
                      <Td>
                        <StatusBadge status={project.status} />
                      </Td>
                      <Td>
                        <StatusBadge status={project.health} />
                      </Td>
                      <Td className="text-xs text-muted-foreground">{formatDate(project.due_date)}</Td>
                    </tr>
                  ))}
                </tbody>
              </Table>
              {(projects?.items.length ?? 0) === 0 && (
                <p className="p-4 text-xs text-muted-foreground">No projects for this client.</p>
              )}
            </CardContent>
          </Card>

          {can("invoices:read") && (
            <Card>
              <CardHeader>
                <CardTitle>Invoices</CardTitle>
              </CardHeader>
              <CardContent className="p-0">
                <Table>
                  <thead>
                    <tr>
                      <Th>Number</Th>
                      <Th>Status</Th>
                      <Th>Total</Th>
                      <Th>Due</Th>
                    </tr>
                  </thead>
                  <tbody>
                    {(invoices?.items ?? []).map((invoice) => (
                      <tr key={invoice.id} className="hover:bg-muted/50">
                        <Td>
                          <Link
                            href={`/invoices/${invoice.id}`}
                            className="font-medium hover:text-primary"
                          >
                            {invoice.number}
                          </Link>
                        </Td>
                        <Td>
                          <StatusBadge status={invoice.status} />
                        </Td>
                        <Td>{formatMoney(invoice.total, invoice.currency)}</Td>
                        <Td className="text-xs text-muted-foreground">{formatDate(invoice.due_date)}</Td>
                      </tr>
                    ))}
                  </tbody>
                </Table>
                {(invoices?.items.length ?? 0) === 0 && (
                  <p className="p-4 text-xs text-muted-foreground">No invoices for this client.</p>
                )}
              </CardContent>
            </Card>
          )}

          <Card>
            <CardHeader>
              <CardTitle>Documents</CardTitle>
            </CardHeader>
            <CardContent>
              {(documents?.items ?? []).map((doc) => (
                <div key={doc.id} className="flex items-center justify-between border-b py-2 last:border-0">
                  <Link href={`/documents/${doc.id}`} className="text-sm font-medium hover:text-primary">
                    {doc.title}
                  </Link>
                  <StatusBadge status={doc.status} />
                </div>
              ))}
              {(documents?.items.length ?? 0) === 0 && (
                <p className="text-xs text-muted-foreground">No documents linked to this client.</p>
              )}
            </CardContent>
          </Card>
        </div>

        <div className="space-y-4">
          <Card>
            <CardHeader>
              <CardTitle className="flex items-center gap-2">
                <HeartPulse className="h-4 w-4 text-primary" /> Client health
              </CardTitle>
              <CardDescription>Computed from invoices, projects and activity</CardDescription>
            </CardHeader>
            <CardContent>
              {health ? (
                <div>
                  <p className="text-lg font-semibold capitalize">
                    {healthEmoji} {health.status.replace("_", " ")}
                  </p>
                  <ul className="mt-3 space-y-1.5 text-xs text-muted-foreground">
                    {health.factors.map((factor) => (
                      <li key={factor}>• {factor}</li>
                    ))}
                  </ul>
                  <div className="mt-4 grid grid-cols-2 gap-2 text-xs">
                    <div className="rounded-lg bg-muted p-2">
                      <p className="text-muted-foreground">Outstanding</p>
                      <p className="font-semibold">
                        {formatMoney(health.metrics.outstanding_amount, currency)}
                      </p>
                    </div>
                    <div className="rounded-lg bg-muted p-2">
                      <p className="text-muted-foreground">Active projects</p>
                      <p className="font-semibold">{health.metrics.active_projects}</p>
                    </div>
                  </div>
                </div>
              ) : (
                <Skeleton className="h-32" />
              )}
            </CardContent>
          </Card>

          <Card>
            <CardHeader>
              <CardTitle>Contacts</CardTitle>
            </CardHeader>
            <CardContent className="space-y-2">
              {client.contacts.map((contact) => (
                <div key={contact.id} className="rounded-lg border p-2.5 text-xs">
                  <p className="font-medium">
                    {contact.name}
                    {contact.is_primary && (
                      <span className="ml-1.5 rounded bg-primary/10 px-1 text-[10px] text-primary">
                        primary
                      </span>
                    )}
                  </p>
                  <p className="text-muted-foreground">{contact.title ?? ""}</p>
                  <p className="text-muted-foreground">{contact.email ?? ""}</p>
                </div>
              ))}
              {client.contacts.length === 0 && (
                <p className="text-xs text-muted-foreground">No contacts recorded.</p>
              )}
            </CardContent>
          </Card>

          {can("clients:read") && (
            <Card>
              <CardHeader>
                <CardTitle>Notes</CardTitle>
              </CardHeader>
              <CardContent>
                {can("clients:write") && (
                  <form
                    className="mb-3 flex gap-2"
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
                    <Button size="sm" type="submit" loading={noteMutation.isPending}>
                      Add
                    </Button>
                  </form>
                )}
                <div className="space-y-2">
                  {(notes ?? []).map((item) => (
                    <div key={item.id} className="rounded-lg bg-muted p-2.5 text-xs">
                      <p>{item.content}</p>
                      <p className="mt-1 text-[10px] text-muted-foreground">
                        {formatDateTime(item.created_at)}
                      </p>
                    </div>
                  ))}
                </div>
              </CardContent>
            </Card>
          )}
        </div>
      </div>
    </div>
  );
}
