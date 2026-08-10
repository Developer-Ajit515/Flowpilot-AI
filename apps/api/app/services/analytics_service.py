"""Business analytics computed from live database queries.

Nothing in this module is hardcoded: every metric is an aggregate over
the organization's actual rows.
"""
import uuid
from datetime import date, timedelta

from sqlalchemy import case, func, select
from sqlalchemy.orm import Session

from app.db.base import utcnow
from app.models.crm import Client, Lead
from app.models.invoice import Invoice, Payment
from app.models.project import Project, Task


def _month_start(d: date) -> date:
    return d.replace(day=1)


def _shift_month(d: date, months: int) -> date:
    month_index = d.year * 12 + (d.month - 1) + months
    return date(month_index // 12, month_index % 12 + 1, 1)


def dashboard_metrics(db: Session, org_id: uuid.UUID) -> dict:
    today = utcnow().date()
    this_month = _month_start(today)
    last_month = _shift_month(this_month, -1)

    total_revenue = float(
        db.scalar(
            select(func.coalesce(func.sum(Payment.amount), 0)).where(
                Payment.organization_id == org_id
            )
        )
        or 0
    )
    revenue_this_month = float(
        db.scalar(
            select(func.coalesce(func.sum(Payment.amount), 0)).where(
                Payment.organization_id == org_id,
                Payment.paid_at >= this_month,
            )
        )
        or 0
    )
    revenue_last_month = float(
        db.scalar(
            select(func.coalesce(func.sum(Payment.amount), 0)).where(
                Payment.organization_id == org_id,
                Payment.paid_at >= last_month,
                Payment.paid_at < this_month,
            )
        )
        or 0
    )
    active_clients = db.scalar(
        select(func.count(Client.id)).where(
            Client.organization_id == org_id, Client.deleted_at.is_(None), Client.status == "active"
        )
    ) or 0
    active_projects = db.scalar(
        select(func.count(Project.id)).where(
            Project.organization_id == org_id,
            Project.deleted_at.is_(None),
            Project.status.in_(["planning", "in_progress", "review"]),
        )
    ) or 0
    open_leads = db.scalar(
        select(func.count(Lead.id)).where(
            Lead.organization_id == org_id,
            Lead.deleted_at.is_(None),
            Lead.status.notin_(["won", "lost"]),
        )
    ) or 0
    won = db.scalar(
        select(func.count(Lead.id)).where(
            Lead.organization_id == org_id, Lead.deleted_at.is_(None), Lead.status == "won"
        )
    ) or 0
    closed = db.scalar(
        select(func.count(Lead.id)).where(
            Lead.organization_id == org_id,
            Lead.deleted_at.is_(None),
            Lead.status.in_(["won", "lost"]),
        )
    ) or 0
    outstanding = float(
        db.scalar(
            select(func.coalesce(func.sum(Invoice.total - Invoice.amount_paid), 0)).where(
                Invoice.organization_id == org_id,
                Invoice.deleted_at.is_(None),
                Invoice.status.in_(["sent", "overdue"]),
            )
        )
        or 0
    )
    overdue_invoices = db.scalar(
        select(func.count(Invoice.id)).where(
            Invoice.organization_id == org_id,
            Invoice.deleted_at.is_(None),
            Invoice.status.in_(["sent", "overdue"]),
            Invoice.due_date < today,
        )
    ) or 0
    overdue_tasks = db.scalar(
        select(func.count(Task.id)).where(
            Task.organization_id == org_id,
            Task.deleted_at.is_(None),
            Task.status != "done",
            Task.due_date < today,
        )
    ) or 0
    project_health = dict(
        db.execute(
            select(Project.health, func.count(Project.id))
            .where(
                Project.organization_id == org_id,
                Project.deleted_at.is_(None),
                Project.status.notin_(["completed"]),
                Project.health.isnot(None),
            )
            .group_by(Project.health)
        ).all()
    )

    return {
        "total_revenue": total_revenue,
        "revenue_this_month": revenue_this_month,
        "revenue_last_month": revenue_last_month,
        "revenue_change_pct": (
            round((revenue_this_month - revenue_last_month) / revenue_last_month * 100, 1)
            if revenue_last_month
            else None
        ),
        "active_clients": active_clients,
        "active_projects": active_projects,
        "open_leads": open_leads,
        "lead_conversion_rate": round(won / closed * 100, 1) if closed else None,
        "outstanding_amount": outstanding,
        "overdue_invoices": overdue_invoices,
        "overdue_tasks": overdue_tasks,
        "project_health": project_health,
    }


def revenue_over_time(db: Session, org_id: uuid.UUID, months: int = 12) -> list[dict]:
    today = utcnow().date()
    start = _shift_month(_month_start(today), -(months - 1))
    rows = db.execute(
        select(Payment.paid_at, Payment.amount).where(
            Payment.organization_id == org_id, Payment.paid_at >= start
        )
    ).all()
    buckets: dict[str, float] = {}
    cursor = start
    while cursor <= today:
        buckets[cursor.strftime("%Y-%m")] = 0.0
        cursor = _shift_month(cursor, 1)
    for paid_at, amount in rows:
        key = paid_at.strftime("%Y-%m")
        if key in buckets:
            buckets[key] += float(amount)
    return [{"month": k, "revenue": round(v, 2)} for k, v in buckets.items()]


def leads_by_source(db: Session, org_id: uuid.UUID) -> list[dict]:
    rows = db.execute(
        select(func.coalesce(Lead.source, "unknown"), func.count(Lead.id))
        .where(Lead.organization_id == org_id, Lead.deleted_at.is_(None))
        .group_by(func.coalesce(Lead.source, "unknown"))
        .order_by(func.count(Lead.id).desc())
    ).all()
    return [{"source": source, "count": count} for source, count in rows]


def lead_funnel(db: Session, org_id: uuid.UUID) -> list[dict]:
    rows = dict(
        db.execute(
            select(Lead.status, func.count(Lead.id))
            .where(Lead.organization_id == org_id, Lead.deleted_at.is_(None))
            .group_by(Lead.status)
        ).all()
    )
    order = ["new", "contacted", "qualified", "proposal", "negotiation", "won", "lost"]
    return [{"status": s, "count": rows.get(s, 0)} for s in order]


def project_status_breakdown(db: Session, org_id: uuid.UUID) -> list[dict]:
    rows = db.execute(
        select(Project.status, func.count(Project.id))
        .where(Project.organization_id == org_id, Project.deleted_at.is_(None))
        .group_by(Project.status)
    ).all()
    return [{"status": s, "count": c} for s, c in rows]


def invoice_status_breakdown(db: Session, org_id: uuid.UUID) -> list[dict]:
    rows = db.execute(
        select(Invoice.status, func.count(Invoice.id), func.coalesce(func.sum(Invoice.total), 0))
        .where(Invoice.organization_id == org_id, Invoice.deleted_at.is_(None))
        .group_by(Invoice.status)
    ).all()
    return [{"status": s, "count": c, "amount": float(a)} for s, c, a in rows]


def team_productivity(db: Session, org_id: uuid.UUID, days: int = 30) -> list[dict]:
    from app.models.user import User

    cutoff = utcnow() - timedelta(days=days)
    rows = db.execute(
        select(
            User.full_name,
            func.count(Task.id),
            func.sum(case((Task.status == "done", 1), else_=0)),
        )
        .join(User, Task.assignee_id == User.id)
        .where(
            Task.organization_id == org_id,
            Task.deleted_at.is_(None),
            Task.updated_at >= cutoff,
        )
        .group_by(User.full_name)
        .order_by(func.count(Task.id).desc())
        .limit(10)
    ).all()
    return [
        {"name": name, "tasks_touched": int(total), "tasks_completed": int(done or 0)}
        for name, total, done in rows
    ]


def full_analytics(db: Session, org_id: uuid.UUID) -> dict:
    metrics = dashboard_metrics(db, org_id)
    deal_sizes = db.execute(
        select(func.avg(Lead.budget)).where(
            Lead.organization_id == org_id, Lead.status == "won", Lead.budget.isnot(None)
        )
    ).scalar()
    completed_projects = db.scalar(
        select(func.count(Project.id)).where(
            Project.organization_id == org_id,
            Project.deleted_at.is_(None),
            Project.status == "completed",
        )
    ) or 0
    total_projects = db.scalar(
        select(func.count(Project.id)).where(
            Project.organization_id == org_id, Project.deleted_at.is_(None)
        )
    ) or 0
    return {
        **metrics,
        "average_deal_size": round(float(deal_sizes), 2) if deal_sizes else None,
        "project_completion_rate": (
            round(completed_projects / total_projects * 100, 1) if total_projects else None
        ),
        "revenue_over_time": revenue_over_time(db, org_id),
        "leads_by_source": leads_by_source(db, org_id),
        "lead_funnel": lead_funnel(db, org_id),
        "project_status": project_status_breakdown(db, org_id),
        "invoice_status": invoice_status_breakdown(db, org_id),
        "team_productivity": team_productivity(db, org_id),
    }
