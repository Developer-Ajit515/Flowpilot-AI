"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Bell, CheckCheck } from "lucide-react";
import Link from "next/link";
import * as React from "react";

import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { EmptyState, Pagination, PageHeader } from "@/components/ui/misc";
import { useMe } from "@/hooks/use-me";
import { api } from "@/lib/api";
import type { AppNotification, Page } from "@/lib/types";
import { cn, formatDateTime } from "@/lib/utils";

export default function NotificationsPage() {
  const queryClient = useQueryClient();
  const { activeMembership } = useMe();
  const [page, setPage] = React.useState(1);

  const { data } = useQuery({
    queryKey: ["notifications", { page }],
    queryFn: () =>
      api<Page<AppNotification>>("/notifications", { params: { page, page_size: 25 } }),
    enabled: !!activeMembership,
  });

  const markRead = useMutation({
    mutationFn: (notificationId: string) =>
      api(`/notifications/${notificationId}/read`, { method: "POST" }),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ["notifications"] }),
  });
  const markAll = useMutation({
    mutationFn: () => api("/notifications/read-all", { method: "POST" }),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ["notifications"] }),
  });

  return (
    <div className="mx-auto max-w-2xl">
      <PageHeader
        title="Notifications"
        actions={
          <Button variant="outline" size="sm" onClick={() => markAll.mutate()}>
            <CheckCheck className="h-3.5 w-3.5" /> Mark all read
          </Button>
        }
      />
      <Card className="overflow-hidden p-0">
        {(data?.items.length ?? 0) === 0 ? (
          <EmptyState icon={Bell} title="No notifications" description="You're all caught up." />
        ) : (
          <>
            <div>
              {data!.items.map((notification) => (
                <Link
                  key={notification.id}
                  href={notification.link ?? "#"}
                  onClick={() => {
                    if (!notification.read_at) markRead.mutate(notification.id);
                  }}
                  className={cn(
                    "flex gap-3 border-b px-4 py-3 last:border-0 hover:bg-muted/50",
                    !notification.read_at && "bg-accent/40",
                  )}
                >
                  <span
                    className={cn(
                      "mt-1.5 h-2 w-2 shrink-0 rounded-full",
                      notification.read_at ? "bg-transparent" : "bg-primary",
                    )}
                  />
                  <div className="min-w-0">
                    <p className="text-sm font-medium leading-snug">{notification.title}</p>
                    {notification.body && (
                      <p className="mt-0.5 text-xs text-muted-foreground">{notification.body}</p>
                    )}
                    <p className="mt-1 text-[10px] text-muted-foreground">
                      {formatDateTime(notification.created_at)}
                    </p>
                  </div>
                </Link>
              ))}
            </div>
            <Pagination page={page} pageSize={25} total={data!.total} onPageChange={setPage} />
          </>
        )}
      </Card>
    </div>
  );
}
