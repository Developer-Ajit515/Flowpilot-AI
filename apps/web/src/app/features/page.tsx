import {
  BarChart3,
  Bot,
  FileSearch,
  Mail,
  ShieldCheck,
  Target,
  Video,
  Workflow,
} from "lucide-react";
import Link from "next/link";

import { MarketingFooter, MarketingNav } from "@/components/marketing";

const SECTIONS = [
  {
    icon: Target,
    title: "CRM & ML lead scoring",
    body: "Track leads through a seven-stage pipeline with activity timelines, assignment and filters. An XGBoost model trained on your organization's own closed deals predicts conversion probability for every open lead — with feature-level explanations (budget, source, engagement, urgency), model versioning and honest evaluation metrics (ROC-AUC, precision, recall) you can inspect.",
  },
  {
    icon: FileSearch,
    title: "Document intelligence (RAG)",
    body: "Upload contracts, proposals and policies. Files are extracted, chunked and embedded into pgvector asynchronously. Ask questions in plain language and get answers grounded in retrieved passages with citations back to the exact document. When the documents don't contain the answer, FlowPilot says so instead of inventing one.",
  },
  {
    icon: Bot,
    title: "Business assistant with tools",
    body: "The assistant answers questions like \"which clients have overdue invoices?\" by calling controlled, permission-checked tools against your database — never by guessing. Every tool call is validated, authorized and logged. Side-effectful actions (creating tasks, drafting emails) become proposals in the AI Action Center.",
  },
  {
    icon: Video,
    title: "Meeting intelligence",
    body: "Paste a meeting transcript and get a structured summary: decisions, risks and action items with owners, deadlines and priorities. Each extracted task waits for your approval before it lands in the project — approved tasks are marked as AI-created for the audit trail.",
  },
  {
    icon: Mail,
    title: "Email assistant",
    body: "Paste an inbound client email. FlowPilot analyzes intent, urgency and sentiment, summarizes the ask and drafts a reply in a professional tone. Drafts sit in the approval queue; the email provider abstraction only sends after a human clicks approve.",
  },
  {
    icon: Workflow,
    title: "Automation engine",
    body: "Declarative rules — trigger, conditions, action. Lead quiet for 7 days? Draft a follow-up. Invoice 7+ days overdue? Draft a payment reminder. Project turns critical? Notify managers. Rules run on a schedule or on demand, deduplicate their proposals, and respect the approval queue.",
  },
  {
    icon: BarChart3,
    title: "Analytics & AI insights",
    body: "Revenue over time, funnel conversion, invoice aging, project health and team productivity — every number is an aggregate over live data. The AI insight layer only narrates facts computed by the database, so it can tell you revenue grew 18% but can never make that number up.",
  },
  {
    icon: ShieldCheck,
    title: "Security architecture",
    body: "JWT auth with refresh-token rotation and reuse detection, bcrypt hashing, five-role RBAC enforced in the backend, strict per-organization tenant isolation, rate limiting, security headers, audit logging, and prompt-injection defenses that treat every document as untrusted input.",
  },
];

export default function FeaturesPage() {
  return (
    <div className="flex min-h-screen flex-col">
      <MarketingNav />
      <main className="flex-1 py-20">
        <div className="mx-auto max-w-4xl px-4">
          <h1 className="text-center text-3xl font-semibold tracking-tight md:text-4xl">
            Built like a product, not a demo
          </h1>
          <p className="mx-auto mt-3 max-w-xl text-center text-sm text-muted-foreground">
            Every feature below is backed by a real implementation — live database queries, an
            actual ML pipeline, and a guarded AI layer.
          </p>
          <div className="mt-12 space-y-6">
            {SECTIONS.map((section) => (
              <div key={section.title} className="flex gap-4 rounded-2xl border bg-card p-6">
                <div className="flex h-10 w-10 shrink-0 items-center justify-center rounded-xl bg-primary/10">
                  <section.icon className="h-5 w-5 text-primary" />
                </div>
                <div>
                  <h2 className="text-sm font-semibold">{section.title}</h2>
                  <p className="mt-1.5 text-sm leading-relaxed text-muted-foreground">{section.body}</p>
                </div>
              </div>
            ))}
          </div>
          <div className="mt-12 text-center">
            <Link
              href="/register"
              className="inline-block rounded-lg bg-primary px-6 py-2.5 text-sm font-medium text-primary-foreground shadow-sm hover:bg-primary-hover"
            >
              Try it with the demo data
            </Link>
          </div>
        </div>
      </main>
      <MarketingFooter />
    </div>
  );
}
