<div align="center">

# ⚡ FlowPilot AI

**AI Business Operations Copilot** — CRM, projects, invoicing and documents in one workspace,
with an AI layer that *understands your data, proposes actions, and waits for your approval.*

FastAPI · Next.js · PostgreSQL + pgvector · Redis + Celery · XGBoost · OpenAI-compatible LLMs

`47 backend tests` · `RAG eval: 100% retrieval / 0% hallucination` · `ML eval: ROC-AUC 0.87`

</div>

---

## What makes this different

Most "AI SaaS" demos are chat wrappers. FlowPilot's AI is wired into the business layer:

- **It uses tools, not vibes.** "Which clients have overdue invoices?" triggers a permission-checked
  database tool — the model never invents numbers.
- **It cites its sources.** Document questions run through a real RAG pipeline (pgvector) and return
  passages + citations. When retrieval finds nothing, it says *"I couldn't find enough information
  in the connected documents"* instead of guessing.
- **It asks before acting.** Emails, tasks and reminders are *proposals* in an approval queue.
  Nothing side-effectful executes without a human click, and the backend re-validates everything.
- **It predicts with a real model.** Lead scores come from an XGBoost classifier trained on the
  organization's own closed deals, versioned, evaluated against a baseline, and explained
  feature-by-feature.
- **It fails honestly.** No API key configured? AI endpoints return an explicit `503 AI_UNAVAILABLE`.
  There is no hardcoded "AI response" anywhere in the codebase.

## Feature tour

| Area | What's implemented |
|---|---|
| **CRM** | Lead pipeline (7 stages), activity timelines, search/filter/sort, ML conversion scores with explanations, score history |
| **Clients** | Profiles, contacts, notes, linked projects/invoices/documents, computed health (payments + activity + project state) |
| **Projects** | Kanban tasks, comments, blockers, deterministic health scoring, AI risk analysis with structured output |
| **Invoices** | Line items, tax, payments, partial payments, overdue detection, auto-numbering |
| **Documents** | Upload → extract (PDF/DOCX/TXT/CSV) → chunk → embed → pgvector, async via Celery, per-document Q&A |
| **AI assistant** | Tool-calling agent loop (10 registered tools), conversation history, Action Center with approve/edit/reject |
| **Email assistant** | Intent/urgency/sentiment analysis + drafted reply → approval queue → pluggable delivery provider |
| **Meetings** | Transcript → summary/decisions/risks/action-items → per-task human approval → real tasks |
| **Automation** | Rules engine (lead inactive / invoice overdue / project critical) with dedup and approval-gated actions |
| **Analytics** | Revenue trends, funnel, invoice aging, team productivity, AI insights grounded in computed signals |
| **Platform** | Multi-tenant orgs, 5-role RBAC, JWT + refresh rotation w/ reuse detection, audit log, rate limiting, WebSocket realtime, notifications, command palette (⌘K), global search, dark mode, AI usage/cost metering |

## System architecture

```mermaid
flowchart TB
    subgraph Client["Frontend — Next.js 16 / React 19 / Tailwind 4"]
        UI[Dashboard · CRM · Projects · Documents · AI Assistant]
    end

    subgraph API["Backend — FastAPI"]
        MW[Middleware: rate limit · request context · security headers]
        AUTH[Auth: JWT + refresh rotation]
        RBAC[RBAC + tenant isolation deps]
        SVC[Service layer<br/>leads · clients · projects · tasks · invoices · documents · analytics · automation]
        AI[AI layer<br/>gateway · tools · RAG · guardrails]
        ML[ML layer<br/>features · train · predict · explain]
        WS[WebSocket manager]
    end

    subgraph Data["Data & infrastructure"]
        PG[(PostgreSQL + pgvector)]
        RD[(Redis)]
        S3[(S3 / MinIO / local storage)]
        LLM[[OpenAI-compatible LLM API]]
    end

    WORKER[Celery worker + beat<br/>document pipeline · maintenance · automation]

    UI -->|REST + WS| MW --> AUTH --> RBAC --> SVC
    SVC --> PG
    SVC --> AI
    SVC --> ML
    AI --> LLM
    AI --> PG
    ML --> PG
    SVC -->|enqueue| RD --> WORKER
    WORKER --> PG
    WORKER --> S3
    WORKER --> LLM
    WS --> UI
```

### RAG pipeline

```mermaid
flowchart LR
    U[Upload] --> V[Validate<br/>type · size] --> X[Extract text<br/>pypdf · python-docx] --> C[Clean + chunk<br/>paragraph-aware windows]
    C --> E[Embed<br/>batched] --> S[(document_chunks<br/>pgvector, org-scoped)]
    Q[Question] --> QE[Query embedding] --> VS[Cosine search<br/>org + metadata filters] --> F{Similarity ≥ floor?}
    F -->|no| NO["Honest refusal:<br/>'not enough information'"]
    F -->|yes| CTX[Context construction<br/>untrusted-content demarcation] --> L[[LLM]] --> A[Answer + citations]
```

