# FlowPilot AI — 5-minute demo script

Seed first (`python -m app.seeds.seed` or via Docker), then log in as
**demo@flowpilot.ai / DemoPass123!** (org: *Brightline Studio*, a digital agency).

1. **Dashboard** — live metrics from the seeded database: ~₹8.6L collected revenue, 20 open leads,
   overdue-invoice alert strip, project-health bars, and the AI Insights card (computed signals;
   narrated by the LLM when a key is configured).
2. **Projects** — several projects show *At risk*/*Critical* health computed from real overdue and
   blocked tasks. Open one → factor chips explain why → click **Analyze project** for the AI risk
   analysis (structured JSON rendered as risks / recommendations / priority actions).
3. **Leads** — every open lead has an ML score. Open a high scorer: probability bar, risk band, and
   the model's actual positive/negative factors ("referral source", "high budget", "12 days since
   last activity"). Click **Re-score** to run a fresh prediction.
4. **AI Assistant** — ask *"Which clients have overdue invoices?"* → watch the tool chip
   (`get_overdue_invoices`) → the answer lists the real invoices. Then *"Draft a follow-up email
   for my most promising lead"* → a proposal appears in the **Action Center** → Edit → Approve →
   status becomes *Executed* (outbox).
5. **Documents** — open a *Contract* (status **Ready** when embeddings are configured) → ask
   *"What are the payment terms?"* → grounded answer with a citation to the exact chunk. Ask
   something unrelated → honest refusal, no citations.
6. **Meetings** — paste: *"Client wants the dashboard redesign shipped by September 20. John owns
   it. Budget approved at 2 lakh."* → summary, decisions, action items → approve the task → it
   appears in the linked project, tagged **AI**.
7. **Automation** — run *"Chase overdue invoices"* → it matches the seeded overdue invoices and
   queues payment-reminder drafts in the Action Center (deduplicated on re-run).
8. **Settings → AI** — model card for the trained XGBoost scorer (metrics vs baseline) and the AI
   usage/cost table. **Settings → Audit log** — every sensitive action just performed, including
   AI tool calls and approvals.
