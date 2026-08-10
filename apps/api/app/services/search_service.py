"""Global search across structured records.

Uses PostgreSQL full-text search (to_tsvector/plainto_tsquery) on
Postgres and ILIKE elsewhere. Semantic vector search is reserved for
document content (RAG); structured records use traditional search.
"""

from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.api.deps import Membership
from app.core.permissions import Permission, Role
from app.models.crm import Client, Lead
from app.models.document import Document
from app.models.invoice import Invoice
from app.models.project import Project, Task


def _text_match(columns, term: str, dialect: str):
    if dialect == "postgresql":
        from sqlalchemy import func

        vector = func.to_tsvector("english", func.coalesce(columns[0], ""))
        for column in columns[1:]:
            vector = vector.op("||")(func.to_tsvector("english", func.coalesce(column, "")))
        return or_(
            vector.op("@@")(func.plainto_tsquery("english", term)),
            *[column.ilike(f"%{term}%") for column in columns],
        )
    return or_(*[column.ilike(f"%{term}%") for column in columns])


def global_search(db: Session, membership: Membership, term: str, limit_per_type: int = 5) -> list[dict]:
    term = term.strip()
    if len(term) < 2:
        return []
    dialect = db.bind.dialect.name
    results: list[dict] = []
    org_id = membership.organization_id

    if membership.has(Permission.LEADS_READ) and membership.role != Role.CLIENT:
        leads = db.scalars(
            select(Lead)
            .where(
                Lead.organization_id == org_id,
                Lead.deleted_at.is_(None),
                _text_match([Lead.name, Lead.company, Lead.email], term, dialect),
            )
            .limit(limit_per_type)
        ).all()
        results += [
            {
                "type": "lead",
                "id": lead.id,
                "title": lead.name,
                "subtitle": lead.company or lead.status,
                "url": f"/leads/{lead.id}",
            }
            for lead in leads
        ]

    if membership.has(Permission.CLIENTS_READ) and membership.role != Role.CLIENT:
        clients = db.scalars(
            select(Client)
            .where(
                Client.organization_id == org_id,
                Client.deleted_at.is_(None),
                _text_match([Client.name, Client.company], term, dialect),
            )
            .limit(limit_per_type)
        ).all()
        results += [
            {
                "type": "client",
                "id": client.id,
                "title": client.name,
                "subtitle": client.company,
                "url": f"/clients/{client.id}",
            }
            for client in clients
        ]

    if membership.has(Permission.PROJECTS_READ):
        query = select(Project).where(
            Project.organization_id == org_id,
            Project.deleted_at.is_(None),
            _text_match([Project.name, Project.description], term, dialect),
        )
        if membership.role == Role.CLIENT:
            query = query.where(Project.client_id == membership.client_id)
        projects = db.scalars(query.limit(limit_per_type)).all()
        results += [
            {
                "type": "project",
                "id": project.id,
                "title": project.name,
                "subtitle": project.status,
                "url": f"/projects/{project.id}",
            }
            for project in projects
        ]

    if membership.has(Permission.TASKS_READ) and membership.role != Role.CLIENT:
        tasks = db.scalars(
            select(Task)
            .where(
                Task.organization_id == org_id,
                Task.deleted_at.is_(None),
                _text_match([Task.title], term, dialect),
            )
            .limit(limit_per_type)
        ).all()
        results += [
            {
                "type": "task",
                "id": task.id,
                "title": task.title,
                "subtitle": task.status,
                "url": f"/tasks?task={task.id}",
            }
            for task in tasks
        ]

    if membership.has(Permission.DOCUMENTS_READ):
        query = select(Document).where(
            Document.organization_id == org_id,
            Document.deleted_at.is_(None),
            _text_match([Document.title, Document.filename], term, dialect),
        )
        if membership.role == Role.CLIENT:
            query = query.where(
                Document.client_id == membership.client_id, Document.is_client_visible.is_(True)
            )
        documents = db.scalars(query.limit(limit_per_type)).all()
        results += [
            {
                "type": "document",
                "id": document.id,
                "title": document.title,
                "subtitle": document.status,
                "url": f"/documents/{document.id}",
            }
            for document in documents
        ]

    if membership.has(Permission.INVOICES_READ):
        query = select(Invoice).where(
            Invoice.organization_id == org_id,
            Invoice.deleted_at.is_(None),
            _text_match([Invoice.number, Invoice.notes], term, dialect),
        )
        if membership.role == Role.CLIENT:
            query = query.where(Invoice.client_id == membership.client_id)
        invoices = db.scalars(query.limit(limit_per_type)).all()
        results += [
            {
                "type": "invoice",
                "id": invoice.id,
                "title": invoice.number,
                "subtitle": invoice.status,
                "url": f"/invoices/{invoice.id}",
            }
            for invoice in invoices
        ]
    return results