### Controlled agent loop

```mermaid
sequenceDiagram
    participant User
    participant Gateway as AI Gateway
    participant LLM
    participant Registry as Tool Registry
    participant DB as Service layer / DB
    participant Human as Approver

    User->>Gateway: "Draft follow-ups for stale leads"
    Gateway->>LLM: system rules + history + role-filtered tool specs
    LLM-->>Gateway: tool_call get_leads(only_stale=true)
    Gateway->>Registry: validate args · check permission · log
    Registry->>DB: org-scoped query
    DB-->>LLM: structured results
    LLM-->>Gateway: tool_call draft_email(...)
    Registry->>DB: create AIAction (status=pending)
    Gateway-->>User: answer + "draft awaiting approval"
    Human->>DB: approve (backend re-validates, executes, audits)
```

### ML lead scoring

```mermaid
flowchart LR
    L[Closed leads<br/>won / lost] --> FE[Feature engineering<br/>15 features: budget, size, source,<br/>urgency, engagement, recency]
    FE --> T{Train + holdout split}
    T --> XGB[XGBoost] & BASE[Logistic baseline]
    XGB & BASE --> EV[Evaluate: accuracy · precision ·<br/>recall · F1 · ROC-AUC]
    EV --> WIN[Best model wins] --> REG[(ml_model_versions<br/>+ joblib artifact)]
    OL[Open lead] --> FE2[Same feature fn<br/>no train/serve skew] --> P[predict_proba] --> SC[Score 0-100 + risk band<br/>+ feature-level explanation] --> HIST[(lead_scores history)]
```

### Authentication

```mermaid
sequenceDiagram
    participant B as Browser
    participant A as API

    B->>A: POST /auth/login (email, password)
    A-->>B: access JWT (30 min) + opaque refresh token
    Note over A: refresh stored as SHA-256 hash<br/>with a rotation family id
    B->>A: request + Bearer access + X-Organization-Id
    A->>A: verify JWT → verify membership → RBAC check
    B->>A: POST /auth/refresh (on expiry)
    A-->>B: NEW refresh (old marked rotated)
    Note over A: reuse of a rotated token ⇒<br/>entire family revoked (theft mitigation)
```

## Repository structure

```
flowpilot-ai/
├── apps/
│   ├── api/                    # FastAPI backend
│   │   ├── app/
│   │   │   ├── core/           # config · security · errors · logging · RBAC · rate limiting
│   │   │   ├── db/             # engine · base · cross-dialect types (GUID, JSONB, pgvector)
│   │   │   ├── models/         # 36 SQLAlchemy tables
│   │   │   ├── schemas/        # Pydantic request/response contracts
│   │   │   ├── api/v1/         # routers (auth, leads, clients, projects, tasks, invoices,
│   │   │   │                   #  documents, ai, meetings, analytics, automation, org, ml, ws)
│   │   │   ├── services/       # business logic — tenancy + audit enforced here
│   │   │   ├── ai/             # provider abstraction · gateway · tools · RAG · guardrails ·
│   │   │   │                   # email assistant · meeting intelligence · insights · usage
│   │   │   ├── ml/             # features · training · prediction · explainability
│   │   │   ├── workers/        # Celery app + tasks + eager-mode queue abstraction
│   │   │   ├── storage/        # local / S3-compatible file storage
│   │   │   ├── ws/             # WebSocket connection manager
│   │   │   └── seeds/          # realistic demo data (5 orgs)
│   │   ├── alembic/            # migrations
│   │   ├── evals/              # RAG + ML evaluation harnesses
│   │   └── tests/              # 47 tests incl. tenant isolation, RBAC, RAG, ML, HITL
│   └── web/                    # Next.js 16 frontend (26 routes)
│       └── src/{app,components,hooks,lib}
├── docs/                       # architecture & evaluation notes
├── .github/workflows/ci.yml    # lint → typecheck → tests → evals → docker build
├── docker-compose.yml          # web + api + worker + postgres(pgvector) + redis
└── .env.example
```

*(Deviation from the suggested `packages/`+`services/` split: the AI and ML layers live inside
`apps/api/app` because they share the SQLAlchemy models and session lifecycle — extracting them
into separate packages would add import indirection without a second consumer. The layering is
enforced by module boundaries instead.)*

## Quick start

### Docker (recommended)

```bash
cp .env.example .env          # set JWT_SECRET; optionally LLM_API_KEY
docker compose up --build
docker compose exec api python -m app.seeds.seed
```

- Frontend: http://localhost:3000 — API docs (OpenAPI): http://localhost:8000/docs
- **Demo login:** `demo@flowpilot.ai` / `DemoPass123!`

### Local development (no Docker)

Backend (works even without Postgres/Redis — SQLite + in-process jobs):

