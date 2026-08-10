"use client";

import { useQuery } from "@tanstack/react-query";
import { Command } from "cmdk";
import {
  Bot,
  Briefcase,
  FileText,
  LayoutDashboard,
  ListTodo,
  Receipt,
  Search,
  Sparkles,
  Target,
  Upload,
  Users,
} from "lucide-react";
import { useRouter } from "next/navigation";
import * as React from "react";

import { api } from "@/lib/api";
import type { SearchResult } from "@/lib/types";

const TYPE_ICONS: Record<string, React.ComponentType<{ className?: string }>> = {
  lead: Target,
  client: Users,
  project: Briefcase,
  task: ListTodo,
  document: FileText,
  invoice: Receipt,
};

const QUICK_ACTIONS = [
  { label: "Go to Dashboard", href: "/dashboard", icon: LayoutDashboard },
  { label: "Open AI Assistant", href: "/ai-assistant", icon: Bot },
  { label: "Create Lead", href: "/leads?new=1", icon: Target },
  { label: "Create Task", href: "/tasks?new=1", icon: ListTodo },
  { label: "Create Project", href: "/projects?new=1", icon: Briefcase },
  { label: "Upload Document", href: "/documents?upload=1", icon: Upload },
  { label: "View Invoices", href: "/invoices", icon: Receipt },
  { label: "AI Insights & Analytics", href: "/analytics", icon: Sparkles },
];

export function CommandPalette() {
  const [open, setOpen] = React.useState(false);
  const [search, setSearch] = React.useState("");
  const router = useRouter();

  React.useEffect(() => {
    const handler = (event: KeyboardEvent) => {
      if ((event.metaKey || event.ctrlKey) && event.key.toLowerCase() === "k") {
        event.preventDefault();
        setOpen((prev) => !prev);
      }
    };
    window.addEventListener("keydown", handler);
    return () => window.removeEventListener("keydown", handler);
  }, []);

  const { data: results } = useQuery({
    queryKey: ["command-search", search],
    queryFn: () => api<SearchResult[]>("/search", { params: { q: search } }),
    enabled: open && search.trim().length >= 2,
    staleTime: 10_000,
  });

  const go = (href: string) => {
    setOpen(false);
    setSearch("");
    router.push(href);
  };

  if (!open) return null;
  return (
    <div
      className="fixed inset-0 z-50 flex items-start justify-center bg-black/50 p-4 pt-[12vh] backdrop-blur-sm"
      onMouseDown={() => setOpen(false)}
    >
      <div
        className="w-full max-w-xl overflow-hidden rounded-xl border bg-card shadow-2xl"
        onMouseDown={(event) => event.stopPropagation()}
      >
        <Command label="Command palette" shouldFilter={search.trim().length < 2}>
          <div className="flex items-center gap-2 border-b px-4">
            <Search className="h-4 w-4 text-muted-foreground" />
            <Command.Input
              autoFocus
              value={search}
              onValueChange={setSearch}
              placeholder="Search clients, leads, projects, tasks, documents…"
              className="h-12 w-full bg-transparent text-sm outline-none placeholder:text-muted-foreground"
            />
            <kbd className="rounded border px-1.5 py-0.5 text-[10px] text-muted-foreground">ESC</kbd>
          </div>
          <Command.List className="thin-scrollbar max-h-80 overflow-y-auto p-2">
            <Command.Empty className="p-4 text-center text-sm text-muted-foreground">
              No results found.
            </Command.Empty>
            {(results ?? []).length > 0 && (
              <Command.Group
                heading="Results"
                className="[&_[cmdk-group-heading]]:px-2 [&_[cmdk-group-heading]]:py-1 [&_[cmdk-group-heading]]:text-[10px] [&_[cmdk-group-heading]]:font-medium [&_[cmdk-group-heading]]:uppercase [&_[cmdk-group-heading]]:text-muted-foreground"
              >
                {(results ?? []).map((result) => {
                  const Icon = TYPE_ICONS[result.type] ?? FileText;
                  return (
                    <Command.Item
                      key={`${result.type}-${result.id}`}
                      value={`${result.title} ${result.type} ${result.id}`}
                      onSelect={() => go(result.url)}
                      className="flex cursor-pointer items-center gap-3 rounded-lg px-3 py-2 text-sm data-[selected=true]:bg-muted"
                    >
                      <Icon className="h-4 w-4 text-muted-foreground" />
                      <span className="flex-1 truncate">{result.title}</span>
                      <span className="text-xs text-muted-foreground">{result.subtitle}</span>
                      <span className="rounded bg-muted px-1.5 py-0.5 text-[10px] uppercase text-muted-foreground">
                        {result.type}
                      </span>
                    </Command.Item>
                  );
                })}
              </Command.Group>
            )}
            <Command.Group
              heading="Quick actions"
              className="[&_[cmdk-group-heading]]:px-2 [&_[cmdk-group-heading]]:py-1 [&_[cmdk-group-heading]]:text-[10px] [&_[cmdk-group-heading]]:font-medium [&_[cmdk-group-heading]]:uppercase [&_[cmdk-group-heading]]:text-muted-foreground"
            >
              {QUICK_ACTIONS.map((action) => (
                <Command.Item
                  key={action.href}
                  value={action.label}
                  onSelect={() => go(action.href)}
                  className="flex cursor-pointer items-center gap-3 rounded-lg px-3 py-2 text-sm data-[selected=true]:bg-muted"
                >
                  <action.icon className="h-4 w-4 text-muted-foreground" />
                  {action.label}
                </Command.Item>
              ))}
            </Command.Group>
          </Command.List>
        </Command>
      </div>
    </div>
  );
}
