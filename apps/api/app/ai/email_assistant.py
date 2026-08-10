"""AI email assistant: analyze an inbound message, draft a reply.

The draft is stored as a pending AIAction; nothing is ever sent without
explicit human approval. Actual delivery goes through the pluggable
email provider abstraction (app/services/email_provider.py).
"""
from __future__ import annotations

import time
import uuid

from pydantic import ValidationError
from sqlalchemy.orm import Session

from app.api.deps import Membership
from app.ai.guardrails import UNTRUSTED_CONTENT_RULES, extract_json_object, wrap_untrusted
from app.ai.provider import ChatMessage, get_llm_provider
from app.ai.usage import record_usage
from app.core.errors import AIUnavailableError
from app.models.ai import AIAction
from app.schemas.ai import EmailAnalysis

EMAIL_SYSTEM_PROMPT = (
    "You analyze inbound business emails/messages for an agency and draft a professional reply.\n"
    "Respond with a single JSON object with exactly these keys:\n"
    '{"intent": string, "urgency": "low"|"medium"|"high", '
    '"sentiment": "positive"|"neutral"|"negative", "summary": string, '
    '"suggested_subject": string, "suggested_response": string, '
    '"tone": string, "next_action": string}\n'
    "The suggested_response must be a complete, ready-to-send email body.\n\n"
    + UNTRUSTED_CONTENT_RULES
)


def analyze_and_draft(
    db: Session,
    membership: Membership,
    *,
    client_message: str,
    client_id: uuid.UUID | None = None,
    lead_id: uuid.UUID | None = None,
    extra_context: str | None = None,
) -> tuple[EmailAnalysis, AIAction]:
    provider = get_llm_provider()
    context_note = f"\nAdditional context from the user: {extra_context}" if extra_context else ""
    started = time.perf_counter()
    result = provider.chat(
        [
            ChatMessage(role="system", content=EMAIL_SYSTEM_PROMPT),
            ChatMessage(
                role="user",
                content=(
                    "Analyze this inbound message and draft a reply."
                    + context_note
                    + "\n\n"
                    + wrap_untrusted(client_message, label="inbound client message")
                ),
            ),
        ],
        temperature=0.3,
        max_tokens=1200,
        json_mode=True,
    )
    record_usage(
        db,
        organization_id=membership.organization_id,
        user_id=membership.user.id,
        feature="email",
        model=result.model,
        input_tokens=result.input_tokens,
        output_tokens=result.output_tokens,
        latency_ms=int((time.perf_counter() - started) * 1000),
    )
    try:
        analysis = EmailAnalysis.model_validate(extract_json_object(result.content or ""))
    except (ValueError, ValidationError) as exc:
        raise AIUnavailableError("The AI returned an invalid email analysis; please retry") from exc

    action = AIAction(
        organization_id=membership.organization_id,
        requested_by_id=membership.user.id,
        action_type="send_email",
        title=f"Email draft: {analysis.suggested_subject}",
        description=analysis.summary,
        payload={
            "subject": analysis.suggested_subject,
            "body": analysis.suggested_response,
            "client_id": str(client_id) if client_id else None,
            "lead_id": str(lead_id) if lead_id else None,
            "analysis": analysis.model_dump(),
        },
        source="email_assistant",
    )
    db.add(action)
    db.flush()
    return analysis, action