```bash
cd apps/api
python -m venv .venv && .venv/Scripts/activate   # Linux/mac: source .venv/bin/activate
pip install -r requirements.txt
set DATABASE_URL=sqlite:///./dev.db              # or point at Postgres
alembic upgrade head
python -m app.seeds.seed
uvicorn app.main:app --reload --port 8000
```

Frontend:

```bash
cd apps/web
npm install
npm run dev                                      # http://localhost:3000
```

### Enabling AI

Set in `.env` (any OpenAI-compatible endpoint works — OpenAI, Azure, Together, Groq, Ollama…):

```
LLM_API_KEY=sk-...
LLM_BASE_URL=https://api.openai.com/v1
LLM_MODEL=gpt-4o-mini
EMBEDDING_MODEL=text-embedding-3-small
```

Without a key the app still runs fully — dashboards, CRM, ML scoring and computed insight signals
all work; LLM-backed endpoints return an explicit `503 AI_UNAVAILABLE`.

## Testing & evaluation

```bash
cd apps/api
pytest tests                     # 47 tests: auth, tenant isolation, RBAC, CRM, invoices,
                                 # documents+RAG, prompt-injection defense, AI HITL, ML, automation
python -m evals.run_rag_eval --offline   # RAG scorecard (drop --offline to eval the live provider)
python -m evals.run_ml_eval              # ML model card
ruff check app tests evals

cd ../web
npx eslint src && npm run build
```

Current results (offline harness — deterministic doubles for the generation step, real code for
retrieval, chunking, embedding-store, grounding and citation logic):

| RAG metric | Score | | ML metric (lead scoring) | XGBoost | Baseline |
|---|---|---|---|---|---|
| Retrieval relevance | 100% | | ROC-AUC | **0.871** | 0.856 |
| Answer correctness | 100% | | Accuracy | 0.80 | 0.85* |
| Citation correctness | 100% | | Recall | 0.83 | 0.92* |
| Hallucination rate | **0%** | | Training rows | 300 (75 held out) | |

\* on this synthetic dataset the linear baseline is competitive — which is exactly why the training
pipeline evaluates both and persists the comparison instead of assuming the fancier model wins.
Run `python -m evals.run_rag_eval` (no flag) with an API key for a live-provider evaluation.

## Security architecture

- **Tenant isolation** — org id comes from a *verified membership* (`X-Organization-Id` is checked
  against the DB), and every service query filters by it. Covered by dedicated tests.
- **RBAC** — Owner / Admin / Manager / Employee / Client with a central permission matrix, enforced
  in API dependencies, service functions **and independently in every AI tool**.
- **Auth** — bcrypt hashing, 30-minute JWTs, hashed refresh tokens with rotation and
  family-revocation on reuse; password reset revokes all sessions; login timing is equalized.
- **Prompt injection** — retrieved documents, pasted emails and transcripts are sanitized, wrapped
  in explicit untrusted-content boundaries (forged markers stripped), and the system prompt pins
  their status as data. A malicious "ignore previous instructions" document is covered by a test.
- **Human-in-the-loop** — the model can only *propose* side effects; approval, re-validation and
  execution happen server-side and are audited.
- **Also**: per-IP rate limiting (stricter on auth), security headers, CORS pinned to the frontend
  origin, upload validation (type/size), storage-key traversal guard, no secrets in code,
  stack traces never reach clients, structured audit log of sensitive actions and AI tool calls.

## Observability & AI cost tracking

Structured logging (structlog) with `request_id`, `user_id`, `organization_id`, latency and status
on every request. Every model call records model, tokens, latency and estimated cost to `ai_usage`
— surfaced in **Settings → AI** and the analytics page, ready for usage-based billing.

## Deployment notes

- `docker compose up` runs the full stack; images are non-root with healthchecks.
- AWS-ready: RDS Postgres (with pgvector), ElastiCache Redis, S3 for documents (SigV4 client
  included — set `STORAGE_BACKEND=s3`), ECS/Fargate for the three containers.
- Horizontal scaling: swap the in-process WebSocket registry for Redis pub/sub (single interface,
  `app/ws/manager.py`); everything else is stateless.

## Known limitations & roadmap

- Email verification and password-reset delivery are architected (tokens, single-use, expiry) but
  no real email provider is wired — drafts land in an outbox record.
- Stripe billing is schema-ready (`subscriptions`, `usage_limits`, metered `ai_usage`) but not
  connected.
- The client portal covers projects/invoices/documents visibility; messaging is a natural next step.
- E2E browser tests (Playwright) and Redis-backed WS fan-out are on the roadmap.
- Offline evals validate the pipeline deterministically; run the live eval against your provider
  before trusting quality claims for a specific model.

---

*FlowPilot AI is a portfolio-grade reference implementation of an AI-native SaaS: real auth, real
multi-tenancy, real ML, real retrieval — and an AI layer designed around the principle that models
propose, humans approve.*
