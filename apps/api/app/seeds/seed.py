"""Realistic demo seed data.

Run:  python -m app.seeds.seed

Creates 5 organizations. The primary demo org ("Brightline Studio", a
digital agency) is fully populated: members of every role, 25 leads,
12 clients, 8 projects, 60+ tasks, invoices with payment history,
documents, automation rules, and a trained lead-scoring model with
scores for open leads.

Documents are embedded + RAG-ready only when an embedding provider is
configured (LLM_API_KEY); otherwise they are stored unprocessed and the
UI explains how to enable AI. No AI output is ever fabricated.

Demo credentials: demo@flowpilot.ai / DemoPass123!
"""
from __future__ import annotations

import random
import uuid
from datetime import datetime, timedelta, timezone
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.errors import AIUnavailableError, BadRequestError
from app.core.permissions import Role
from app.core.security import hash_password
from app.db.base import Base
from app.db.session import get_engine, get_session_factory
from app.models.automation import AutomationRule
from app.models.crm import Client, ClientContact, Lead, LeadActivity
from app.models.document import Document, DocumentStatus
from app.models.invoice import Invoice, InvoiceItem, Payment
from app.models.organization import Organization, OrganizationMember, Subscription
from app.models.project import Project, ProjectMember, Task
from app.models.user import User
from app.services import document_service, project_service
from app.storage.base import get_storage

rng = random.Random(20260810)
NOW = datetime.now(timezone.utc)
TODAY = NOW.date()

FIRST_NAMES = [
    "Aarav", "Diya", "Rohan", "Meera", "Kabir", "Ananya", "Vikram", "Sara",
    "Dev", "Nisha", "Arjun", "Priya", "Rahul", "Tara", "Nikhil", "Isha",
]
LAST_NAMES = [
    "Sharma", "Patel", "Iyer", "Khan", "Mehta", "Reddy", "Kapoor", "Das",
    "Joshi", "Nair", "Bose", "Gupta",
]
COMPANIES = [
    "Northwind Retail", "Zenith Health", "Cascade Logistics", "Lumen Media",
    "Vertex Finance", "Aurora Foods", "Pinnacle Realty", "Nimbus Software",
    "Harbor Travel", "Solstice Energy", "Crestline Auto", "Meridian Legal",
    "Bluepeak Fitness", "Orchid Beauty", "Stonebridge Education", "Velo Sports",
    "Juniper Interiors", "Quantum Analytics", "Riverstone Hotels", "Falcon Security",
    "Maple & Main Cafe", "Trident Marine", "Copperfield Books", "Skyline Events",
    "Everest Pharma",
]
SOURCES = ["referral", "website", "ads", "outbound", "event"]
INDUSTRIES = ["retail", "healthcare", "logistics", "media", "finance", "food", "real_estate", "software"]


def _person_name(i: int) -> str:
    return f"{FIRST_NAMES[i % len(FIRST_NAMES)]} {LAST_NAMES[(i * 7) % len(LAST_NAMES)]}"


def _dt(days_ago: int) -> datetime:
    return NOW - timedelta(days=days_ago, hours=rng.randint(0, 12))


CONTRACT_TEMPLATE = """Master Services Agreement — {client}

1. Scope of Work
{vendor} will provide {scope} including design, development, and monthly reporting.

2. Payment Terms
Payment terms for {client} are Net {net} days from the invoice date. A late fee of
1.5 percent per month applies to overdue balances. All invoices are issued monthly
in {currency}.

3. Termination
Either party may terminate this agreement with {notice} days written notice. Upon
termination, all outstanding invoices become due immediately.

4. Confidentiality
Both parties agree to protect confidential information for a period of three years
after termination.

5. Refund Policy
Deposits are non-refundable once discovery has started. Unused retainer hours may
be refunded within 30 days of cancellation.
"""

PROPOSAL_TEMPLATE = """Project Proposal — {project} for {client}

Overview
{vendor} proposes to deliver {project} over {weeks} weeks with a dedicated team of
{team} specialists.

Budget
The total budget is {currency} {budget:,} split across {milestones} milestones.
Fifty percent is due at kickoff and the remainder on delivery.

Timeline
Kickoff within one week of signature. Weekly progress demos every Friday.

Success Criteria
Launch on schedule, Core Web Vitals in the green, and a 20 percent improvement in
conversion rate within the first quarter after launch.
"""


