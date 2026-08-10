import * as React from "react";

import { cn, titleCase } from "@/lib/utils";

const STATUS_STYLES: Record<string, string> = {
  // leads
  new: "bg-sky-500/15 text-sky-600 dark:text-sky-400",
  contacted: "bg-indigo-500/15 text-indigo-600 dark:text-indigo-400",
  qualified: "bg-violet-500/15 text-violet-600 dark:text-violet-400",
  proposal: "bg-amber-500/15 text-amber-600 dark:text-amber-400",
  negotiation: "bg-orange-500/15 text-orange-600 dark:text-orange-400",
  won: "bg-emerald-500/15 text-emerald-600 dark:text-emerald-400",
  lost: "bg-zinc-500/15 text-zinc-500",
  // generic states
  active: "bg-emerald-500/15 text-emerald-600 dark:text-emerald-400",
  inactive: "bg-zinc-500/15 text-zinc-500",
  planning: "bg-sky-500/15 text-sky-600 dark:text-sky-400",
  in_progress: "bg-indigo-500/15 text-indigo-600 dark:text-indigo-400",
  review: "bg-amber-500/15 text-amber-600 dark:text-amber-400",
  completed: "bg-emerald-500/15 text-emerald-600 dark:text-emerald-400",
  on_hold: "bg-zinc-500/15 text-zinc-500",
  todo: "bg-zinc-500/15 text-zinc-500",
  done: "bg-emerald-500/15 text-emerald-600 dark:text-emerald-400",
  // health
  healthy: "bg-emerald-500/15 text-emerald-600 dark:text-emerald-400",
  at_risk: "bg-amber-500/15 text-amber-600 dark:text-amber-400",
  critical: "bg-red-500/15 text-red-600 dark:text-red-400",
  // invoices
  draft: "bg-zinc-500/15 text-zinc-500",
  sent: "bg-sky-500/15 text-sky-600 dark:text-sky-400",
  paid: "bg-emerald-500/15 text-emerald-600 dark:text-emerald-400",
  overdue: "bg-red-500/15 text-red-600 dark:text-red-400",
  cancelled: "bg-zinc-500/15 text-zinc-500",
  // documents / actions
  uploaded: "bg-zinc-500/15 text-zinc-500",
  processing: "bg-amber-500/15 text-amber-600 dark:text-amber-400",
  ready: "bg-emerald-500/15 text-emerald-600 dark:text-emerald-400",
  failed: "bg-red-500/15 text-red-600 dark:text-red-400",
  pending: "bg-amber-500/15 text-amber-600 dark:text-amber-400",
  approved: "bg-sky-500/15 text-sky-600 dark:text-sky-400",
  rejected: "bg-zinc-500/15 text-zinc-500",
  executed: "bg-emerald-500/15 text-emerald-600 dark:text-emerald-400",
  // priority
  low: "bg-zinc-500/15 text-zinc-500",
  medium: "bg-amber-500/15 text-amber-600 dark:text-amber-400",
  high: "bg-red-500/15 text-red-600 dark:text-red-400",
};

export function Badge({
  className,
  children,
  ...props
}: React.HTMLAttributes<HTMLSpanElement>) {
  return (
    <span
      className={cn(
        "inline-flex items-center rounded-full px-2 py-0.5 text-[11px] font-medium",
        className,
      )}
      {...props}
    >
      {children}
    </span>
  );
}

export function StatusBadge({ status, className }: { status: string | null; className?: string }) {
  if (!status) return <span className="text-muted-foreground">—</span>;
  return (
    <Badge className={cn(STATUS_STYLES[status] ?? "bg-muted text-muted-foreground", className)}>
      {titleCase(status)}
    </Badge>
  );
}
