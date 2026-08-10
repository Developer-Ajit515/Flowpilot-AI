import {
  BarChart3,
  Bot,
  CheckCircle2,
  FileSearch,
  Lock,
  Mail,
  ShieldCheck,
  Sparkles,
  Target,
  Video,
  Workflow,
} from "lucide-react";
import Link from "next/link";

import { MarketingFooter, MarketingNav } from "@/components/marketing";

const FEATURES = [
  {
    icon: Target,
    title: "CRM with ML lead scoring",
    description:
      "Every lead gets a conversion probability from a model trained on your own closed deals — with an explanation of why.",
  },
  {
    icon: FileSearch,
    title: "Ask your documents",
    description:
      "Upload contracts and proposals. Ask \"what are the payment terms for Acme?\" and get a cited answer, not a guess.",
  },
  {
    icon: Bot,
    title: "An assistant that uses tools",
    description:
      "The copilot queries your real data — overdue invoices, at-risk projects, stale leads — instead of hallucinating numbers.",
  },
  {
    icon: Video,
    title: "Meetings become tasks",
    description:
      "Paste a transcript; FlowPilot extracts decisions, risks and action items. You approve, tasks appear in the project.",
  },
  {
    icon: Mail,
    title: "Email drafts, human-approved",
    description:
      "AI analyzes intent, urgency and sentiment, then drafts the reply. Nothing sends without your explicit approval.",
  },
  {
    icon: Workflow,
    title: "Automation with guardrails",
    description:
      "Overdue invoice? Quiet lead? Critical project? Rules trigger drafts and alerts — always through an approval queue.",
  },
  {
    icon: BarChart3,
    title: "Analytics that explain themselves",
    description:
      "Revenue, funnel and productivity metrics computed live from your database, narrated by AI insights grounded in facts.",
  },
  {
    icon: ShieldCheck,
    title: "Enterprise-grade boundaries",
    description:
      "Multi-tenant isolation, role-based access, audit logs, and prompt-injection defenses for everything the AI touches.",
  },
];

const STEPS = [
  {
    title: "Connect your work",
    description: "Bring leads, clients, projects, invoices and documents into one workspace.",
  },
  {
    title: "Let the copilot learn",
    description:
      "FlowPilot trains a scoring model on your closed deals and indexes documents for retrieval.",
  },
  {
    title: "Approve, don't babysit",
    description:
      "The AI proposes follow-ups, reminders and tasks. You review and approve in one click.",
  },
];

