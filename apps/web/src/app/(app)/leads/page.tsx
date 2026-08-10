"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Plus, Search } from "lucide-react";
import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import * as React from "react";
import { toast } from "sonner";

import { StatusBadge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { Dialog } from "@/components/ui/dialog";
import { Input, Label, Select, Textarea } from "@/components/ui/input";
import { EmptyState, Pagination, PageHeader, Table, TableSkeleton, Td, Th } from "@/components/ui/misc";
import { useMe } from "@/hooks/use-me";
import { api, ApiError } from "@/lib/api";
import type { Lead, Page } from "@/lib/types";
import { formatMoney, timeAgo, titleCase } from "@/lib/utils";

const STATUSES = ["new", "contacted", "qualified", "proposal", "negotiation", "won", "lost"];
const SOURCES = ["referral", "website", "ads", "outbound", "event"];

function ScorePill({ lead }: { lead: Lead }) {
  if (!lead.latest_score) return <span className="text-xs text-muted-foreground">—</span>;
  const score = lead.latest_score.score;
  const color =
    score >= 65 ? "text-success" : score >= 35 ? "text-warning" : "text-destructive";
  return (
    <span className={`text-xs font-semibold ${color}`} title={lead.latest_score.explanation.summary}>
      {score}/100
    </span>
  );
}

export default function LeadsPage() {
  const searchParams = useSearchParams();
  const router = useRouter();
  const queryClient = useQueryClient();
  const { can, activeMembership } = useMe();
  const currency = activeMembership?.organization.currency ?? "USD";

  const [search, setSearch] = React.useState("");
  const [status, setStatus] = React.useState("");
  const [page, setPage] = React.useState(1);
  const [showCreate, setShowCreate] = React.useState(searchParams.get("new") === "1");

  const { data, isLoading } = useQuery({
    queryKey: ["leads", { search, status, page }],
    queryFn: () =>
      api<Page<Lead>>("/leads", {
        params: { search, status, page, page_size: 20 },
      }),
    enabled: !!activeMembership,
  });

  const createMutation = useMutation({
    mutationFn: (body: Record<string, unknown>) => api<Lead>("/leads", { method: "POST", body }),
    onSuccess: (lead) => {
      queryClient.invalidateQueries({ queryKey: ["leads"] });
      setShowCreate(false);
      toast.success("Lead created");
      router.push(`/leads/${lead.id}`);
    },
    onError: (error) => toast.error(error instanceof ApiError ? error.message : "Failed to create lead"),
  });

  const submitCreate = (event: React.FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    const body: Record<string, unknown> = Object.fromEntries(
      [...form.entries()].filter(([, value]) => value !== ""),
    );
    if (body.budget) body.budget = Number(body.budget);
    if (body.company_size) body.company_size = Number(body.company_size);
    createMutation.mutate(body);
  };

  return (
    <div>
      <PageHeader
        title="Leads"
        description="Pipeline with ML conversion scores"
        actions={
          can("leads:write") && (
            <Button onClick={() => setShowCreate(true)}>
              <Plus className="h-4 w-4" /> New lead
            </Button>
          )
        }
      />

      <div className="mb-4 flex flex-wrap gap-2">
        <div className="relative">
          <Search className="absolute left-2.5 top-2.5 h-4 w-4 text-muted-foreground" />
          <Input
            className="w-64 pl-8"
            placeholder="Search name, company, email…"
            value={search}
            onChange={(event) => {
              setSearch(event.target.value);
              setPage(1);
            }}
          />
        </div>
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
      </div>

      <Card className="overflow-hidden p-0">
        {isLoading ? (
          <TableSkeleton />
        ) : (data?.items.length ?? 0) === 0 ? (
          <EmptyState
            title="No leads found"
            description="Create your first lead or adjust the filters."
          />
        ) : (
          <>
            <Table>
              <thead>
                <tr>
                  <Th>Name</Th>
                  <Th>Company</Th>
                  <Th>Status</Th>
                  <Th>Budget</Th>
                  <Th>Source</Th>
                  <Th>AI Score</Th>
                  <Th>Last activity</Th>
                </tr>
              </thead>
              <tbody>
                {data!.items.map((lead) => (
                  <tr
                    key={lead.id}
                    className="cursor-pointer hover:bg-muted/50"
                    onClick={() => router.push(`/leads/${lead.id}`)}
                  >
                    <Td>
                      <Link
                        href={`/leads/${lead.id}`}
                        className="font-medium hover:text-primary"
                        onClick={(event) => event.stopPropagation()}
                      >
                        {lead.name}
                      </Link>
                    </Td>
                    <Td className="text-muted-foreground">{lead.company ?? "—"}</Td>
                    <Td>
                      <StatusBadge status={lead.status} />
                    </Td>
                    <Td>{formatMoney(lead.budget, currency)}</Td>
                    <Td className="text-muted-foreground">{lead.source ? titleCase(lead.source) : "—"}</Td>
                    <Td>
                      <ScorePill lead={lead} />
                    </Td>
                    <Td className="text-xs text-muted-foreground">{timeAgo(lead.last_activity_at)}</Td>
                  </tr>
                ))}
              </tbody>
            </Table>
            <Pagination page={page} pageSize={20} total={data!.total} onPageChange={setPage} />
          </>
        )}
      </Card>

      <Dialog open={showCreate} onClose={() => setShowCreate(false)} title="New lead">
        <form onSubmit={submitCreate} className="space-y-3">
          <div className="grid grid-cols-2 gap-3">
            <div>
              <Label>Name *</Label>
              <Input name="name" required placeholder="Contact name" />
            </div>
            <div>
              <Label>Company</Label>
              <Input name="company" placeholder="Company" />
            </div>
            <div>
              <Label>Email</Label>
              <Input name="email" type="email" placeholder="name@company.com" />
            </div>
            <div>
              <Label>Phone</Label>
              <Input name="phone" placeholder="+1 555 0100" />
            </div>
            <div>
              <Label>Budget</Label>
              <Input name="budget" type="number" min="0" placeholder="50000" />
            </div>
            <div>
              <Label>Company size</Label>
              <Input name="company_size" type="number" min="1" placeholder="25" />
            </div>
            <div>
              <Label>Source</Label>
              <Select name="source" defaultValue="">
                <option value="">Unknown</option>
                {SOURCES.map((s) => (
                  <option key={s} value={s}>
                    {titleCase(s)}
                  </option>
                ))}
              </Select>
            </div>
            <div>
              <Label>Status</Label>
              <Select name="status" defaultValue="new">
                {STATUSES.map((s) => (
                  <option key={s} value={s}>
                    {titleCase(s)}
                  </option>
                ))}
              </Select>
            </div>
            <div>
              <Label>Urgency</Label>
              <Select name="urgency" defaultValue="medium">
                {["low", "medium", "high"].map((u) => (
                  <option key={u} value={u}>
                    {titleCase(u)}
                  </option>
                ))}
              </Select>
            </div>
            <div>
              <Label>Expected close</Label>
              <Input name="expected_close_date" type="date" />
            </div>
          </div>
          <div>
            <Label>Requirements</Label>
            <Textarea name="requirements" placeholder="What does this lead need?" rows={3} />
          </div>
          <div className="flex justify-end gap-2 pt-1">
            <Button type="button" variant="ghost" onClick={() => setShowCreate(false)}>
              Cancel
            </Button>
            <Button type="submit" loading={createMutation.isPending}>
              Create lead
            </Button>
          </div>
        </form>
      </Dialog>
    </div>
  );
}
