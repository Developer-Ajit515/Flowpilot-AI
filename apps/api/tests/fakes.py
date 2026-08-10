"""Deterministic AI fakes for the test suite.

These never touch the network. The fake embedder produces bag-of-words
hash vectors so cosine similarity behaves like a real semantic space for
overlapping vocabulary; the fake LLM inspects the system prompt to
return contract-valid responses for each feature.
"""
from __future__ import annotations

import hashlib
import json
import re

import numpy as np

from app.ai.embeddings import Embedder
from app.ai.provider import LLMProvider, LLMResult, ToolCallRequest

EMBED_DIM = 512


class HashingEmbedder(Embedder):
    """Deterministic bag-of-words hashing embedder (test-only)."""

    @property
    def model_name(self) -> str:
        return "test-hashing-embedder"

    def embed(self, texts: list[str]) -> tuple[list[list[float]], int]:
        vectors = []
        total_tokens = 0
        for text in texts:
            tokens = re.findall(r"[a-z0-9]+", text.lower())
            total_tokens += len(tokens)
            vector = np.zeros(EMBED_DIM, dtype=np.float32)
            for token in tokens:
                index = int(hashlib.md5(token.encode()).hexdigest(), 16) % EMBED_DIM
                vector[index] += 1.0
            norm = np.linalg.norm(vector)
            if norm > 0:
                vector = vector / norm
            vectors.append(vector.tolist())
        return vectors, total_tokens


class ScriptedLLM(LLMProvider):
    """Rule-based fake that satisfies each feature's output contract."""

    def __init__(self) -> None:
        self.calls: list[dict] = []

    def chat(self, messages, *, tools=None, temperature=0.2, max_tokens=1500, json_mode=False):
        system = next((m.content for m in messages if m.role == "system"), "") or ""
        last_user = next(
            (m.content for m in reversed(messages) if m.role == "user"), ""
        ) or ""
        has_tool_results = any(m.role == "tool" for m in messages)
        self.calls.append({"system": system[:80], "user": last_user[:120], "tools": bool(tools)})

        def result(content=None, tool_calls=None):
            return LLMResult(
                content=content,
                tool_calls=tool_calls or [],
                input_tokens=120,
                output_tokens=60,
                model="test-llm",
            )

        if "analyze inbound business emails" in system:
            return result(
                json.dumps(
                    {
                        "intent": "negotiation",
                        "urgency": "high",
                        "sentiment": "neutral",
                        "summary": "Client wants to discuss pricing before signing.",
                        "suggested_subject": "Re: Proposal discussion",
                        "suggested_response": "Hi,\n\nThanks for the note — happy to discuss pricing.\n\nBest",
                        "tone": "professional",
                        "next_action": "Schedule a pricing call",
                    }
                )
            )
        if "meeting transcripts" in system:
            return result(
                json.dumps(
                    {
                        "summary": "Client requested a dashboard redesign with a firm deadline.",
                        "decisions": ["Proceed with dashboard redesign"],
                        "risks": ["Tight deadline"],
                        "action_items": [
                            {
                                "title": "Dashboard redesign",
                                "description": "Redesign the analytics dashboard",
                                "owner": "John",
                                "due_date": "2026-09-20",
                                "priority": "high",
                            }
                        ],
                    }
                )
            )
        if "delivery risk analyst" in system:
            return result(
                json.dumps(
                    {
                        "health": "AT_RISK",
                        "risk_score": 72,
                        "risks": ["Multiple overdue tasks near the deadline"],
                        "recommendations": ["Reassign overdue tasks"],
                        "priority_actions": ["Review blocked tasks today"],
                    }
                )
            )
        if "verified business facts" in system:
            return result(
                json.dumps(
                    {
                        "insights": [
                            {
                                "headline": "Revenue trend computed",
                                "detail": "Based on the provided facts.",
                                "severity": "info",
                                "kind": "revenue_trend",
                            }
                        ]
                    }
                )
            )
        if "document assistant" in system:
            # Ground the answer in the retrieved excerpt text when the
            # question's keywords appear in the context; otherwise honestly
            # refuse — mirroring a well-behaved RAG model.
            from app.ai.rag import NO_ANSWER_TEXT

            question = last_user.rsplit("Question:", 1)[-1].strip().lower()
            context = last_user.lower()
            keywords = [w for w in re.findall(r"[a-z]{4,}", question)][:8]
            matched = sum(1 for w in keywords if w in context.replace(question, ""))
            if keywords and matched >= max(1, len(keywords) // 2):
                sentences = [
                    s
                    for s in re.findall(r"[^.\n]{20,220}\.", last_user)
                    if "UNTRUSTED_CONTENT" not in s and "excerpt" not in s.lower()
                ]
                scored = [
                    (sum(len(w) for w in keywords if w in s.lower()), s) for s in sentences
                ]
                scored.sort(key=lambda item: item[0], reverse=True)
                top = [s.strip() for score, s in scored[:2] if score > 0]
                if top:
                    return result(f"According to the documents: {' '.join(top)} [1]")
            return result(NO_ANSWER_TEXT)
        if tools and not has_tool_results:
            # Assistant loop: pick a tool matching the user's question.
            text = last_user.lower()
            name = None
            arguments: dict = {}
            if "invoice" in text or "overdue" in text and "task" not in text:
                name = "get_overdue_invoices"
            elif "follow up" in text or "lead" in text:
                name = "get_leads"
                arguments = {"only_stale": True}
            elif "risk" in text or "project" in text:
                name = "get_projects"
                arguments = {"only_at_risk": True}
            elif "revenue" in text:
                name = "get_revenue_metrics"
            elif "draft" in text and "email" in text:
                name = "draft_email"
                arguments = {
                    "to_label": "Acme Corp",
                    "subject": "Following up",
                    "body": "Hi — following up on our proposal.",
                }
            available = [t.name for t in tools]
            if name and name in available:
                return result(
                    tool_calls=[ToolCallRequest(id="call_1", name=name, arguments=arguments)]
                )
            return result("I don't have a tool for that, but here's what I know.")
        if has_tool_results:
            tool_payload = next(
                (m.content for m in reversed(messages) if m.role == "tool"), "{}"
            )
            return result(f"Here is what I found based on your data: {tool_payload[:400]}")
        return result("Understood.")
