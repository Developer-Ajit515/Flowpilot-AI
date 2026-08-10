# FlowPilot AI — Architecture Notes

Companion to the README; this documents the decisions and the "why".

## Layering

```
Router (FastAPI)        → request parsing, RBAC dependency, pagination
  Service layer         → business rules, tenant scoping, audit, notifications
    Models (SQLAlchemy) → schema, constraints, indexes
  AI layer              → provider-agnostic gateway, tools, RAG, guardrails
  ML layer              → feature fn shared by train + serve, versioned artifacts
  Workers               → same service code, own DB sessions, queue-agnostic
```

Rules of thumb enforced in code review:

- Routers never touch the ORM directly for business operations; they call services.
- Services take a `Membership` (verified user + org + role) — not raw ids — so tenant
  scoping cannot be forgotten at call sites.
- The AI layer calls *the same services* as the REST API. There is exactly one place where
  permissions and tenancy are enforced per operation.

## Multi-tenancy

- Tenancy is resolved per request: `X-Organization-Id` header → membership lookup → 403 if the
  authenticated user is not a member. The org id used in queries always comes from that verified
  membership object.
- All org-owned tables carry `organization_id` (FK, indexed). Child tables (chunks, activities,
  scores…) carry it redundantly so vector search and analytics never need joins for scoping.
- Postgres row-level security was considered; service-layer scoping was chosen because it is
  portable (tests run on SQLite) and keeps policy in one language. RLS can be added later as
  defense-in-depth without schema changes.

## AI design

Layers (matching the master prompt's "AI Gateway → … → Action Logger" stack):

| Layer | Module | Responsibility |
|---|---|---|
| Gateway | `app/ai/gateway.py` | bounded agent loop, history, persistence, usage metering |
| Prompts | inline per feature | system prompts with security rules pinned |
| Context | `app/ai/rag.py` | retrieval, similarity floor, context construction |
| Retriever | `app/ai/vectorstore.py` | pgvector (prod) / numpy (tests) — org-scoped always |
| Tools | `app/ai/tools/` | JSON-schema validation, permission re-check, audit, HITL |
| Provider | `app/ai/provider.py` | OpenAI-compatible; swap vendors by adding a class |
| Validation | `app/ai/guardrails.py` + Pydantic | structured outputs parsed and validated, never trusted |
| Logging | `ai_tool_calls`, `ai_usage` | every call recorded with latency + cost |

Key decisions:

- **Tools are advertised per role.** `registry.specs_for(membership)` filters the tool list by the
  caller's permissions, and `execute()` re-checks at call time — advertising is a UX optimization,
  authorization is enforcement.
- **Side effects are two-phase.** Tools like `create_task`/`draft_email` write an `AIAction`
  proposal. Approval re-validates the payload server-side (only whitelisted fields are editable by
  the reviewer) and executes through normal services, so the audit log shows both the proposal and
  the execution.
- **Untrusted content demarcation.** `wrap_untrusted()` strips forged boundary markers and control
  characters, caps length, and labels the block. The system prompt (shared rule text) instructs the
  model that demarcated content is data. This is tested with a hostile document.
- **Insights cannot lie about numbers.** `compute_signals()` produces facts via SQL; the LLM only
  narrates those facts. If the model is unavailable or returns invalid JSON, the UI shows the raw
  signals — the feature degrades, it doesn't fabricate.

## ML design

- One feature function (`extract_features`) serves training and inference — no skew.
- Training requires ≥30 closed leads with ≥8 per class; otherwise it refuses with a clear message.
- Every training run fits XGBoost *and* a scaled logistic regression, evaluates both on a
  stratified 25% holdout, persists both metric sets, and activates the ROC-AUC winner. Version
  numbers are monotonic per scope; previous versions are deactivated, never deleted.
- Explanations come from the actual fitted model (coefficient contributions for the linear model,
  importance-weighted deviations for trees) — surfaced as top positive/negative factors and a
  summary sentence. They are decision support, not SHAP-grade attribution; that upgrade is isolated
  to `app/ml/predict.py:_explain`.
- Org-specific models fall back to a global (pooled) model when present (`organization_id NULL`).

## Background jobs

`TASK_QUEUE_MODE=celery` dispatches to a Celery worker (Redis broker; beat schedules hourly
maintenance and 30-minute automation runs). `eager` mode runs the same task functions in a
background thread — used for local dev without Redis; tests run them synchronously. Task functions
open their own sessions and are enqueued only after the request transaction commits.

## Error model

All errors serialize as `{"error": {"code", "message"}}`. `AppError` subclasses map to status
codes; validation errors are sanitized (no exception objects); unexpected exceptions are logged
with the request id and returned as opaque `INTERNAL_ERROR`.

## Testing strategy

- SQLite + cross-dialect column types keep the suite dependency-free and fast (~35 s).
- AI is doubled with a deterministic `ScriptedLLM` (contract-valid outputs per feature) and a
  `HashingEmbedder` (bag-of-words vectors → real cosine-similarity behavior). The doubles satisfy
  the same interfaces as production providers, so the entire pipeline code path is exercised.
- Postgres-specific behavior (pgvector operators, tsvector search) has SQLite fallbacks selected at
  runtime by dialect; the Postgres paths are exercised in the Docker deployment.

## Scaling notes

- API and worker are stateless; scale horizontally.
- WebSocket fan-out is in-process; the manager's public API is designed so a Redis pub/sub
  implementation can replace it without touching call sites.
- `document_chunks` has an IVFFlat index (`lists=100`); tune with corpus size.
- Hot list endpoints are paginated and covered by composite indexes (`org_id + status`, etc.).
