"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { ArrowLeft, BadgeCheck } from "lucide-react";
import Link from "next/link";
import { useParams } from "next/navigation";
import * as React from "react";
import { toast } from "sonner";

import { StatusBadge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Dialog } from "@/components/ui/dialog";
import { Input, Label, Select } from "@/components/ui/input";
import { Skeleton, Table, Td, Th } from "@/components/ui/misc";
import { useMe } from "@/hooks/use-me";
import { api, ApiError } from "@/lib/api";
import type { Invoice } from "@/lib/types";
import { formatDate, formatDateTime, formatMoney, titleCase } from "@/lib/utils";

export default function InvoiceDetailPage() {
  const { id } = useParams<{ id: string }>();
  const queryClient = useQueryClient();
  const { can, activeMembership } = useMe();
  const [showPayment, setShowPayment] = React.useState(false);

  const { data: invoice, isLoading } = useQuery({
    queryKey: ["invoices", id],
    queryFn: () => api<Invoice>(`/invoices/${id}`),
    enabled: !!activeMembership,
  });

  const statusMutation = useMutation({
    mutationFn: (status: string) => api(`/invoices/${id}`, { method: "PATCH", body: { status } }),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["invoices"] });
      toast.success("Status updated");
    },
  });
  const paymentMutation = useMutation({
    mutationFn: (body: Record<string, unknown>) =>
      api<Invoice>(`/invoices/${id}/payments`, { method: "POST", body }),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["invoices"] });
      setShowPayment(false);
      toast.success("Payment recorded");
    },
    onError: (error) => toast.error(error instanceof ApiError ? error.message : "Failed"),
  });

  if (isLoading || !invoice) return <Skeleton className="h-96" />;

  const outstanding = invoice.total - invoice.amount_paid;

  return (
    <div>
      <Link
        href="/invoices"
        className="mb-4 inline-flex items-center gap-1 text-xs text-muted-foreground hover:text-foreground"
      >
        <ArrowLeft className="h-3.5 w-3.5" /> Back to invoices
      </Link>
      <div className="mb-6 flex flex-wrap items-center justify-between gap-3">
        <div>
          <div className="flex items-center gap-2">
            <h1 className="text-xl font-semibold tracking-tight">{invoice.number}</h1>
            <StatusBadge status={invoice.status} />
          </div>
          <p className="mt-1 text-sm text-muted-foreground">
            Issued {formatDate(invoice.issue_date)} · Due {formatDate(invoice.due_date)}
          </p>
        </div>
        <div className="flex items-center gap-2">
          {can("invoices:write") && (
            <>
              <Select
                className="w-32"
                value={invoice.status}
                onChange={(event) => statusMutation.mutate(event.target.value)}
              >
                {["draft", "sent", "paid", "overdue", "cancelled"].map((s) => (
                  <option key={s} value={s}>
                    {titleCase(s)}
                  </option>
                ))}
              </Select>
              {outstanding > 0 && (
                <Button onClick={() => setShowPayment(true)}>
                  <BadgeCheck className="h-4 w-4" /> Record payment
                </Button>
              )}
            </>
          )}
        </div>
      </div>

      <div className="grid gap-4 lg:grid-cols-3">
        <Card className="lg:col-span-2">
          <CardHeader>
            <CardTitle>Line items</CardTitle>
          </CardHeader>
          <CardContent className="p-0">
            <Table>
              <thead>
                <tr>
                  <Th>Description</Th>
                  <Th className="text-right">Qty</Th>
                  <Th className="text-right">Unit price</Th>
                  <Th className="text-right">Amount</Th>
                </tr>
              </thead>
              <tbody>
                {invoice.items.map((item) => (
                  <tr key={item.id}>
                    <Td>{item.description}</Td>
                    <Td className="text-right">{item.quantity}</Td>
                    <Td className="text-right">{formatMoney(item.unit_price, invoice.currency)}</Td>
                    <Td className="text-right font-medium">
                      {formatMoney(item.amount, invoice.currency)}
                    </Td>
                  </tr>
                ))}
              </tbody>
            </Table>
            <div className="space-y-1 border-t p-4 text-sm">
              <div className="flex justify-between text-muted-foreground">
                <span>Subtotal</span>
                <span>{formatMoney(invoice.subtotal, invoice.currency)}</span>
              </div>
              <div className="flex justify-between text-muted-foreground">
                <span>Tax ({invoice.tax_rate}%)</span>
                <span>{formatMoney(invoice.total - invoice.subtotal, invoice.currency)}</span>
              </div>
              <div className="flex justify-between font-semibold">
                <span>Total</span>
                <span>{formatMoney(invoice.total, invoice.currency)}</span>
              </div>
              <div className="flex justify-between text-success">
                <span>Paid</span>
                <span>{formatMoney(invoice.amount_paid, invoice.currency)}</span>
              </div>
              {outstanding > 0 && (
                <div className="flex justify-between font-semibold text-destructive">
                  <span>Outstanding</span>
                  <span>{formatMoney(outstanding, invoice.currency)}</span>
                </div>
              )}
            </div>
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <CardTitle>Payments</CardTitle>
          </CardHeader>
          <CardContent className="space-y-2">
            {invoice.payments.map((payment) => (
              <div key={payment.id} className="rounded-lg border p-2.5 text-xs">
                <div className="flex justify-between font-medium">
                  <span>{formatMoney(payment.amount, invoice.currency)}</span>
                  <span className="text-muted-foreground">{formatDateTime(payment.paid_at)}</span>
                </div>
                <p className="mt-0.5 text-muted-foreground">
                  {payment.method ? titleCase(payment.method) : "—"}
                  {payment.reference ? ` · ${payment.reference}` : ""}
                </p>
              </div>
            ))}
            {invoice.payments.length === 0 && (
              <p className="text-xs text-muted-foreground">No payments recorded yet.</p>
            )}
            {invoice.notes && (
              <div className="mt-3 rounded-lg bg-muted p-3 text-xs text-muted-foreground">
                {invoice.notes}
              </div>
            )}
          </CardContent>
        </Card>
      </div>

      <Dialog open={showPayment} onClose={() => setShowPayment(false)} title="Record payment">
        <form
          onSubmit={(event) => {
            event.preventDefault();
            const form = new FormData(event.currentTarget);
            paymentMutation.mutate({
              amount: Number(form.get("amount")),
              method: form.get("method") || undefined,
              reference: form.get("reference") || undefined,
            });
          }}
          className="space-y-3"
        >
          <div>
            <Label>Amount *</Label>
            <Input name="amount" type="number" step="0.01" min="0.01" defaultValue={outstanding.toFixed(2)} required />
          </div>
          <div className="grid grid-cols-2 gap-3">
            <div>
              <Label>Method</Label>
              <Select name="method" defaultValue="bank_transfer">
                {["bank_transfer", "card", "upi", "cash", "other"].map((m) => (
                  <option key={m} value={m}>
                    {titleCase(m)}
                  </option>
                ))}
              </Select>
            </div>
            <div>
              <Label>Reference</Label>
              <Input name="reference" placeholder="TXN123456" />
            </div>
          </div>
          <div className="flex justify-end gap-2 pt-1">
            <Button type="button" variant="ghost" onClick={() => setShowPayment(false)}>
              Cancel
            </Button>
            <Button type="submit" loading={paymentMutation.isPending}>
              Record payment
            </Button>
          </div>
        </form>
      </Dialog>
    </div>
  );
}
