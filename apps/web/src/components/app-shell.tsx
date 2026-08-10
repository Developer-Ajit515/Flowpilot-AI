"use client";

import { useQuery } from "@tanstack/react-query";
import {
  BarChart3,
  Bell,
  Bot,
  Briefcase,
  FileText,
  LayoutDashboard,
  ListTodo,
  LogOut,
  Menu,
  MoonStar,
  Receipt,
  Search,
  Settings,
  ShieldCheck,
  Sun,
  Target,
  Users,
  Video,
  Workflow,
  X,
  Zap,
} from "lucide-react";
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { useTheme } from "next-themes";
import * as React from "react";

import { CommandPalette } from "@/components/command-palette";
import { useMe } from "@/hooks/use-me";
import { useRealtime } from "@/hooks/use-realtime";
import { api, logout, tokenStore } from "@/lib/api";
import { cn, initials } from "@/lib/utils";

const NAV = [
  { label: "Dashboard", href: "/dashboard", icon: LayoutDashboard },
  { label: "Leads", href: "/leads", icon: Target, permission: "leads:read" },
  { label: "Clients", href: "/clients", icon: Users, permission: "clients:read" },
  { label: "Projects", href: "/projects", icon: Briefcase, permission: "projects:read" },
  { label: "Tasks", href: "/tasks", icon: ListTodo, permission: "tasks:read" },
  { label: "Invoices", href: "/invoices", icon: Receipt, permission: "invoices:read" },
  { label: "Documents", href: "/documents", icon: FileText, permission: "documents:read" },
  { label: "AI Assistant", href: "/ai-assistant", icon: Bot, permission: "ai:use" },
  { label: "Meetings", href: "/meetings", icon: Video, permission: "ai:use" },
  { label: "Analytics", href: "/analytics", icon: BarChart3, permission: "analytics:view" },
  { label: "Automation", href: "/automation", icon: Workflow, permission: "automation:manage" },
  { label: "Audit Log", href: "/settings/audit", icon: ShieldCheck, permission: "audit:view" },
];

