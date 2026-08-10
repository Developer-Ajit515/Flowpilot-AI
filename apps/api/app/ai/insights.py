"""AI business insights.

Two layers:
1. compute_signals() derives concrete, verifiable facts from the
   database (revenue deltas, stale leads, at-risk projects, overdue
   invoices). These are always available, even with AI disabled.
2. narrate() optionally asks the LLM to turn those facts into short
   readable insights. The model only sees the computed facts, so it
   cannot invent numbers; if AI is unavailable the raw signals are shown.
"""
from __future__ import annotations

import time
import uuid
from datetime import timedelta

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.ai.provider import ChatMessage, get_llm_provider
from app.ai.usage import record_usage
from app.core.errors import AIUnavailableError
from app.db.base import utcnow
from app.models.crm import Lead
from app.models.project import Project
from app.services import analytics_service


def compute_signals(db: Session, org_id: uuid.UUID) -> list[dict]:
    signals: list[dict] = []
    metrics = analytics_service.dashboard_metrics(db, org_id)

    if metrics["revenue_change_pct"] is not None:
        change = metrics["revenue_change_pct"]
        signals.append(
            {
                "kind": "revenue_trend",
                "severity": "positive" if change >= 0 else "warning",
                "fact": (
                    f"Revenue this month is {metrics['revenue_this_month']:.0f} vs "
                    f"{metrics['revenue_last_month']:.0f} last month ({change:+.1f}%)."
                ),
                "data": {
                    "this_month": metrics["revenue_this_month"],
                    "last_month": metrics["revenue_last_month"],
                    "change_pct": change,
                },
            }
        )

    at_risk = db.scalars(
        select(Project).where(
            Project.organization_id == org_id,
            Project.deleted_at.is_(None),
            Project.health.in_(["at_risk", "critical"]),
            Project.status.notin_(["completed"]),
        ).limit(10)
    ).all()
    if at_risk:
        signals.append(
            {
                "kind": "projects_at_risk",
                "severity": "critical" if any(p.health == "critical" for p in at_risk) else "warning",
                "fact": f"{len(at_risk)} project(s) are at risk: "
                + ", ".join(p.name for p in at_risk[:5]) + ".",
                "data": {
                    "projects": [
                        {"id": str(p.id), "name": p.name, "health": p.health} for p in at_risk
                    ]
                },
            }
        )

    stale_cutoff = utcnow() - timedelta(days=7)
    stale_leads = db.scalar(
        select(func.count(Lead.id)).where(
            Lead.organization_id == org_id,
            Lead.deleted_at.is_(None),
            Lead.status.notin_(["won", "lost"]),
            (Lead.last_activity_at.is_(None)) | (Lead.last_activity_at < stale_cutoff),
        )
    ) or 0
    if stale_leads:
        signals.append(
            {
                "kind": "stale_leads",
                "severity": "warning",
                "fact": f"{stale_leads} open lead(s) have had no follow-up for more than 7 days.",
                "data": {"count": stale_leads, "days": 7},
            }
        )

    if metrics["overdue_invoices"]:
        signals.append(
            {
                "kind": "overdue_invoices",
                "severity": "warning",
                "fact": (
                    f"{metrics['overdue_invoices']} invoice(s) are overdue with "
                    f"{metrics['outstanding_amount']:.0f} outstanding in total."
                ),
                "data": {
                    "count": metrics["overdue_invoices"],
                    "outstanding": metrics["outstanding_amount"],
                },
            }
        )

    if metrics["overdue_tasks"]:
        signals.append(
            {
                "kind": "overdue_tasks",
                "severity": "info",
                "fact": f"{metrics['overdue_tasks']} task(s) across the organization are past their due date.",
                "data": {"count": metrics["overdue_tasks"]},
            }
        )
    if not signals:
        signals.append(
            {
                "kind": "all_clear",
                "severity": "positive",
                "fact": "No risk signals detected: no overdue invoices, stale leads, or at-risk projects.",
                "data": {},
            }
        )
    return signals


INSIGHTS_SYSTEM_PROMPT = (
    "You turn verified business facts into 3-6 short, actionable insights for a dashboard. "
    "You receive a JSON list of facts computed from the database. Rules:\n"
    "- Use ONLY the numbers present in the facts; never invent or extrapolate figures.\n"
    "- Each insight: one sentence of observation + one concrete recommended action.\n"
    'Respond with JSON: {"insights": [{"headline": string, "detail": string, '
    '"severity": "positive"|"info"|"warning"|"critical", "kind": string}]}'
)


def generate_insights(
    db: Session, org_id: uuid.UUID, user_id: uuid.UUID | None = None, *, use_llm: bool = True
) -> dict:
    import json

    signals = compute_signals(db, org_id)
    if not use_llm:
        return {"signals": signals, "insights": None, "narrated": False}
    try:
        provider = get_llm_provider()
        started = time.perf_counter()
        result = provider.chat(
            [
                ChatMessage(role="system", content=INSIGHTS_SYSTEM_PROMPT),
                ChatMessage(role="user", content=json.dumps(signals, default=str)),
            ],
            temperature=0.3,
            max_tokens=800,
            json_mode=True,
        )
        record_usage(
            db,
            organization_id=org_id,
            user_id=user_id,
            feature="insights",
            model=result.model,
            input_tokens=result.input_tokens,
            output_tokens=result.output_tokens,
            latency_ms=int((time.perf_counter() - started) * 1000),
        )
        from app.ai.guardrails import extract_json_object

        parsed = extract_json_object(result.content or "")
        insights = parsed.get("insights")
        if not isinstance(insights, list):
            raise ValueError("missing insights list")
        return {"signals": signals, "insights": insights, "narrated": True}
    except AIUnavailableError:
        return {"signals": signals, "insights": None, "narrated": False}
    except ValueError:
        return {"signals": signals, "insights": None, "narrated": False}
