"use client";

import { CreditCard } from "lucide-react";

import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { useMe } from "@/hooks/use-me";

export default function BillingSettingsPage() {
  const { activeMembership } = useMe();
  return (
    <div className="max-w-2xl space-y-4">
      <Card>
        <CardHeader>
          <CardTitle className="flex items-center gap-2">
            <CreditCard className="h-4 w-4 text-primary" /> Subscription
          </CardTitle>
          <CardDescription>
            {activeMembership?.organization.name} is on the demo plan.
          </CardDescription>
        </CardHeader>
        <CardContent className="text-sm text-muted-foreground">
          <p>
            Billing is architected for Stripe: subscription records, per-organization usage limits
            and AI usage metering are already in the database. Connecting real payments only
            requires Stripe keys and webhook wiring — no schema changes.
          </p>
          <ul className="mt-3 list-inside list-disc space-y-1 text-xs">
            <li>subscriptions — plan, status, Stripe customer/subscription ids</li>
            <li>usage_limits — configurable per-plan feature caps</li>
            <li>ai_usage — token metering for usage-based billing</li>
          </ul>
        </CardContent>
      </Card>
    </div>
  );
}
