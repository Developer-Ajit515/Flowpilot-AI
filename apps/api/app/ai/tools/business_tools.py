"""Concrete AI tools over business data.

Read tools return structured summaries scoped to the caller's org and
role (they reuse the same service-layer functions as the REST API, so
RBAC and tenant isolation are enforced in one place).

Side-effectful tools (create_task, draft_email, create_note) do NOT
mutate business data directly — they enqueue an AIAction proposal that a
human must approve.
"""
from __future__ import annotations

import uuid
from datetime import timedelta

from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import Membership
from app.core.permissions import Permission
from app.db.base import utcnow
from app.models.ai import AIAction
from app.ai.tools.registry import ToolDefinition, registry
from app.services import (
    analytics_service,
    client_service,
    invoice_service,
    lead_service,
    project_service,
    task_service,
)


def _money(value) -> float | None:
    return round(float(value), 2) if value is not None else None


# ---------------------------------------------------------------- get_leads
class GetLeadsParams(BaseModel):
    status: str | None = Field(default=None, description="Filter by lead status")
    only_stale: bool = Field(
        default=False, description="Only leads with no activity for stale_days"
    )
    stale_days: int = Field(default=7, ge=1, le=90)
    limit: int = Field(default=15, ge=1, le=50)


def get_leads(db: Session, membership: Membership, params: GetLeadsParams) -> dict:
    leads, total = lead_service.list_leads(
        db, membership, status=params.status, limit=params.limit, sort_by="last_activity_at",
        sort_dir="asc" if params.only_stale else "desc",
    )
    cutoff = utcnow() - timedelta(days=params.stale_days)
    items = []
    for lead in leads:
        last = lead.last_activity_at
        if last is not None and last.tzinfo is None:
            from datetime import timezone

            last = last.replace(tzinfo=timezone.utc)
        is_stale = last is None or last < cutoff
        if params.only_stale and not is_stale:
            continue
        score = lead_service.latest_score(db, lead.id)
        items.append(
            {
                "id": str(lead.id),
                "name": lead.name,
                "company": lead.company,
                "status": lead.status,
                "budget": _money(lead.budget),
                "source": lead.source,
                "priority": lead.priority,
                "days_since_activity": (utcnow() - last).days if last else None,
                "conversion_score": score.score if score else None,
            }
        )
    return {"total_in_org": total, "leads": items}


# ---------------------------------------------------------------- get_client
class GetClientParams(BaseModel):
    client_id: str | None = Field(default=None, description="Client UUID")
    name: str | None = Field(default=None, description="Search by name instead of id")


def get_client(db: Session, membership: Membership, params: GetClientParams) -> dict:
    client = None
    if params.client_id:
        try:
            client = client_service.get_client(db, membership, uuid.UUID(params.client_id))
        except ValueError:
            return {"error": "client_id is not a valid UUID"}
    elif params.name:
        matches, _ = client_service.list_clients(db, membership, search=params.name, limit=1)
        client = matches[0] if matches else None
    if client is None:
        return {"error": "Client not found"}
    health = client_service.client_health(db, membership, client.id)
    return {
        "id": str(client.id),
        "name": client.name,
        "company": client.company,
        "email": client.email,
        "status": client.status,
        "health": health,
    }


# ---------------------------------------------------------------- get_projects
class GetProjectsParams(BaseModel):
    status: str | None = None
    only_at_risk: bool = Field(default=False, description="Only at_risk/critical projects")
    limit: int = Field(default=15, ge=1, le=50)


def get_projects(db: Session, membership: Membership, params: GetProjectsParams) -> dict:
    projects, total = project_service.list_projects(
        db, membership, status=params.status, limit=params.limit
    )
    items = []
    for project in projects:
        if params.only_at_risk and project.health not in ("at_risk", "critical"):
            continue
        items.append(
            {
                "id": str(project.id),
                "name": project.name,
                "status": project.status,
                "health": project.health,
                "due_date": project.due_date.isoformat() if project.due_date else None,
                "health_factors": (project.health_details or {}).get("factors", []),
            }
        )
    return {"total_in_org": total, "projects": items}


# ---------------------------------------------------------------- get_tasks
class GetTasksParams(BaseModel):
    project_id: str | None = None
    only_overdue: bool = False
    status: str | None = None
    limit: int = Field(default=20, ge=1, le=50)


