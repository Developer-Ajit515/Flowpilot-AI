"""Background tasks: document processing, maintenance, automation.

Each task opens its own DB session and commits/rolls back atomically.
Registered both as plain functions (eager mode) and Celery tasks.
"""
from __future__ import annotations

import uuid

from app.core.logging import get_logger
from app.db.session import get_session_factory

logger = get_logger("worker")

try:  # Celery task registration is optional (eager mode has no Celery).
    from app.workers.celery_app import celery_app

    _celery_task = celery_app.task
except Exception:  # pragma: no cover
    def _celery_task(*dargs, **dkwargs):
        def wrap(fn):
            return fn

        if dargs and callable(dargs[0]):
            return dargs[0]
        return wrap


@_celery_task(name="app.workers.tasks.process_document")
def process_document(document_id: str) -> None:
    """Extraction -> cleaning -> chunking -> embeddings -> ready."""
    from app.services import document_service

    session = get_session_factory()()
    try:
        document_service.process_document_pipeline(session, uuid.UUID(document_id))
        session.commit()
    except Exception:
        session.rollback()
        logger.exception("document_processing_failed", document_id=document_id)
        raise
    finally:
        session.close()


@_celery_task(name="app.workers.tasks.run_periodic_maintenance")
def run_periodic_maintenance() -> None:
    """Hourly: mark overdue invoices and refresh project health."""
    from sqlalchemy import select

    from app.models.project import Project
    from app.services import invoice_service, project_service

    session = get_session_factory()()
    try:
        flipped = invoice_service.mark_overdue_invoices(session)
        projects = session.scalars(
            select(Project).where(Project.deleted_at.is_(None), Project.status != "completed")
        ).all()
        for project in projects:
            project_service.recompute_health(session, project)
        session.commit()
        logger.info("maintenance_done", invoices_flipped=flipped, projects_refreshed=len(projects))
    except Exception:
        session.rollback()
        logger.exception("maintenance_failed")
        raise
    finally:
        session.close()


@_celery_task(name="app.workers.tasks.run_automation_rules_all")
def run_automation_rules_all() -> None:
    from sqlalchemy import select

    from app.models.automation import AutomationRule
    from app.services import automation_service

    session = get_session_factory()()
    try:
        rules = session.scalars(
            select(AutomationRule).where(AutomationRule.is_enabled.is_(True))
        ).all()
        for rule in rules:
            automation_service.run_rule(session, rule)
        session.commit()
    except Exception:
        session.rollback()
        logger.exception("automation_run_failed")
        raise
    finally:
        session.close()