def seed_demo_org(db: Session) -> None:
    org = Organization(
        name="Brightline Studio",
        slug="brightline-studio",
        industry="digital_agency",
        currency="INR",
    )
    db.add(org)
    db.flush()
    db.add(Subscription(organization_id=org.id, plan="professional", status="active"))

    # ----- users / members -----
    def add_user(email: str, name: str, role: Role, title: str, client_id=None) -> User:
        user = User(
            email=email,
            full_name=name,
            hashed_password=hash_password("DemoPass123!"),
            is_email_verified=True,
        )
        db.add(user)
        db.flush()
        db.add(
            OrganizationMember(
                organization_id=org.id, user_id=user.id, role=role.value, title=title,
                client_id=client_id,
            )
        )
        return user

    owner = add_user("demo@flowpilot.ai", "Aisha Verma", Role.OWNER, "Founder & CEO")
    admin = add_user("liam@brightline.example", "Liam D'Souza", Role.ADMIN, "Operations Lead")
    managers = [
        add_user("maya@brightline.example", "Maya Krishnan", Role.MANAGER, "Delivery Manager"),
        add_user("jordan@brightline.example", "Jordan Fernandes", Role.MANAGER, "Account Manager"),
    ]
    employees = [
        add_user(f"emp{i}@brightline.example", _person_name(i + 3), Role.EMPLOYEE, title)
        for i, title in enumerate(
            ["Senior Designer", "Frontend Engineer", "Backend Engineer", "Content Strategist",
             "QA Analyst", "Motion Designer", "SEO Specialist"]
        )
    ]
    team = [owner, admin, *managers, *employees]

    # ----- clients -----
    clients: list[Client] = []
    for i in range(12):
        client = Client(
            organization_id=org.id,
            name=COMPANIES[i],
            company=COMPANIES[i],
            email=f"contact@{COMPANIES[i].split()[0].lower()}.example",
            phone=f"+91 98{rng.randint(10000000, 99999999)}",
            website=f"https://{COMPANIES[i].split()[0].lower()}.example",
            industry=INDUSTRIES[i % len(INDUSTRIES)],
            status="active" if i < 10 else "inactive",
        )
        db.add(client)
        db.flush()
        db.add(
            ClientContact(
                client_id=client.id,
                name=_person_name(i),
                email=f"{FIRST_NAMES[i % len(FIRST_NAMES)].lower()}@{COMPANIES[i].split()[0].lower()}.example",
                title="Marketing Director" if i % 2 else "CEO",
                is_primary=True,
            )
        )
        clients.append(client)

    # Portal login for the first client.
    add_user(
        "client@northwind.example", "Nandini Rao", Role.CLIENT, "Client", client_id=clients[0].id
    )

    # ----- leads (50): 20 open + 30 closed (ML training labels) -----
    lead_names = [_person_name(i + 20) for i in range(50)]
    open_statuses = ["new", "contacted", "qualified", "proposal", "negotiation"]
    for i in range(50):
        is_closed = i >= 20  # 30 closed leads -> training labels
        strong = i % 2 == 0
        status = (
            ("won" if (strong and rng.random() < 0.8) or (not strong and rng.random() < 0.2) else "lost")
            if is_closed
            else open_statuses[i % len(open_statuses)]
        )
        created_days_ago = rng.randint(20, 180) if is_closed else rng.randint(2, 45)
        last_activity_days = rng.randint(0, 15) if not is_closed else rng.randint(5, 60)
        lead = Lead(
            organization_id=org.id,
            name=lead_names[i],
            company=f"{COMPANIES[(i + 12) % len(COMPANIES)]}",
            email=f"lead{i}@example.com",
            phone=f"+91 97{rng.randint(10000000, 99999999)}",
            source="referral" if strong else rng.choice(SOURCES),
            budget=round(rng.uniform(120000, 900000) if strong else rng.uniform(15000, 120000), 2),
            company_size=rng.randint(40, 400) if strong else rng.randint(2, 40),
            industry=rng.choice(INDUSTRIES),
            requirements=rng.choice(
                [
                    "Complete website redesign with a headless CMS and multilingual support.",
                    "Performance marketing landing pages plus monthly SEO retainer.",
                    "Mobile app UI overhaul and design system for the product team.",
                    "Brand identity refresh, packaging design and launch campaign.",
                    "E-commerce migration to a modern stack with analytics dashboards.",
                ]
            ),
            priority="high" if strong else rng.choice(["low", "medium"]),
            urgency="high" if strong else rng.choice(["low", "medium"]),
            status=status,
            assigned_to_id=rng.choice(managers + employees[:3]).id,
            expected_close_date=TODAY + timedelta(days=rng.randint(7, 60)) if not is_closed else None,
            created_at=_dt(created_days_ago),
            last_activity_at=_dt(last_activity_days),
        )
        db.add(lead)
        db.flush()
        for k in range(rng.randint(1, 6 if strong else 3)):
            db.add(
                LeadActivity(
                    lead_id=lead.id,
                    organization_id=org.id,
                    actor_id=rng.choice(team).id,
                    kind=rng.choice(["note", "call", "email", "meeting"]),
                    content=rng.choice(
                        [
                            "Intro call — walked through portfolio and pricing bands.",
                            "Sent the proposal deck and case studies.",
                            "They asked for a revised timeline; sounds promising.",
                            "Waiting on budget sign-off from their CFO.",
                            "Discovery workshop scheduled for next week.",
                        ]
                    ),
                    created_at=_dt(rng.randint(0, created_days_ago)),
                )
            )

    # ----- projects (8) + tasks -----
    project_specs = [
        ("Northwind E-commerce Replatform", 0, "in_progress", 45, -10),
        ("Zenith Patient Portal UX", 1, "in_progress", 30, 12),
        ("Cascade Fleet Dashboard", 2, "in_progress", 60, 25),
        ("Lumen Brand Refresh", 3, "review", 20, 6),
        ("Vertex Investor Microsite", 4, "planning", 15, 40),
        ("Aurora Loyalty App", 5, "in_progress", 90, -3),
        ("Pinnacle Listings Revamp", 6, "completed", 0, -20),
        ("Nimbus Docs Portal", 7, "on_hold", 10, 30),
    ]
    task_titles = [
        "Design homepage hero", "Set up CI pipeline", "Migrate product catalog",
        "Write onboarding copy", "QA regression pass", "Implement checkout flow",
        "Accessibility audit", "Configure analytics events", "Design email templates",
        "API integration for inventory", "Load testing", "Client review session",
        "Content migration", "Set up staging environment", "Payment gateway integration",
    ]
    projects: list[Project] = []
    for name, client_index, status, budget_k, due_in_days in project_specs:
        project = Project(
            organization_id=org.id,
            client_id=clients[client_index].id,
            name=name,
            description=f"{name} for {clients[client_index].name}.",
            status=status,
            budget=budget_k * 10000,
            start_date=TODAY - timedelta(days=rng.randint(30, 90)),
            due_date=TODAY + timedelta(days=due_in_days),
            completed_at=NOW - timedelta(days=20) if status == "completed" else None,
        )
        db.add(project)
        db.flush()
        members = rng.sample(employees, k=3) + [rng.choice(managers)]
        for member in members:
            db.add(ProjectMember(project_id=project.id, user_id=member.id))
        task_count = rng.randint(7, 10)
        for t in range(task_count):
            if status == "completed":
                task_status = "done"
            else:
                task_status = rng.choices(
                    ["done", "in_progress", "todo", "review"], weights=[4, 3, 4, 1]
                )[0]
            due_offset = rng.randint(-12, 21)
            task = Task(
                organization_id=org.id,
                project_id=project.id,
                title=f"{task_titles[(t * 3 + client_index) % len(task_titles)]}",
                description="See project brief for acceptance criteria.",
                status=task_status,
                priority=rng.choice(["low", "medium", "high"]),
                assignee_id=rng.choice(members).id,
                due_date=TODAY + timedelta(days=due_offset),
                completed_at=NOW - timedelta(days=rng.randint(1, 15)) if task_status == "done" else None,
                is_blocked=(task_status != "done" and rng.random() < 0.08),
                blocked_reason="Waiting on client assets" if rng.random() < 0.5 else None,
                created_at=_dt(rng.randint(5, 60)),
            )
            db.add(task)
        db.flush()
        projects.append(project)

    # ----- invoices: ~₹8.4L collected, ~₹1.8L outstanding -----
    line_items = [
        ("Discovery & strategy workshop", 40000),
        ("UX design sprint", 60000),
        ("Frontend development", 90000),
        ("Backend development", 110000),
        ("Monthly retainer — growth", 45000),
        ("Content & SEO package", 35000),
        ("QA & launch support", 30000),
    ]
    invoice_counter = 0

    def make_invoice(client, project, *, total_target, status, due_offset_days, paid_fraction):
        nonlocal invoice_counter
        invoice_counter += 1
        items = []
        remaining = total_target
        while remaining > 0:
            desc, price = rng.choice(line_items)
            price = min(price, remaining)
            items.append((desc, price))
            remaining -= price
        subtotal = sum(p for _, p in items)
        invoice = Invoice(
            organization_id=org.id,
            client_id=client.id,
            project_id=project.id if project else None,
            number=f"INV-{invoice_counter:04d}",
            status=status,
            currency="INR",
            issue_date=TODAY + timedelta(days=due_offset_days - 30),
            due_date=TODAY + timedelta(days=due_offset_days),
            tax_rate=18,
            subtotal=subtotal,
            total=Decimal(str(subtotal)) * Decimal("1.18"),
            notes="Thank you for your business. Payment via bank transfer or UPI.",
        )
        db.add(invoice)
        db.flush()
        for position, (desc, price) in enumerate(items):
            db.add(
                InvoiceItem(
                    invoice_id=invoice.id, position=position, description=desc,
                    quantity=1, unit_price=price, amount=price,
                )
            )
        if paid_fraction > 0:
            amount = float(invoice.total) * paid_fraction
            paid_at = NOW - timedelta(days=max(1, -due_offset_days + rng.randint(-20, 5)))
            db.add(
                Payment(
                    invoice_id=invoice.id, organization_id=org.id, amount=round(amount, 2),
                    method=rng.choice(["bank_transfer", "upi", "card"]),
                    reference=f"TXN{rng.randint(100000, 999999)}",
                    paid_at=paid_at,
                )
            )
            invoice.amount_paid = round(amount, 2)
            if paid_fraction >= 1:
                invoice.paid_at = paid_at
        return invoice

    # Paid invoices spread over recent months (revenue history).
    for i in range(7):
        make_invoice(
            clients[i % 6], projects[i % len(projects)],
            total_target=rng.choice([90000, 100000, 120000]),
            status="paid", due_offset_days=-(15 + i * 12), paid_fraction=1.0,
        )
    # Outstanding: sent + overdue.
    make_invoice(clients[0], projects[0], total_target=90000, status="overdue",
                 due_offset_days=-18, paid_fraction=0.0)
    make_invoice(clients[5], projects[5], total_target=60000, status="overdue",
                 due_offset_days=-9, paid_fraction=0.0)
    make_invoice(clients[2], projects[2], total_target=80000, status="sent",
                 due_offset_days=12, paid_fraction=0.0)
    make_invoice(clients[3], projects[3], total_target=50000, status="sent",
                 due_offset_days=20, paid_fraction=0.5)

    # ----- documents (contracts + proposals) -----
    storage = get_storage()
    for i, client in enumerate(clients[:8]):
        for kind, template in (("Contract", CONTRACT_TEMPLATE), ("Proposal", PROPOSAL_TEMPLATE)):
            text = template.format(
                client=client.name,
                vendor="Brightline Studio",
                scope="web design and development services",
                net=rng.choice([15, 30, 45]),
                currency="INR",
                notice=rng.choice([30, 60]),
                project=f"{client.name.split()[0]} digital initiative",
                weeks=rng.randint(6, 16),
                team=rng.randint(3, 6),
                budget=rng.randint(30, 90) * 10000,
                milestones=rng.randint(2, 4),
            )
            key = f"{org.id}/{uuid.uuid4().hex}.txt"
            storage.save(key, text.encode("utf-8"), "text/plain")
            db.add(
                Document(
                    organization_id=org.id,
                    client_id=client.id,
                    uploaded_by_id=admin.id,
                    title=f"{client.name} — {kind}",
                    filename=f"{client.name.split()[0].lower()}_{kind.lower()}.txt",
                    content_type="text/plain",
                    size_bytes=len(text.encode("utf-8")),
                    storage_key=key,
                    status=DocumentStatus.UPLOADED.value,
                    is_client_visible=(kind == "Contract"),
                    created_at=_dt(rng.randint(10, 90)),
                )
            )

    # ----- automation rules -----
    db.add_all(
        [
            AutomationRule(
                organization_id=org.id,
                created_by_id=owner.id,
                name="Follow up on quiet qualified leads",
                description="Drafts a follow-up email when a qualified lead is inactive for 7 days.",
                trigger="lead_inactive",
                conditions={"days_inactive": 7, "lead_status": "qualified"},
                action="draft_followup_email",
            ),
            AutomationRule(
                organization_id=org.id,
                created_by_id=owner.id,
                name="Chase overdue invoices",
                description="Drafts a payment reminder when an invoice is 7+ days overdue.",
                trigger="invoice_overdue",
                conditions={"min_days_overdue": 7},
                action="draft_payment_reminder",
            ),
            AutomationRule(
                organization_id=org.id,
                created_by_id=owner.id,
                name="Escalate critical projects",
                description="Notifies managers when any project turns critical.",
                trigger="project_critical",
                conditions={"health_levels": ["critical"]},
                action="notify_manager",
            ),
        ]
    )

    db.flush()
    # Refresh project health snapshots from real task data.
    for project in projects:
        project_service.recompute_health(db, project)
    db.flush()
    print(f"  demo org ready: {org.name} ({org.slug})")


