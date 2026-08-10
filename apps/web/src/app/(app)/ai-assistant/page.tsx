"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Bot, Check, PenLine, Send, Wrench, X } from "lucide-react";
import * as React from "react";
import { toast } from "sonner";

import { StatusBadge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Dialog } from "@/components/ui/dialog";
import { Input, Label, Textarea } from "@/components/ui/input";
import { useMe } from "@/hooks/use-me";
import { api, ApiError } from "@/lib/api";
import type { AIAction, ChatResponse, Conversation, Message, Page } from "@/lib/types";
import { cn, formatDateTime, titleCase } from "@/lib/utils";

const SUGGESTIONS = [
  "Which leads should I follow up with today?",
  "Show me overdue invoices",
  "Which projects are at risk?",
  "How much revenue did we generate last month?",
  "Draft a follow-up email for my most promising lead",
];

interface LocalMessage {
  role: "user" | "assistant";
  content: string;
  toolCalls?: { tool: string; ok: boolean }[];
}

export default function AIAssistantPage() {
  const queryClient = useQueryClient();
  const { can, activeMembership } = useMe();
  const [conversationId, setConversationId] = React.useState<string | null>(null);
  const [messages, setMessages] = React.useState<LocalMessage[]>([]);
  const [input, setInput] = React.useState("");
  const [editAction, setEditAction] = React.useState<AIAction | null>(null);
  const bottomRef = React.useRef<HTMLDivElement>(null);

  const { data: conversations } = useQuery({
    queryKey: ["ai", "conversations"],
    queryFn: () => api<Conversation[]>("/ai/conversations"),
    enabled: !!activeMembership,
  });
  const { data: actions } = useQuery({
    queryKey: ["ai", "actions"],
    queryFn: () => api<Page<AIAction>>("/ai/actions", { params: { page_size: 30 } }),
    enabled: !!activeMembership,
    refetchInterval: 30_000,
  });

  const loadConversation = async (conversation: Conversation) => {
    setConversationId(conversation.id);
    const history = await api<Message[]>(`/ai/conversations/${conversation.id}/messages`);
    setMessages(
      history.map((message) => ({
        role: message.role as "user" | "assistant",
        content: message.content,
        toolCalls: message.meta.tool_calls,
      })),
    );
  };

  const chat = useMutation({
    mutationFn: (message: string) =>
      api<ChatResponse>("/ai/chat", {
        method: "POST",
        body: { message, conversation_id: conversationId },
      }),
    onSuccess: (response) => {
      setConversationId(response.conversation_id);
      setMessages((prev) => [
        ...prev,
        {
          role: "assistant",
          content: response.content,
          toolCalls: response.tool_calls.map((tc) => ({ tool: tc.tool, ok: tc.ok })),
        },
      ]);
      queryClient.invalidateQueries({ queryKey: ["ai", "conversations"] });
      if (response.pending_action_ids.length > 0) {
        queryClient.invalidateQueries({ queryKey: ["ai", "actions"] });
        toast.info("The assistant created a proposal — review it in the Action Center.");
      }
    },
    onError: (error) => {
      setMessages((prev) => [
        ...prev,
        {
          role: "assistant",
          content:
            error instanceof ApiError && error.code === "AI_UNAVAILABLE"
              ? `⚠️ ${error.message}`
              : "Something went wrong while contacting the AI. Please try again.",
        },
      ]);
    },
  });

  const review = useMutation({
    mutationFn: ({
      actionId,
      decision,
      payloadOverride,
    }: {
      actionId: string;
      decision: "approve" | "reject";
      payloadOverride?: Record<string, unknown>;
    }) =>
      api<AIAction>(`/ai/actions/${actionId}/review`, {
        method: "POST",
        body: { decision, payload_override: payloadOverride },
      }),
    onSuccess: (action) => {
      queryClient.invalidateQueries({ queryKey: ["ai", "actions"] });
      setEditAction(null);
      toast.success(
        action.status === "executed"
          ? "Action approved and executed"
          : `Action ${action.status}`,
      );
    },
    onError: (error) => toast.error(error instanceof ApiError ? error.message : "Review failed"),
  });

  const send = (text: string) => {
    const trimmed = text.trim();
    if (!trimmed || chat.isPending) return;
    setMessages((prev) => [...prev, { role: "user", content: trimmed }]);
    setInput("");
    chat.mutate(trimmed);
  };

  React.useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages, chat.isPending]);

  const pendingActions = (actions?.items ?? []).filter((action) => action.status === "pending");

  return (
    <div className="grid gap-4 xl:grid-cols-3">
      {/* Chat panel */}
      <Card className="flex h-[calc(100vh-8rem)] flex-col xl:col-span-2">
        <CardHeader className="border-b">
          <div className="flex items-center justify-between">
            <div>
              <CardTitle className="flex items-center gap-2">
                <Bot className="h-4 w-4 text-primary" /> Business Assistant
              </CardTitle>
              <CardDescription>
                Answers come from live tools over your data — never guesses.
              </CardDescription>
            </div>
            <Button
              variant="outline"
              size="sm"
              onClick={() => {
                setConversationId(null);
                setMessages([]);
              }}
            >
              New chat
            </Button>
          </div>
          {(conversations?.length ?? 0) > 0 && (
            <div className="thin-scrollbar mt-2 flex gap-1.5 overflow-x-auto pb-1">
              {conversations!.slice(0, 8).map((conversation) => (
                <button
                  key={conversation.id}
                  onClick={() => loadConversation(conversation)}
                  className={cn(
                    "shrink-0 rounded-full border px-2.5 py-1 text-[11px] text-muted-foreground hover:bg-muted",
                    conversation.id === conversationId && "border-primary/50 bg-accent text-accent-foreground",
                  )}
                >
                  {conversation.title.slice(0, 32)}
                </button>
              ))}
            </div>
          )}
        </CardHeader>
        <CardContent className="thin-scrollbar flex-1 space-y-4 overflow-y-auto py-4">
          {messages.length === 0 && (
            <div className="flex h-full flex-col items-center justify-center gap-3">
              <Bot className="h-10 w-10 text-muted-foreground/30" />
              <p className="text-sm text-muted-foreground">Ask about your business data</p>
              <div className="flex max-w-md flex-wrap justify-center gap-2">
                {SUGGESTIONS.map((suggestion) => (
                  <button
                    key={suggestion}
                    onClick={() => send(suggestion)}
                    className="rounded-full border bg-card px-3 py-1.5 text-xs text-muted-foreground hover:bg-muted"
                  >
                    {suggestion}
                  </button>
                ))}
              </div>
            </div>
          )}
          {messages.map((message, index) => (
            <div
              key={index}
              className={cn("flex", message.role === "user" ? "justify-end" : "justify-start")}
            >
              <div
                className={cn(
                  "max-w-[85%] rounded-2xl px-4 py-2.5 text-sm leading-relaxed",
                  message.role === "user"
                    ? "bg-primary text-primary-foreground"
                    : "bg-muted",
                )}
              >
                {message.toolCalls && message.toolCalls.length > 0 && (
                  <div className="mb-1.5 flex flex-wrap gap-1">
                    {message.toolCalls.map((toolCall, i) => (
                      <span
                        key={i}
                        className="inline-flex items-center gap-1 rounded-full bg-background/60 px-2 py-0.5 text-[10px] text-muted-foreground"
                      >
                        <Wrench className="h-2.5 w-2.5" /> {toolCall.tool}
                      </span>
                    ))}
                  </div>
                )}
                <p className="whitespace-pre-wrap">{message.content}</p>
              </div>
            </div>
          ))}
          {chat.isPending && (
            <div className="flex justify-start">
              <div className="rounded-2xl bg-muted px-4 py-3">
                <span className="flex gap-1">
                  {[0, 1, 2].map((i) => (
                    <span
                      key={i}
                      className="h-1.5 w-1.5 animate-bounce rounded-full bg-muted-foreground/50"
                      style={{ animationDelay: `${i * 120}ms` }}
                    />
                  ))}
                </span>
              </div>
            </div>
          )}
          <div ref={bottomRef} />
        </CardContent>
        <div className="border-t p-3">
          <form
            className="flex gap-2"
            onSubmit={(event) => {
              event.preventDefault();
              send(input);
            }}
          >
            <Input
              placeholder="Ask anything about your leads, projects, invoices, documents…"
              value={input}
              onChange={(event) => setInput(event.target.value)}
              disabled={chat.isPending}
            />
            <Button type="submit" size="icon" disabled={chat.isPending || !input.trim()}>
              <Send className="h-4 w-4" />
            </Button>
          </form>
        </div>
      </Card>

      {/* Action center */}
      <Card className="h-fit">
        <CardHeader>
          <CardTitle>AI Action Center</CardTitle>
          <CardDescription>
            AI proposals execute only after human approval. {pendingActions.length} pending.
          </CardDescription>
        </CardHeader>
        <CardContent className="thin-scrollbar max-h-[calc(100vh-14rem)] space-y-3 overflow-y-auto">
          {(actions?.items ?? []).map((action) => (
            <div key={action.id} className="rounded-lg border p-3">
              <div className="flex items-start justify-between gap-2">
                <p className="text-xs font-medium leading-snug">{action.title}</p>
                <StatusBadge status={action.status} />
              </div>
              {action.description && (
                <p className="mt-1 line-clamp-2 text-[11px] text-muted-foreground">{action.description}</p>
              )}
              <p className="mt-1 text-[10px] text-muted-foreground">
                {titleCase(action.source)} · {formatDateTime(action.created_at)}
              </p>
              {action.status === "pending" && can("ai_actions:approve") && (
                <div className="mt-2 flex gap-1.5">
                  <Button
                    size="sm"
                    className="h-7 flex-1 text-xs"
                    onClick={() => review.mutate({ actionId: action.id, decision: "approve" })}
                  >
                    <Check className="h-3 w-3" /> Approve
                  </Button>
                  <Button
                    size="sm"
                    variant="outline"
                    className="h-7 text-xs"
                    onClick={() => setEditAction(action)}
                  >
                    <PenLine className="h-3 w-3" /> Edit
                  </Button>
                  <Button
                    size="sm"
                    variant="ghost"
                    className="h-7 text-xs"
                    onClick={() => review.mutate({ actionId: action.id, decision: "reject" })}
                  >
                    <X className="h-3 w-3" />
                  </Button>
                </div>
              )}
              {action.status === "executed" && action.result?.note != null && (
                <p className="mt-1.5 rounded bg-muted p-1.5 text-[10px] text-muted-foreground">
                  {String(action.result.note)}
                </p>
              )}
            </div>
          ))}
          {(actions?.items.length ?? 0) === 0 && (
            <p className="text-xs text-muted-foreground">
              No AI actions yet. Ask the assistant to draft an email or create a task.
            </p>
          )}
        </CardContent>
      </Card>

      {/* Edit-and-approve dialog */}
      <Dialog
        open={!!editAction}
        onClose={() => setEditAction(null)}
        title="Edit before approving"
        className="max-w-xl"
      >
        {editAction && (
          <form
            onSubmit={(event) => {
              event.preventDefault();
              const form = new FormData(event.currentTarget);
              const payloadOverride: Record<string, unknown> = {};
              for (const key of ["subject", "body", "title", "description"]) {
                const value = form.get(key);
                if (value !== null) payloadOverride[key] = value;
              }
              review.mutate({ actionId: editAction.id, decision: "approve", payloadOverride });
            }}
            className="space-y-3"
          >
            {"subject" in editAction.payload && (
              <div>
                <Label>Subject</Label>
                <Input name="subject" defaultValue={String(editAction.payload.subject ?? "")} />
              </div>
            )}
            {"body" in editAction.payload && (
              <div>
                <Label>Body</Label>
                <Textarea name="body" rows={8} defaultValue={String(editAction.payload.body ?? "")} />
              </div>
            )}
            {"title" in editAction.payload && editAction.action_type === "create_task" && (
              <div>
                <Label>Task title</Label>
                <Input name="title" defaultValue={String(editAction.payload.title ?? "")} />
              </div>
            )}
            <div className="flex justify-end gap-2 pt-1">
              <Button type="button" variant="ghost" onClick={() => setEditAction(null)}>
                Cancel
              </Button>
              <Button type="submit" loading={review.isPending}>
                Approve with edits
              </Button>
            </div>
          </form>
        )}
      </Dialog>
    </div>
  );
}
