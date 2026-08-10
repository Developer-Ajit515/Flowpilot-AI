import { Check } from "lucide-react";
import Link from "next/link";

import { MarketingFooter, MarketingNav } from "@/components/marketing";

const PLANS = [
  {
    name: "Starter",
    price: "$0",
    period: "forever",
    description: "For freelancers getting organized.",
    features: [
      "1 organization, 3 members",
      "100 leads & 25 clients",
      "5 active projects",
      "200 AI requests / month",
      "50 MB document storage",
      "Community support",
    ],
    cta: "Start free",
    highlighted: false,
  },
  {
    name: "Professional",
    price: "$29",
    period: "per member / month",
    description: "For agencies running client work at scale.",
    features: [
      "Unlimited leads, clients & projects",
      "2,000 AI requests / month",
      "ML lead scoring & retraining",
      "Document RAG with citations",
      "Meeting intelligence & email drafts",
      "Automation rules & approval queue",
      "Priority support",
    ],
    cta: "Start 14-day trial",
    highlighted: true,
  },
  {
    name: "Business",
    price: "$79",
    period: "per member / month",
    description: "For teams with compliance needs.",
    features: [
      "Everything in Professional",
      "Unlimited AI requests (fair use)",
      "Client portal seats included",
      "Audit log export & retention controls",
      "Custom AI model endpoint (BYO key)",
      "SSO-ready architecture",
      "Dedicated support",
    ],
    cta: "Contact sales",
    highlighted: false,
  },
];

export default function PricingPage() {
  return (
    <div className="flex min-h-screen flex-col">
      <MarketingNav />
      <main className="flex-1 py-20">
        <div className="mx-auto max-w-6xl px-4">
          <h1 className="text-center text-3xl font-semibold tracking-tight md:text-4xl">
            Simple, usage-aware pricing
          </h1>
          <p className="mx-auto mt-3 max-w-xl text-center text-sm text-muted-foreground">
            AI usage is metered transparently — you can see every request and its estimated cost in
            your workspace settings.
          </p>
          <div className="mt-12 grid gap-6 md:grid-cols-3">
            {PLANS.map((plan) => (
              <div
                key={plan.name}
                className={`rounded-2xl border bg-card p-6 ${
                  plan.highlighted ? "border-primary shadow-lg ring-1 ring-primary/30" : ""
                }`}
              >
                {plan.highlighted && (
                  <span className="mb-3 inline-block rounded-full bg-primary/10 px-2.5 py-0.5 text-[11px] font-medium text-primary">
                    Most popular
                  </span>
                )}
                <h2 className="text-lg font-semibold">{plan.name}</h2>
                <p className="mt-1 text-xs text-muted-foreground">{plan.description}</p>
                <p className="mt-4">
                  <span className="text-3xl font-semibold">{plan.price}</span>{" "}
                  <span className="text-xs text-muted-foreground">{plan.period}</span>
                </p>
                <ul className="mt-5 space-y-2 text-sm">
                  {plan.features.map((feature) => (
                    <li key={feature} className="flex items-start gap-2">
                      <Check className="mt-0.5 h-4 w-4 shrink-0 text-success" />
                      <span className="text-xs">{feature}</span>
                    </li>
                  ))}
                </ul>
                <Link
                  href="/register"
                  className={`mt-6 block rounded-lg px-4 py-2 text-center text-sm font-medium ${
                    plan.highlighted
                      ? "bg-primary text-primary-foreground hover:bg-primary-hover"
                      : "border bg-card hover:bg-muted"
                  }`}
                >
                  {plan.cta}
                </Link>
              </div>
            ))}
          </div>
          <p className="mt-10 text-center text-xs text-muted-foreground">
            FlowPilot AI is a portfolio project — plans are illustrative and no payment is collected.
            The billing architecture is Stripe-ready.
          </p>
        </div>
      </main>
      <MarketingFooter />
    </div>
  );
}
