"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Plus, Trash2 } from "lucide-react";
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
import { api, ApiError } from "@/lib/api";
import type { Client, Invoice, Page } from "@/lib/types";
import { formatDate, formatMoney, titleCase } from "@/lib/utils";

const STATUSES = ["draft", "sent", "paid", "overdue", "cancelled"];

interface LineItem {
  description: string;
  quantity: number;
  unit_price: number;
}

export default function InvoicesPage() {
  const router = useRouter();
  const searchParams = useSearchParams();
  const queryClient = useQueryClient();
  const { can, activeMembership } = useMe();
  const currency = activeMembership?.organization.currency ?? "USD";
  const [status, setStatus] = React.useState("");
  const [onlyOverdue, setOnlyOverdue] = React.useState(searchParams.get("overdue") === "1");
  const [page, setPage] = React.useState(1);
  const [showCreate, setShowCreate] = React.useState(false);
  const [items, setItems] = React.useState<LineItem[]>([
    { description: "", quantity: 1, unit_price: 0 },
  ]);

  const { data, isLoading } = useQuery({
    queryKey: ["invoices", { status, onlyOverdue, page }],
    queryFn: () =>
      api<Page<Invoice>>("/invoices", {
        params: { status, only_overdue: onlyOverdue || undefined, page, page_size: 20 },
      }),
    enabled: !!activeMembership,
  });
  const { data: clients } = useQuery({
    queryKey: ["clients", "all"],
    queryFn: () => api<Page<Client>>("/clients", { params: { page_size: 100 } }),
    enabled: !!activeMembership && showCreate,
  });
  const createMutation = useMutation({
    mutationFn: (body: Record<string, unknown>) =>
      api<Invoice>("/invoices", { method: "POST", body }),
    onSuccess: (invoice) => {
      queryClient.invalidateQueries({ queryKey: ["invoices"] });
      setShowCreate(false);
      toast.success("Invoice created");
      router.push(`/invoices/${invoice.id}`);
    },
    onError: (error) => toast.error(error instanceof ApiError ? error.message : "Failed"),
  });

  const submitCreate = (event: React.FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    const validItems = items.filter((item) => item.description.trim());
    if (validItems.length === 0) {
      toast.error("Add at least one line item");
      return;
    }
    const body: Record<string, unknown> = {
      client_id: form.get("client_id") || undefined,
      currency,
      issue_date: form.get("issue_date") || undefined,
      due_date: form.get("due_date") || undefined,
      tax_rate: Number(form.get("tax_rate") || 0),
      items: validItems,
    };
    createMutation.mutate(body);
  };

  return (
    <div>
      <PageHeader
        title="Invoices"
        description="Billing, payments and overdue tracking"
        actions={
          can("invoices:write") && (
            <Button
              onClick={() => {
                setItems([{ description: "", quantity: 1, unit_price: 0 }]);
                setShowCreate(true);
              }}
            >
              <Plus className="h-4 w-4" /> New invoice
            </Button>
          )
        }
      />
      <div className="mb-4 flex flex-wrap items-center gap-3">
        <Select
          className="w-40"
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
        <label className="flex items-center gap-2 text-xs text-muted-foreground">
          <input
            type="checkbox"
            checked={onlyOverdue}
            onChange={(event) => {
              setOnlyOverdue(event.target.checked);
              setPage(1);
            }}
            className="h-3.5 w-3.5 accent-[var(--primary)]"
          />
          Only overdue
        </label>
      </div>

      <Card className="overflow-hidden p-0">
        {isLoading ? (
          <TableSkeleton />
        ) : (data?.items.length ?? 0) === 0 ? (
          <EmptyState title="No invoices" description="Create your first invoice to start billing." />
        ) : (
          <>
            <Table>
              <thead>
                <tr>
                  <Th>Number</Th>
                  <Th>Status</Th>
                  <Th>Total</Th>
                  <Th>Paid</Th>
                  <Th>Due date</Th>
                </tr>
              </thead>
              <tbody>
                {data!.items.map((invoice) => (
                  <tr
                    key={invoice.id}
                    className="cursor-pointer hover:bg-muted/50"
                    onClick={() => router.push(`/invoices/${invoice.id}`)}
                  >
                    <Td>
                      <span className="font-medium">{invoice.number}</span>
                    </Td>
                    <Td>
                      <StatusBadge status={invoice.status} />
                    </Td>
                    <Td>{formatMoney(invoice.total, invoice.currency)}</Td>
                    <Td className="text-muted-foreground">
                      {formatMoney(invoice.amount_paid, invoice.currency)}
                    </Td>
                    <Td className="text-xs text-muted-foreground">{formatDate(invoice.due_date)}</Td>
                  </tr>
                ))}
              </tbody>
            </Table>
            <Pagination page={page} pageSize={20} total={data!.total} onPageChange={setPage} />
          </>
        )}
      </Card>

      <Dialog open={showCreate} onClose={() => setShowCreate(false)} title="New invoice" className="max-w-2xl">
        <form onSubmit={submitCreate} className="space-y-3">
          <div className="grid grid-cols-2 gap-3 md:grid-cols-4">
            <div className="col-span-2">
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
              <Label>Issue date</Label>
              <Input name="issue_date" type="date" />
            </div>
            <div>
              <Label>Due date</Label>
              <Input name="due_date" type="date" />
            </div>
          </div>
          <div>
            <Label>Line items</Label>
            <div className="space-y-2">
              {items.map((item, index) => (
                <div key={index} className="flex gap-2">
                  <Input
                    placeholder="Description"
                    value={item.description}
                    onChange={(event) => {
                      const next = [...items];
                      next[index] = { ...item, description: event.target.value };
                      setItems(next);
                    }}
                  />
                  <Input
                    className="w-20"
                    type="number"
                    min="0.5"
                    step="0.5"
                    value={item.quantity}
                    onChange={(event) => {
                      const next = [...items];
                      next[index] = { ...item, quantity: Number(event.target.value) };
                      setItems(next);
                    }}
                  />
                  <Input
                    className="w-28"
                    type="number"
                    min="0"
                    placeholder="Unit price"
                    value={item.unit_price || ""}
                    onChange={(event) => {
                      const next = [...items];
                      next[index] = { ...item, unit_price: Number(event.target.value) };
                      setItems(next);
                    }}
                  />
                  <Button
                    type="button"
                    variant="ghost"
                    size="icon"
                    onClick={() => setItems(items.filter((_, i) => i !== index))}
                    disabled={items.length === 1}
                  >
                    <Trash2 className="h-4 w-4" />
                  </Button>
                </div>
              ))}
            </div>
            <Button
              type="button"
              variant="outline"
              size="sm"
              className="mt-2"
              onClick={() => setItems([...items, { description: "", quantity: 1, unit_price: 0 }])}
            >
              <Plus className="h-3.5 w-3.5" /> Add item
            </Button>
          </div>
          <div className="flex items-end justify-between">
            <div className="w-28">
              <Label>Tax rate %</Label>
              <Input name="tax_rate" type="number" min="0" max="100" defaultValue="0" />
            </div>
            <p className="text-sm text-muted-foreground">
              Subtotal:{" "}
              <span className="font-semibold text-foreground">
                {formatMoney(
                  items.reduce((sum, item) => sum + item.quantity * item.unit_price, 0),
                  currency,
                )}
              </span>
            </p>
          </div>
          <div className="flex justify-end gap-2 pt-1">
            <Button type="button" variant="ghost" onClick={() => setShowCreate(false)}>
              Cancel
            </Button>
            <Button type="submit" loading={createMutation.isPending}>
              Create invoice
            </Button>
          </div>
        </form>
      </Dialog>
    </div>
  );
}
