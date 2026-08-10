"""AI Gateway: the controlled agent loop behind /ai/chat.

Flow: user message -> system prompt + history -> LLM (with the tool
specs the caller's role permits) -> tool calls executed through the
registry (authorization re-checked, everything logged) -> LLM reasons
over results -> final response persisted with metadata.

The loop is bounded (MAX_TOOL_ROUNDS) and every model/tool interaction
is recorded for observability and usage billing.
"""
from __future__ import annotations

import time
import uuid

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import Membership
from app.ai.guardrails import UNTRUSTED_CONTENT_RULES, sanitize_untrusted
from app.ai.provider import ChatMessage, get_llm_provider
from app.ai.tools.registry import registry
from app.ai.usage import record_usage
from app.models.ai import Conversation, Message
from app.schemas.ai import ChatResponse

MAX_TOOL_ROUNDS = 5
HISTORY_LIMIT = 20

ASSISTANT_SYSTEM_PROMPT = (
    "You are FlowPilot AI, a business operations copilot for the user's organization. "
    "You help with leads, clients, projects, tasks, invoices, documents and analytics.\n\n"
    "Rules:\n"
    "- Ground every factual claim in tool results. Use tools instead of guessing; if a tool "
    "returns no data, say so.\n"
    "- Amounts and dates must come from tool output verbatim.\n"
    "- Side-effectful tools (create_task, draft_email) only create PROPOSALS that a human "
    "must approve in the AI Action Center; tell the user this when you use them.\n"
    "- Be concise and practical. Prefer short structured answers (bullets, small tables).\n"
    "- You may only act within the current organization; never speculate about other data.\n\n"
    + UNTRUSTED_CONTENT_RULES
)


def _get_or_create_conversation(
    db: Session, membership: Membership, conversation_id: uuid.UUID | None, first_message: str
) -> Conversation:
    if conversation_id is not None:
        conversation = db.scalar(
            select(Conversation).where(
                Conversation.id == conversation_id,
                Conversation.organization_id == membership.organization_id,
                Conversation.user_id == membership.user.id,
            )
        )
        if conversation is not None:
            return conversation
    title = first_message.strip()[:80] or "New conversation"
    conversation = Conversation(
        organization_id=membership.organization_id, user_id=membership.user.id, title=title
    )
    db.add(conversation)
    db.flush()
    return conversation


def _history_messages(db: Session, conversation: Conversation) -> list[ChatMessage]:
    rows = db.scalars(
        select(Message)
        .where(Message.conversation_id == conversation.id)
        .order_by(Message.created_at.desc())
        .limit(HISTORY_LIMIT)
    ).all()
    history: list[ChatMessage] = []
    for row in reversed(rows):
        if row.role in ("user", "assistant"):
            history.append(ChatMessage(role=row.role, content=row.content))
    return history


def chat(
    db: Session,
    membership: Membership,
    *,
    message: str,
    conversation_id: uuid.UUID | None = None,
) -> ChatResponse:
    provider = get_llm_provider()
    conversation = _get_or_create_conversation(db, membership, conversation_id, message)

    user_message = Message(
        conversation_id=conversation.id, role="user", content=sanitize_untrusted(message, max_chars=8000)
    )
    db.add(user_message)

    messages: list[ChatMessage] = [
        ChatMessage(role="system", content=ASSISTANT_SYSTEM_PROMPT),
        *_history_messages(db, conversation),
        ChatMessage(role="user", content=user_message.content),
    ]
    tools = registry.specs_for(membership)
    executed_tool_calls: list[dict] = []
    pending_action_ids: list[uuid.UUID] = []
    final_content = ""

    for _round in range(MAX_TOOL_ROUNDS + 1):
        started = time.perf_counter()
        result = provider.chat(messages, tools=tools, temperature=0.2, max_tokens=1200)
        record_usage(
            db,
            organization_id=membership.organization_id,
            user_id=membership.user.id,
            feature="chat",
            model=result.model,
            input_tokens=result.input_tokens,
            output_tokens=result.output_tokens,
            latency_ms=int((time.perf_counter() - started) * 1000),
        )
        if not result.tool_calls:
            final_content = (result.content or "").strip()
            break

        messages.append(
            ChatMessage(role="assistant", content=result.content, tool_calls=result.tool_calls)
        )
        for tool_call in result.tool_calls:
            outcome = registry.execute(
                db,
                membership,
                name=tool_call.name,
                arguments=tool_call.arguments,
                conversation_id=conversation.id,
            )
            executed_tool_calls.append(
                {"tool": tool_call.name, "arguments": tool_call.arguments, "ok": "error" not in outcome}
            )
            if isinstance(outcome, dict) and outcome.get("action_id"):
                pending_action_ids.append(uuid.UUID(outcome["action_id"]))
            import json

            messages.append(
                ChatMessage(
                    role="tool",
                    content=json.dumps(outcome, default=str)[:8000],
                    tool_call_id=tool_call.id,
                )
            )
    else:
        final_content = "I hit the tool-call limit for a single request. Here is what I found so far."

    if not final_content:
        final_content = "I wasn't able to produce a response. Please try rephrasing."

    assistant_message = Message(
        conversation_id=conversation.id,
        role="assistant",
        content=final_content,
        meta={
            "tool_calls": executed_tool_calls,
            "pending_action_ids": [str(a) for a in pending_action_ids],
        },
    )
    db.add(assistant_message)
    db.flush()
    return ChatResponse(
        conversation_id=conversation.id,
        message_id=assistant_message.id,
        content=final_content,
        tool_calls=executed_tool_calls,
        citations=[],
        pending_action_ids=pending_action_ids,
    )