export default function LandingPage() {
  return (
    <div className="flex min-h-screen flex-col">
      <MarketingNav />
      <main className="flex-1">
        {/* Hero */}
        <section className="mx-auto max-w-6xl px-4 pb-20 pt-24 text-center">
          <div className="mx-auto mb-6 inline-flex items-center gap-2 rounded-full border bg-card px-3 py-1 text-xs text-muted-foreground">
            <Sparkles className="h-3.5 w-3.5 text-primary" />
            AI that works on your data — with human approval built in
          </div>
          <h1 className="mx-auto max-w-3xl text-4xl font-semibold tracking-tight md:text-6xl">
            Your business, with an <span className="text-primary">AI copilot</span>.
          </h1>
          <p className="mx-auto mt-5 max-w-2xl text-base text-muted-foreground md:text-lg">
            FlowPilot AI unifies CRM, projects, invoicing and documents — then adds a copilot that
            scores your leads, reads your contracts, flags at-risk projects and drafts your
            follow-ups. It proposes; you approve.
          </p>
          <div className="mt-8 flex items-center justify-center gap-3">
            <Link
              href="/register"
              className="rounded-lg bg-primary px-5 py-2.5 text-sm font-medium text-primary-foreground shadow-sm hover:bg-primary-hover"
            >
              Start free
            </Link>
            <Link
              href="/features"
              className="rounded-lg border bg-card px-5 py-2.5 text-sm font-medium hover:bg-muted"
            >
              Explore features
            </Link>
          </div>
          <div className="mx-auto mt-14 grid max-w-3xl grid-cols-2 gap-4 text-left md:grid-cols-4">
            {[
              ["Lead scoring", "XGBoost, trained on your deals"],
              ["RAG answers", "Cited from your documents"],
              ["Approval queue", "No silent AI actions"],
              ["Tenant isolation", "Org data never leaks"],
            ].map(([title, subtitle]) => (
              <div key={title} className="rounded-xl border bg-card p-4">
                <p className="text-sm font-medium">{title}</p>
                <p className="mt-1 text-xs text-muted-foreground">{subtitle}</p>
              </div>
            ))}
          </div>
        </section>

        {/* Features */}
        <section className="border-t bg-card/50 py-20">
          <div className="mx-auto max-w-6xl px-4">
            <h2 className="text-center text-2xl font-semibold tracking-tight md:text-3xl">
              Everything an agency runs on, one copilot on top
            </h2>
            <div className="mt-10 grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
              {FEATURES.map((feature) => (
                <div key={feature.title} className="rounded-xl border bg-card p-5">
                  <feature.icon className="h-5 w-5 text-primary" />
                  <h3 className="mt-3 text-sm font-semibold">{feature.title}</h3>
                  <p className="mt-1.5 text-xs leading-relaxed text-muted-foreground">
                    {feature.description}
                  </p>
                </div>
              ))}
            </div>
          </div>
        </section>

        {/* How it works */}
        <section className="py-20">
          <div className="mx-auto max-w-6xl px-4">
            <h2 className="text-center text-2xl font-semibold tracking-tight md:text-3xl">
              How it works
            </h2>
            <div className="mt-10 grid gap-6 md:grid-cols-3">
              {STEPS.map((step, index) => (
                <div key={step.title} className="relative rounded-xl border bg-card p-6">
                  <span className="text-3xl font-semibold text-primary/30">{index + 1}</span>
                  <h3 className="mt-2 text-sm font-semibold">{step.title}</h3>
                  <p className="mt-1.5 text-xs leading-relaxed text-muted-foreground">
                    {step.description}
                  </p>
                </div>
              ))}
            </div>
          </div>
        </section>

        {/* Security */}
        <section className="border-t bg-card/50 py-20">
          <div className="mx-auto flex max-w-6xl flex-col items-center gap-10 px-4 md:flex-row">
            <div className="flex-1">
              <h2 className="text-2xl font-semibold tracking-tight md:text-3xl">
                AI you can put in front of client data
              </h2>
              <p className="mt-3 text-sm text-muted-foreground">
                FlowPilot treats every uploaded document as untrusted input, enforces permissions in
                the backend on every AI tool call, and routes side-effectful actions through a human
                approval queue. Every sensitive operation lands in the audit log.
              </p>
              <ul className="mt-5 space-y-2 text-sm">
                {[
                  "Per-organization data isolation, enforced server-side",
                  "Role-based access control across five roles",
                  "Prompt-injection defenses for retrieved documents",
                  "Full audit trail of AI tool calls and approvals",
                  "Token usage and cost tracking per organization",
                ].map((item) => (
                  <li key={item} className="flex items-start gap-2">
                    <CheckCircle2 className="mt-0.5 h-4 w-4 shrink-0 text-success" />
                    <span>{item}</span>
                  </li>
                ))}
              </ul>
            </div>
            <div className="flex flex-1 items-center justify-center">
              <div className="rounded-2xl border bg-card p-10">
                <Lock className="h-24 w-24 text-primary/40" />
              </div>
            </div>
          </div>
        </section>

        {/* CTA */}
        <section className="py-20 text-center">
          <div className="mx-auto max-w-2xl px-4">
            <h2 className="text-2xl font-semibold tracking-tight md:text-3xl">
              Stop switching tabs. Start approving.
            </h2>
            <p className="mt-3 text-sm text-muted-foreground">
              Set up your workspace in two minutes. The demo dataset shows everything working
              end-to-end.
            </p>
            <Link
              href="/register"
              className="mt-6 inline-block rounded-lg bg-primary px-6 py-2.5 text-sm font-medium text-primary-foreground shadow-sm hover:bg-primary-hover"
            >
              Create your workspace
            </Link>
          </div>
        </section>
      </main>
      <MarketingFooter />
    </div>
  );
}
