"""AI project risk analysis over a structured project snapshot."""
from __future__ import annotations

import time

from pydantic import ValidationError
from sqlalchemy.orm import Session

from app.api.deps import Membership
from app.ai.guardrails import extract_json_object
from app.ai.provider import ChatMessage, get_llm_provider
from app.ai.usage import record_usage
from app.core.errors import AIUnavailableError
from app.models.project import Project
from app.schemas.project import ProjectAIAnalysis
from app.services import project_service

PROJECT_SYSTEM_PROMPT = (
    "You are a delivery risk analyst. You receive a structured JSON snapshot of a project "
    "(tasks, deadlines, blockers, activity). Assess delivery risk grounded ONLY in that data.\n"
    "Respond with a single JSON object with exactly these keys:\n"
    '{"health": "HEALTHY"|"AT_RISK"|"CRITICAL", "risk_score": integer 0-100, '
    '"risks": [string], "recommendations": [string], "priority_actions": [string]}\n'
    "Each risk must reference concrete data from the snapshot (counts, dates, task names). "
    "Do not invent facts that are not in the snapshot."
)


def analyze_project(db: Session, membership: Membership, project: Project) -> ProjectAIAnalysis:
    import json

    snapshot = project_service.build_ai_context(db, project)
    provider = get_llm_provider()
    started = time.perf_counter()
    result = provider.chat(
        [
            ChatMessage(role="system", content=PROJECT_SYSTEM_PROMPT),
            ChatMessage(role="user", content=json.dumps(snapshot, default=str)),
        ],
        temperature=0.2,
        max_tokens=900,
        json_mode=True,
    )
    record_usage(
        db,
        organization_id=membership.organization_id,
        user_id=membership.user.id,
        feature="project_analysis",
        model=result.model,
        input_tokens=result.input_tokens,
        output_tokens=result.output_tokens,
        latency_ms=int((time.perf_counter() - started) * 1000),
    )
    try:
        return ProjectAIAnalysis.model_validate(extract_json_object(result.content or ""))
    except (ValueError, ValidationError) as exc:
        raise AIUnavailableError("The AI returned an invalid project analysis; please retry") from exc
