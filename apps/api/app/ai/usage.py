"""AI usage accounting: tokens, latency, and estimated cost per call."""
import uuid

from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.models.ai import AIUsage


def record_usage(
    db: Session,
    *,
    organization_id: uuid.UUID | None,
    user_id: uuid.UUID | None,
    feature: str,
    model: str,
    input_tokens: int,
    output_tokens: int,
    latency_ms: int,
    is_embedding: bool = False,
) -> AIUsage:
    settings = get_settings()
    if is_embedding:
        cost = input_tokens / 1_000_000 * settings.embedding_cost_per_mtok
    else:
        cost = (
            input_tokens / 1_000_000 * settings.llm_input_cost_per_mtok
            + output_tokens / 1_000_000 * settings.llm_output_cost_per_mtok
        )
    usage = AIUsage(
        organization_id=organization_id,
        user_id=user_id,
        feature=feature,
        model=model,
        input_tokens=input_tokens,
        output_tokens=output_tokens,
        estimated_cost_usd=round(cost, 6),
        latency_ms=latency_ms,
    )
    db.add(usage)
    return usage