def seed_secondary_org(db: Session, index: int) -> None:
    specs = [
        ("Kestrel Consulting", "consulting"),
        ("Halcyon Labs", "software"),
        ("Blue Fern Marketing", "marketing"),
        ("Granite Peak Advisors", "finance"),
    ]
    name, industry = specs[index]
    slug = name.lower().replace(" ", "-")
    org = Organization(name=name, slug=slug, industry=industry, currency="USD")
    db.add(org)
    db.flush()
    db.add(Subscription(organization_id=org.id, plan="starter", status="active"))

    users = []
    for i in range(10):
        user = User(
            email=f"user{i}@{slug}.example",
            full_name=_person_name(i + index * 5),
            hashed_password=hash_password("DemoPass123!"),
            is_email_verified=True,
        )
        db.add(user)
        db.flush()
        role = (
            Role.OWNER if i == 0 else Role.ADMIN if i == 1 else Role.MANAGER if i <= 3 else Role.EMPLOYEE
        )
        db.add(OrganizationMember(organization_id=org.id, user_id=user.id, role=role.value))
        users.append(user)

    clients = []
    for i in range(10):
        client = Client(
            organization_id=org.id,
            name=f"{COMPANIES[(i + index * 3) % len(COMPANIES)]}",
            email=f"hello{i}@client{index}.example",
            industry=rng.choice(INDUSTRIES),
        )
        db.add(client)
        clients.append(client)
    db.flush()

    for i in range(20):
        closed = i >= 8
        strong = i % 2 == 0
        db.add(
            Lead(
                organization_id=org.id,
                name=_person_name(i + 40 + index),
                company=COMPANIES[(i + index * 5) % len(COMPANIES)],
                budget=round(rng.uniform(50000, 400000) if strong else rng.uniform(2000, 50000), 2),
                source="referral" if strong else rng.choice(SOURCES),
                urgency="high" if strong else "low",
                status=("won" if strong == (rng.random() < 0.8) else "lost") if closed
                else rng.choice(["new", "contacted", "qualified"]),
                created_at=_dt(rng.randint(5, 120)),
                last_activity_at=_dt(rng.randint(0, 30)),
            )
        )

    for i in range(10):
        project = Project(
            organization_id=org.id,
            client_id=rng.choice(clients).id,
            name=f"{name.split()[0]} Engagement {i + 1}",
            status=rng.choice(["planning", "in_progress", "completed"]),
            due_date=TODAY + timedelta(days=rng.randint(-10, 60)),
        )
        db.add(project)
        db.flush()
        for t in range(5):
            db.add(
                Task(
                    organization_id=org.id,
                    project_id=project.id,
                    title=f"Task {t + 1} — engagement {i + 1}",
                    status=rng.choice(["todo", "in_progress", "done"]),
                    assignee_id=rng.choice(users).id,
                    due_date=TODAY + timedelta(days=rng.randint(-7, 30)),
                )
            )
        project_service.recompute_health(db, project)

    for i in range(10):
        total = rng.choice([2000, 3500, 5000, 8000])
        status = rng.choice(["paid", "sent", "overdue", "draft"])
        invoice = Invoice(
            organization_id=org.id,
            client_id=rng.choice(clients).id,
            number=f"INV-{i + 1:04d}",
            status=status,
            currency="USD",
            due_date=TODAY + timedelta(days=rng.randint(-30, 30)),
            subtotal=total,
            total=total,
        )
        db.add(invoice)
        db.flush()
        db.add(
            InvoiceItem(
                invoice_id=invoice.id, position=0, description="Professional services",
                quantity=1, unit_price=total, amount=total,
            )
        )
        if status == "paid":
            invoice.amount_paid = total
            db.add(
                Payment(
                    invoice_id=invoice.id, organization_id=org.id, amount=total,
                    paid_at=NOW - timedelta(days=rng.randint(1, 90)),
                )
            )
    print(f"  secondary org ready: {name}")