def get_tasks(db: Session, membership: Membership, params: GetTasksParams) -> dict:
    project_id = None
    if params.project_id:
        try:
            project_id = uuid.UUID(params.project_id)
        except ValueError:
            return {"error": "project_id is not a valid UUID"}
    tasks, total = task_service.list_tasks(
        db,
        membership,
        project_id=project_id,
        status=params.status,
        only_overdue=params.only_overdue,
        limit=params.limit,
    )
    return {
        "total": total,
        "tasks": [
            {
                "id": str(t.id),
                "title": t.title,
                "status": t.status,
                "priority": t.priority,
                "due_date": t.due_date.isoformat() if t.due_date else None,
                "is_blocked": t.is_blocked,
            }
            for t in tasks
        ],
    }


# ------------------------------------------------------ get_overdue_invoices
class GetOverdueInvoicesParams(BaseModel):
    limit: int = Field(default=20, ge=1, le=50)


def get_overdue_invoices(db: Session, membership: Membership, params: GetOverdueInvoicesParams) -> dict:
    invoices, total = invoice_service.list_invoices(
        db, membership, only_overdue=True, limit=params.limit
    )
    from app.models.crm import Client

    items = []
    today = utcnow().date()
    for invoice in invoices:
        client_name = None
        if invoice.client_id:
            client_name = db.scalar(select(Client.name).where(Client.id == invoice.client_id))
        items.append(
            {
                "id": str(invoice.id),
                "number": invoice.number,
                "client": client_name,
                "total": _money(invoice.total),
                "amount_outstanding": _money(float(invoice.total) - float(invoice.amount_paid)),
                "due_date": invoice.due_date.isoformat() if invoice.due_date else None,
                "days_overdue": (today - invoice.due_date).days if invoice.due_date else None,
                "currency": invoice.currency,
            }
        )
    return {"total": total, "overdue_invoices": items}


# -------------------------------------------------------- get_revenue_metrics
class GetRevenueMetricsParams(BaseModel):
    months: int = Field(default=6, ge=1, le=24)


def get_revenue_metrics(db: Session, membership: Membership, params: GetRevenueMetricsParams) -> dict:
    metrics = analytics_service.dashboard_metrics(db, membership.organization_id)
    series = analytics_service.revenue_over_time(db, membership.organization_id, params.months)
    return {
        "total_revenue": metrics["total_revenue"],
        "revenue_this_month": metrics["revenue_this_month"],
        "revenue_last_month": metrics["revenue_last_month"],
        "revenue_change_pct": metrics["revenue_change_pct"],
        "outstanding_amount": metrics["outstanding_amount"],
        "monthly": series,
    }


# ---------------------------------------------------------- search_documents
class SearchDocumentsParams(BaseModel):
    query: str = Field(min_length=2, max_length=500)
    top_k: int = Field(default=5, ge=1, le=10)


def search_documents(db: Session, membership: Membership, params: SearchDocumentsParams) -> dict:
    from app.ai.rag import retrieve

    chunks = retrieve(
        db,
        membership=membership,
        question=params.query,
        top_k=params.top_k,
        feature="assistant_search",
    )
    if not chunks:
        return {"results": [], "note": "No relevant document content found"}
    return {
        "results": [
            {
                "document_id": str(c.document_id),
                "document": c.document_title,
                "snippet": c.content[:400],
                "similarity": c.similarity,
            }
            for c in chunks
        ]
    }


# ------------------------------------------------------- create_task (HITL)
class CreateTaskParams(BaseModel):
    title: str = Field(min_length=1, max_length=300)
    description: str | None = Field(default=None, max_length=5000)
    project_id: str | None = None
    priority: str = Field(default="medium", pattern="^(low|medium|high)$")
    due_date: str | None = Field(default=None, description="ISO date, e.g. 2026-09-20")


def create_task_proposal(db: Session, membership: Membership, params: CreateTaskParams) -> dict:
    action = AIAction(
        organization_id=membership.organization_id,
        requested_by_id=membership.user.id,
        action_type="create_task",
        title=f"Create task: {params.title}",
        description=params.description,
        payload=params.model_dump(),
        source="assistant",
    )
    db.add(action)
    db.flush()
    return {
        "status": "pending_approval",
        "action_id": str(action.id),
        "note": "Task proposal created. It requires human approval in the AI Action Center before it is executed.",
    }


# ------------------------------------------------------- draft_email (HITL)
class DraftEmailParams(BaseModel):
    to_label: str = Field(description="Recipient description, e.g. lead or client name")
    subject: str = Field(min_length=1, max_length=200)
    body: str = Field(min_length=1, max_length=10000)
    lead_id: str | None = None
    client_id: str | None = None


