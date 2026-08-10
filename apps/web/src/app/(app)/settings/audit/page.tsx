"use client";

import { useQuery } from "@tanstack/react-query";
import * as React from "react";

import { Card } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { EmptyState, Pagination, Table, TableSkeleton, Td, Th } from "@/components/ui/misc";
import { useMe } from "@/hooks/use-me";
import { api } from "@/lib/api";
import type { AuditLog, Page } from "@/lib/types";
import { formatDateTime } from "@/lib/utils";

export default function AuditLogPage() {
  const { activeMembership } = useMe();
  const [action, setAction] = React.useState("");
  const [page, setPage] = React.useState(1);

  const { data, isLoading } = useQuery({
    queryKey: ["audit", { action, page }],
    queryFn: () =>
      api<Page<AuditLog>>("/audit-logs", { params: { action, page, page_size: 50 } }),
    enabled: !!activeMembership,
  });

  return (
    <div>
      <div className="mb-4">
        <Input
          className="w-64"
          placeholder="Filter by action, e.g. lead. or ai_action."
          value={action}
          onChange={(event) => {
            setAction(event.target.value);
            setPage(1);
          }}
        />
      </div>
      <Card className="overflow-hidden p-0">
        {isLoading ? (
          <TableSkeleton />
        ) : (data?.items.length ?? 0) === 0 ? (
          <EmptyState title="No audit entries" />
        ) : (
          <>
            <Table>
              <thead>
                <tr>
                  <Th>When</Th>
                  <Th>Actor</Th>
                  <Th>Action</Th>
                  <Th>Resource</Th>
                  <Th>Details</Th>
                </tr>
              </thead>
              <tbody>
                {data!.items.map((log) => (
                  <tr key={log.id} className="hover:bg-muted/50">
                    <Td className="whitespace-nowrap text-xs text-muted-foreground">
                      {formatDateTime(log.created_at)}
                    </Td>
                    <Td className="max-w-40 truncate text-xs">{log.actor_label ?? "system"}</Td>
                    <Td>
                      <code className="rounded bg-muted px-1.5 py-0.5 text-[11px]">{log.action}</code>
                    </Td>
                    <Td className="text-xs text-muted-foreground">
                      {log.resource_type ?? "—"}
                    </Td>
                    <Td className="max-w-56 truncate text-[11px] text-muted-foreground">
                      {Object.keys(log.meta).length > 0 ? JSON.stringify(log.meta) : "—"}
                    </Td>
                  </tr>
                ))}
              </tbody>
            </Table>
            <Pagination page={page} pageSize={50} total={data!.total} onPageChange={setPage} />
          </>
        )}
      </Card>
    </div>
  );
}
