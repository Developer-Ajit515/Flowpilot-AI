"use client";

import { useQueryClient } from "@tanstack/react-query";
import * as React from "react";
import { toast } from "sonner";

import { wsUrl } from "@/lib/api";

/** Live WebSocket connection: refreshes queries and toasts notifications. */
export function useRealtime(enabled: boolean) {
  const queryClient = useQueryClient();

  React.useEffect(() => {
    if (!enabled) return;
    const url = wsUrl();
    if (!url) return;
    let socket: WebSocket | null = null;
    let closed = false;
    let retryTimer: ReturnType<typeof setTimeout> | null = null;

    const connect = () => {
      socket = new WebSocket(url);
      socket.onmessage = (event) => {
        try {
          const payload = JSON.parse(event.data);
          if (payload.type === "notification") {
            toast(payload.data.title, { description: payload.data.body ?? undefined });
            queryClient.invalidateQueries({ queryKey: ["notifications"] });
          } else if (payload.type?.startsWith("task_")) {
            queryClient.invalidateQueries({ queryKey: ["tasks"] });
            queryClient.invalidateQueries({ queryKey: ["projects"] });
          }
        } catch {
          // ignore malformed frames
        }
      };
      socket.onclose = () => {
        if (!closed) retryTimer = setTimeout(connect, 5000);
      };
    };
    connect();
    return () => {
      closed = true;
      if (retryTimer) clearTimeout(retryTimer);
      socket?.close();
    };
  }, [enabled, queryClient]);
}