export function AppShell({ children }: { children: React.ReactNode }) {
  const router = useRouter();
  const pathname = usePathname();
  const { me, activeMembership, memberships, isLoading, can } = useMe();
  const { resolvedTheme, setTheme } = useTheme();
  const [mobileOpen, setMobileOpen] = React.useState(false);
  useRealtime(!!me);

  React.useEffect(() => {
    if (typeof window !== "undefined" && !tokenStore.access) {
      router.replace("/login");
    }
  }, [router]);

  const { data: unread } = useQuery({
    queryKey: ["notifications", "unread-count"],
    queryFn: () => api<{ count: number }>("/notifications/unread-count"),
    enabled: !!activeMembership,
    refetchInterval: 60_000,
  });

  if (isLoading || !me) {
    return (
      <div className="flex min-h-screen items-center justify-center">
        <Zap className="h-8 w-8 animate-pulse text-primary" />
      </div>
    );
  }

  const visibleNav = NAV.filter((item) => !item.permission || can(item.permission));

  const sidebar = (
    <div className="flex h-full flex-col">
      <div className="flex h-14 items-center gap-2 border-b px-4">
        <div className="flex h-7 w-7 items-center justify-center rounded-lg bg-primary text-primary-foreground">
          <Zap className="h-4 w-4" />
        </div>
        <span className="text-sm font-semibold tracking-tight">FlowPilot AI</span>
      </div>
      {memberships.length > 1 && (
        <div className="border-b p-3">
          <select
            className="w-full rounded-lg border bg-card px-2 py-1.5 text-xs"
            value={activeMembership?.organization_id}
            onChange={(event) => {
              tokenStore.setOrg(event.target.value);
              window.location.reload();
            }}
          >
            {memberships.map((membership) => (
              <option key={membership.organization_id} value={membership.organization_id}>
                {membership.organization.name}
              </option>
            ))}
          </select>
        </div>
      )}
      <nav className="thin-scrollbar flex-1 space-y-0.5 overflow-y-auto p-3">
        {visibleNav.map((item) => {
          const active = pathname === item.href || pathname.startsWith(`${item.href}/`);
          return (
            <Link
              key={item.href}
              href={item.href}
              onClick={() => setMobileOpen(false)}
              className={cn(
                "flex items-center gap-3 rounded-lg px-3 py-2 text-sm transition-colors",
                active
                  ? "bg-accent font-medium text-accent-foreground"
                  : "text-muted-foreground hover:bg-muted hover:text-foreground",
              )}
            >
              <item.icon className="h-4 w-4" />
              {item.label}
            </Link>
          );
        })}
      </nav>
      <div className="border-t p-3">
        <div className="flex items-center gap-3 rounded-lg px-2 py-1.5">
          <div className="flex h-8 w-8 items-center justify-center rounded-full bg-primary/15 text-xs font-semibold text-primary">
            {initials(me.user.full_name)}
          </div>
          <div className="min-w-0 flex-1">
            <p className="truncate text-xs font-medium">{me.user.full_name}</p>
            <p className="truncate text-[11px] text-muted-foreground capitalize">
              {activeMembership?.role} · {activeMembership?.organization.name}
            </p>
          </div>
          <button
            aria-label="Log out"
            className="rounded-md p-1.5 text-muted-foreground hover:bg-muted"
            onClick={async () => {
              await logout();
              router.replace("/login");
            }}
          >
            <LogOut className="h-4 w-4" />
          </button>
        </div>
      </div>
    </div>
  );

  return (
    <div className="flex min-h-screen">
      <aside className="fixed inset-y-0 left-0 z-30 hidden w-60 border-r bg-card lg:block">
        {sidebar}
      </aside>
      {mobileOpen && (
        <div className="fixed inset-0 z-40 lg:hidden">
          <div className="absolute inset-0 bg-black/50" onClick={() => setMobileOpen(false)} />
          <aside className="absolute inset-y-0 left-0 w-64 border-r bg-card">
            <button
              className="absolute right-2 top-3 rounded-md p-1.5 text-muted-foreground"
              onClick={() => setMobileOpen(false)}
              aria-label="Close menu"
            >
              <X className="h-4 w-4" />
            </button>
            {sidebar}
          </aside>
        </div>
      )}
      <div className="flex min-w-0 flex-1 flex-col lg:pl-60">
        <header className="sticky top-0 z-20 flex h-14 items-center gap-3 border-b bg-background/80 px-4 backdrop-blur">
          <button
            className="rounded-md p-1.5 text-muted-foreground hover:bg-muted lg:hidden"
            onClick={() => setMobileOpen(true)}
            aria-label="Open menu"
          >
            <Menu className="h-5 w-5" />
          </button>
          <button
            className="flex h-8 flex-1 max-w-md items-center gap-2 rounded-lg border bg-card px-3 text-xs text-muted-foreground hover:bg-muted"
            onClick={() =>
              window.dispatchEvent(new KeyboardEvent("keydown", { key: "k", ctrlKey: true }))
            }
          >
            <Search className="h-3.5 w-3.5" />
            Search anything…
            <kbd className="ml-auto rounded border px-1.5 py-0.5 text-[10px]">Ctrl K</kbd>
          </button>
          <div className="ml-auto flex items-center gap-1">
            <button
              aria-label="Toggle theme"
              className="rounded-lg p-2 text-muted-foreground hover:bg-muted"
              onClick={() => setTheme(resolvedTheme === "dark" ? "light" : "dark")}
            >
              <Sun className="hidden h-4 w-4 dark:block" />
              <MoonStar className="h-4 w-4 dark:hidden" />
            </button>
            <Link
              href="/notifications"
              aria-label="Notifications"
              className="relative rounded-lg p-2 text-muted-foreground hover:bg-muted"
            >
              <Bell className="h-4 w-4" />
              {(unread?.count ?? 0) > 0 && (
                <span className="absolute right-1 top-1 flex h-4 min-w-4 items-center justify-center rounded-full bg-primary px-1 text-[9px] font-semibold text-primary-foreground">
                  {unread!.count > 99 ? "99+" : unread!.count}
                </span>
              )}
            </Link>
            <Link
              href="/settings/profile"
              aria-label="Settings"
              className="rounded-lg p-2 text-muted-foreground hover:bg-muted"
            >
              <Settings className="h-4 w-4" />
            </Link>
          </div>
        </header>
        <main className="flex-1 p-4 md:p-6">{children}</main>
      </div>
      <CommandPalette />
    </div>
  );
}