def draft_email_proposal(db: Session, membership: Membership, params: DraftEmailParams) -> dict:
    action = AIAction(
        organization_id=membership.organization_id,
        requested_by_id=membership.user.id,
        action_type="send_email",
        title=f"Email draft: {params.subject}",
        description=f"To: {params.to_label}",
        payload=params.model_dump(),
        source="assistant",
    )
    db.add(action)
    db.flush()
    return {
        "status": "pending_approval",
        "action_id": str(action.id),
        "note": "Email draft saved for human review. It will not be sent without approval.",
    }


# --------------------------------------------------------- create_note (HITL-free, low risk)
class CreateNoteParams(BaseModel):
    lead_id: str = Field(description="Lead UUID the note belongs to")
    content: str = Field(min_length=1, max_length=5000)


def create_note(db: Session, membership: Membership, params: CreateNoteParams) -> dict:
    from app.schemas.crm import LeadActivityCreate

    try:
        lead_id = uuid.UUID(params.lead_id)
    except ValueError:
        return {"error": "lead_id is not a valid UUID"}
    activity = lead_service.add_activity(
        db, membership, lead_id, LeadActivityCreate(kind="note", content=params.content)
    )
    return {"status": "created", "activity_id": str(activity.id)}


def register_all() -> None:
    registry.register(
        ToolDefinition(
            name="get_leads",
            description=(
                "List the organization's leads with status, budget, staleness and conversion "
                "scores. Use only_stale=true to find leads needing follow-up."
            ),
            params_model=GetLeadsParams,
            permission=Permission.LEADS_READ,
            handler=get_leads,
        )
    )
    registry.register(
        ToolDefinition(
            name="get_client",
            description="Fetch one client (by id or name) with computed health status.",
            params_model=GetClientParams,
            permission=Permission.CLIENTS_READ,
            handler=get_client,
        )
    )
    registry.register(
        ToolDefinition(
            name="get_projects",
            description="List projects with health status. Use only_at_risk=true to find risky projects.",
            params_model=GetProjectsParams,
            permission=Permission.PROJECTS_READ,
            handler=get_projects,
        )
    )
    registry.register(
        ToolDefinition(
            name="get_tasks",
            description="List tasks, optionally filtered to a project, a status, or only overdue ones.",
            params_model=GetTasksParams,
            permission=Permission.TASKS_READ,
            handler=get_tasks,
        )
    )
    registry.register(
        ToolDefinition(
            name="get_overdue_invoices",
            description="List overdue invoices with client, amount outstanding and days overdue.",
            params_model=GetOverdueInvoicesParams,
            permission=Permission.INVOICES_READ,
            handler=get_overdue_invoices,
        )
    )
    registry.register(
        ToolDefinition(
            name="get_revenue_metrics",
            description="Revenue metrics: totals, month-over-month change, outstanding amount, monthly series.",
            params_model=GetRevenueMetricsParams,
            permission=Permission.ANALYTICS_VIEW,
            handler=get_revenue_metrics,
        )
    )
    registry.register(
        ToolDefinition(
            name="search_documents",
            description=(
                "Semantic search over the organization's uploaded documents (contracts, "
                "policies). Returns text snippets with sources."
            ),
            params_model=SearchDocumentsParams,
            permission=Permission.DOCUMENTS_READ,
            handler=search_documents,
        )
    )
    registry.register(
        ToolDefinition(
            name="create_task",
            description=(
                "Propose creating a task. The proposal goes to the AI Action Center for human "
                "approval — it does not create the task immediately."
            ),
            params_model=CreateTaskParams,
            permission=Permission.TASKS_WRITE,
            handler=create_task_proposal,
            side_effect=True,
        )
    )
    registry.register(
        ToolDefinition(
            name="draft_email",
            description=(
                "Draft an email for human review. The draft is stored as a pending action and "
                "is never sent automatically."
            ),
            params_model=DraftEmailParams,
            permission=Permission.AI_USE,
            handler=draft_email_proposal,
            side_effect=True,
        )
    )
    registry.register(
        ToolDefinition(
            name="create_note",
            description="Add a note to a lead's activity timeline.",
            params_model=CreateNoteParams,
            permission=Permission.LEADS_WRITE,
            handler=create_note,
            side_effect=True,
        )
    )


register_all()
