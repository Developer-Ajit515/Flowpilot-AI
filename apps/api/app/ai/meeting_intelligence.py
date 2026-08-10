"""Meeting intelligence: transcript -> summary, decisions, risks, tasks.

Extracted action items are stored as MeetingTask rows in 'pending'
state; a human approves each one before a real Task is created.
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
from app.db.base import utcnow
from app.models.meeting import Meeting, MeetingTask
from app.schemas.ai import MeetingAnalysis

MEETING_SYSTEM_PROMPT = (
    "You extract structured intelligence from business meeting transcripts.\n"
    "Respond with a single JSON object with exactly these keys:\n"
    '{"summary": string, "decisions": [string], "risks": [string], '
    '"action_items": [{"title": string, "description": string|null, "owner": string|null, '
    '"due_date": string|null, "priority": "low"|"medium"|"high"}]}\n'
    "Only extract action items actually discussed. due_date should be an ISO date when a "
    "specific date is mentioned, otherwise the literal phrase used (e.g. 'next Friday') or null.\n\n"
    + UNTRUSTED_CONTENT_RULES
)


def analyze_meeting(
    db: Session,
    membership: Membership,
    *,
    title: str,
    transcript: str,
    project_id: uuid.UUID | None = None,
    client_id: uuid.UUID | None = None,
) -> Meeting:
    provider = get_llm_provider()
    started = time.perf_counter()
    result = provider.chat(
        [
            ChatMessage(role="system", content=MEETING_SYSTEM_PROMPT),
            ChatMessage(
                role="user",
                content="Analyze this transcript.\n\n"
                + wrap_untrusted(transcript, label="meeting transcript"),
            ),
        ],
        temperature=0.2,
        max_tokens=1600,
        json_mode=True,
    )
    record_usage(
        db,
        organization_id=membership.organization_id,
        user_id=membership.user.id,
        feature="meeting",
        model=result.model,
        input_tokens=result.input_tokens,
        output_tokens=result.output_tokens,
        latency_ms=int((time.perf_counter() - started) * 1000),
    )
    try:
        analysis = MeetingAnalysis.model_validate(extract_json_object(result.content or ""))
    except (ValueError, ValidationError) as exc:
        raise AIUnavailableError("The AI returned an invalid meeting analysis; please retry") from exc

    meeting = Meeting(
        organization_id=membership.organization_id,
        created_by_id=membership.user.id,
        project_id=project_id,
        client_id=client_id,
        title=title,
        transcript=transcript,
        analysis=analysis.model_dump(),
        analyzed_at=utcnow(),
    )
    db.add(meeting)
    db.flush()
    for item in analysis.action_items:
        db.add(
            MeetingTask(
                meeting_id=meeting.id,
                organization_id=membership.organization_id,
                title=item.title[:300],
                description=item.description,
                owner_hint=item.owner,
                due_date_hint=item.due_date,
                priority=item.priority,
            )
        )
    db.flush()
    return meeting