def process_seed_documents(db: Session) -> None:
    """Embed seeded documents when an embedding provider is configured."""
    documents = db.scalars(
        select(Document).where(Document.status == DocumentStatus.UPLOADED.value)
    ).all()
    if not documents:
        return
    try:
        for document in documents:
            document_service.process_document_pipeline(db, document.id)
        print(f"  processed {len(documents)} documents for RAG")
    except AIUnavailableError:
        db.rollback()
        print(
            "  embeddings not configured (LLM_API_KEY empty) — documents stored "
            "unprocessed; RAG will activate once a provider is configured"
        )


def train_demo_model(db: Session) -> None:
    from app.ml.train import train_lead_scoring_model
    from app.ml.predict import score_lead

    org = db.scalar(select(Organization).where(Organization.slug == "brightline-studio"))
    try:
        version = train_lead_scoring_model(db, organization_id=org.id)
        print(
            f"  trained lead-scoring model v{version.version} "
            f"({version.algorithm}, roc_auc={version.metrics['chosen'].get('roc_auc')})"
        )
    except BadRequestError as exc:
        print(f"  skipped model training: {exc.message}")
        return
    open_leads = db.scalars(
        select(Lead).where(
            Lead.organization_id == org.id,
            Lead.status.notin_(["won", "lost"]),
            Lead.deleted_at.is_(None),
        )
    ).all()
    for lead in open_leads:
        score_lead(db, None, lead)
    print(f"  scored {len(open_leads)} open leads")


def main() -> None:
    import app.models  # noqa: F401

    engine = get_engine()
    Base.metadata.create_all(engine)  # no-op when migrations already ran
    db = get_session_factory()()
    try:
        existing = db.scalar(select(Organization).where(Organization.slug == "brightline-studio"))
        if existing is not None:
            print("Seed data already present — skipping. (Drop the database to reseed.)")
            return
        print("Seeding FlowPilot AI demo data...")
        seed_demo_org(db)
        for i in range(4):
            seed_secondary_org(db, i)
        db.commit()
        process_seed_documents(db)
        db.commit()
        train_demo_model(db)
        db.commit()
        print("\nDone. Demo login: demo@flowpilot.ai / DemoPass123!")
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


if __name__ == "__main__":
    main()
