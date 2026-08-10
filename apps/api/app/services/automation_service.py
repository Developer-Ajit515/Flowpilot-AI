"""Workflow automation engine.

Rules are declarative (trigger + conditions + action). run_rule()
evaluates a rule against live data; matching entities produce either
notifications or pending AI Actions (never silent side effects when
requires_approval is set).
"""
from __future__ import annotations

import uuid
from datetime import timedelta, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.permissions import Role
from app.db.base import utcnow
from app.models.ai import AIAction
from app.models.automation import AutomationRule, AutomationRun
from app.models.crm import Lead
from app.models.invoice import Invoice
from app.models.organization import OrganizationMember
from app.models.project import Project


def _org_managers(db: Session, organization_id: uuid.UUID) -> list[uuid.UUID]:
    return list(
        db.scalars(
            select(OrganizationMember.user_id).where(
                OrganizationMember.organization_id == organization_id,
                OrganizationMember.role.in_(
                    [Role.OWNER.value, Role.ADMIN.value, Role.MANAGER.value]
                ),
            )
        ).all()
    )


def _match_lead_inactive(db: Session, rule: AutomationRule) -> list[Lead]:
    days = int(rule.conditions.get("days_inactive", 7))
    status = rule.conditions.get("lead_status")
    cutoff = utcnow() - timedelta(days=days)
    query = select(Lead).where(
        Lead.organization_id == rule.organization_id,
        Lead.deleted_at.is_(None),
        Lead.status.notin_(["won", "lost"]),
    )
    if status:
        query = query.where(Lead.status == status)
    leads = db.scalars(query).all()
    matched = []
    for lead in leads:
        last = lead.last_activity_at or lead.created_at
        if last is not None and last.tzinfo is None:
            last = last.replace(tzinfo=timezone.utc)
        if last is None or last < cutoff:
            matched.append(lead)
    return matched


def _match_invoice_overdue(db: Session, rule: AutomationRule) -> list[Invoice]:
    min_days = int(rule.conditions.get("min_days_overdue", 1))
    cutoff = utcnow().date() - timedelta(days=min_days - 1)
    return list(
        db.scalars(
            select(Invoice).where(
                Invoice.organization_id == rule.organization_id,
                Invoice.deleted_at.is_(None),
                Invoice.status.in_(["sent", "overdue"]),
                Invoice.due_date < cutoff,
            )
        ).all()
    )


def _match_project_critical(db: Session, rule: AutomationRule) -> list[Project]:
    healths = rule.conditions.get("health_levels", ["critical"])
    return list(
        db.scalars(
            select(Project).where(
                Project.organization_id == rule.organization_id,
                Project.deleted_at.is_(None),
                Project.status.notin_(["completed"]),
                Project.health.in_(healths),
            )
        ).all()
    )


def _already_pending(db: Session, org_id: uuid.UUID, action_type: str, entity_key: str) -> bool:
    """Avoid duplicate pending proposals for the same entity."""
    pending = db.scalars(
        select(AIAction).where(
            AIAction.organization_id == org_id,
            AIAction.action_type == action_type,
            AIAction.status == "pending",
            AIAction.source == "automation",
        )
    ).all()
    return any((a.payload or {}).get("entity_key") == entity_key for a in pending)


def run_rule(db: Session, rule: AutomationRule) -> AutomationRun:
    from app.services import notification_service

    matched_entities: list = []
    detail: dict = {"created_actions": 0, "notifications": 0}
    try:
        if rule.trigger == "lead_inactive":
            matched_entities = _match_lead_inactive(db, rule)
        elif rule.trigger == "invoice_overdue":
            matched_entities = _match_invoice_overdue(db, rule)
        elif rule.trigger == "project_critical":
            matched_entities = _match_project_critical(db, rule)

        for entity in matched_entities:
            if rule.action == "draft_followup_email" and isinstance(entity, Lead):
                key = f"lead:{entity.id}"
                if _already_pending(db, rule.organization_id, "send_email", key):
                    continue
                db.add(
                    AIAction(
                        organization_id=rule.organization_id,
                        action_type="send_email",
                        title=f"Follow-up draft for lead: {entity.name}",
                        description=(
                            f"Automation rule '{rule.name}' matched: lead inactive. "
                            "Review and approve to move the draft to the outbox."
                        ),
                        payload={
                            "entity_key": key,
                            "to_label": entity.name,
                            "lead_id": str(entity.id),
                            "subject": f"Following up on your project inquiry, {entity.name.split()[0]}",
                            "body": (
                                f"Hi {entity.name.split()[0]},\n\n"
                                "I wanted to follow up on our recent conversation about your project. "
                                "Do you have any questions I can answer, or would a quick call help?\n\n"
                                "Best regards"
                            ),
                        },
                        source="automation",
                    )
                )
                detail["created_actions"] += 1
            elif rule.action == "draft_payment_reminder" and isinstance(entity, Invoice):
                key = f"invoice:{entity.id}"
                if _already_pending(db, rule.organization_id, "send_email", key):
                    continue
                outstanding = float(entity.total) - float(entity.amount_paid)
                db.add(
                    AIAction(
                        organization_id=rule.organization_id,
                        action_type="send_email",
                        title=f"Payment reminder for invoice {entity.number}",
                        description=f"Automation rule '{rule.name}' matched: invoice overdue.",
                        payload={
                            "entity_key": key,
                            "to_label": f"Client of invoice {entity.number}",
                            "invoice_id": str(entity.id),
                            "subject": f"Payment reminder: invoice {entity.number}",
                            "body": (
                                f"Hello,\n\nThis is a friendly reminder that invoice {entity.number} "
                                f"({entity.currency} {outstanding:,.2f} outstanding) was due on "
                                f"{entity.due_date}. Please let us know when we can expect payment.\n\n"
                                "Thank you"
                            ),
                        },
                        source="automation",
                    )
                )
                detail["created_actions"] += 1
            elif rule.action == "notify_manager":
                label = getattr(entity, "name", None) or getattr(entity, "number", str(entity))
                for user_id in _org_managers(db, rule.organization_id):
                    notification_service.notify(
                        db,
                        organization_id=rule.organization_id,
                        user_id=user_id,
                        kind="automation_alert",
                        title=f"Automation: {rule.name}",
                        body=f"Matched: {label}",
                        link="/automation",
                    )
                    detail["notifications"] += 1

        run = AutomationRun(
            rule_id=rule.id,
            organization_id=rule.organization_id,
            status="matched" if matched_entities else "no_match",
            matched_count=len(matched_entities),
            detail=detail,
        )
    except Exception as exc:
        run = AutomationRun(
            rule_id=rule.id,
            organization_id=rule.organization_id,
            status="error",
            matched_count=0,
            detail={"error": str(exc)[:500]},
        )
    rule.last_run_at = utcnow()
    db.add(run)
    db.flush()
    return run
