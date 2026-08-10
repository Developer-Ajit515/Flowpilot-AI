"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Plus, Search } from "lucide-react";
import { useRouter } from "next/navigation";
import * as React from "react";
import { toast } from "sonner";

import { StatusBadge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { Dialog } from "@/components/ui/dialog";
import { Input, Label } from "@/components/ui/input";
import { EmptyState, Pagination, PageHeader, Table, TableSkeleton, Td, Th } from "@/components/ui/misc";
import { useMe } from "@/hooks/use-me";
import { api, ApiError } from "@/lib/api";
import type { Client, Page } from "@/lib/types";
import { titleCase } from "@/lib/utils";

export default function ClientsPage() {
  const router = useRouter();
  const queryClient = useQueryClient();
  const { can, activeMembership } = useMe();
  const [search, setSearch] = React.useState("");
  const [page, setPage] = React.useState(1);
  const [showCreate, setShowCreate] = React.useState(false);

  const { data, isLoading } = useQuery({
    queryKey: ["clients", { search, page }],
    queryFn: () => api<Page<Client>>("/clients", { params: { search, page, page_size: 20 } }),
    enabled: !!activeMembership,
  });

  const createMutation = useMutation({
    mutationFn: (body: Record<string, unknown>) => api<Client>("/clients", { method: "POST", body }),
    onSuccess: (client) => {
      queryClient.invalidateQueries({ queryKey: ["clients"] });
      setShowCreate(false);
      toast.success("Client created");
      router.push(`/clients/${client.id}`);
    },
    onError: (error) => toast.error(error instanceof ApiError ? error.message : "Failed"),
  });

  return (
    <div>
      <PageHeader
        title="Clients"
        description="Accounts, health and communication history"
        actions={
          can("clients:write") && (
            <Button onClick={() => setShowCreate(true)}>
              <Plus className="h-4 w-4" /> New client
            </Button>
          )
        }
      />
      <div className="relative mb-4 w-64">
        <Search className="absolute left-2.5 top-2.5 h-4 w-4 text-muted-foreground" />
        <Input
          className="pl-8"
          placeholder="Search clients…"
          value={search}
          onChange={(event) => {
            setSearch(event.target.value);
            setPage(1);
          }}
        />
      </div>
      <Card className="overflow-hidden p-0">
        {isLoading ? (
          <TableSkeleton />
        ) : (data?.items.length ?? 0) === 0 ? (
          <EmptyState title="No clients yet" description="Convert a lead or create a client directly." />
        ) : (
          <>
            <Table>
              <thead>
                <tr>
                  <Th>Name</Th>
                  <Th>Industry</Th>
                  <Th>Email</Th>
                  <Th>Primary contact</Th>
                  <Th>Status</Th>
                </tr>
              </thead>
              <tbody>
                {data!.items.map((client) => (
                  <tr
                    key={client.id}
                    className="cursor-pointer hover:bg-muted/50"
                    onClick={() => router.push(`/clients/${client.id}`)}
                  >
                    <Td>
                      <span className="font-medium">{client.name}</span>
                    </Td>
                    <Td className="text-muted-foreground">
                      {client.industry ? titleCase(client.industry) : "—"}
                    </Td>
                    <Td className="text-muted-foreground">{client.email ?? "—"}</Td>
                    <Td className="text-muted-foreground">
                      {client.contacts.find((c) => c.is_primary)?.name ?? "—"}
                    </Td>
                    <Td>
                      <StatusBadge status={client.status} />
                    </Td>
                  </tr>
                ))}
              </tbody>
            </Table>
            <Pagination page={page} pageSize={20} total={data!.total} onPageChange={setPage} />
          </>
        )}
      </Card>

      <Dialog open={showCreate} onClose={() => setShowCreate(false)} title="New client">
        <form
          onSubmit={(event) => {
            event.preventDefault();
            const form = new FormData(event.currentTarget);
            const body = Object.fromEntries([...form.entries()].filter(([, v]) => v !== ""));
            createMutation.mutate(body);
          }}
          className="space-y-3"
        >
          <div className="grid grid-cols-2 gap-3">
            <div>
              <Label>Name *</Label>
              <Input name="name" required />
            </div>
            <div>
              <Label>Company</Label>
              <Input name="company" />
            </div>
            <div>
              <Label>Email</Label>
              <Input name="email" type="email" />
            </div>
            <div>
              <Label>Phone</Label>
              <Input name="phone" />
            </div>
            <div>
              <Label>Website</Label>
              <Input name="website" placeholder="https://" />
            </div>
            <div>
              <Label>Industry</Label>
              <Input name="industry" />
            </div>
          </div>
          <div className="flex justify-end gap-2 pt-1">
            <Button type="button" variant="ghost" onClick={() => setShowCreate(false)}>
              Cancel
            </Button>
            <Button type="submit" loading={createMutation.isPending}>
              Create client
            </Button>
          </div>
        </form>
      </Dialog>
    </div>
  );
}
