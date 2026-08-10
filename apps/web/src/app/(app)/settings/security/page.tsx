"use client";

import { ShieldCheck } from "lucide-react";

import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";

const MEASURES = [
  ["Password hashing", "bcrypt with per-password salts — plain text is never stored."],
  ["Access tokens", "Short-lived JWTs (30 min) signed with a server-side secret."],
  [
    "Refresh rotation",
    "Refresh tokens are stored hashed and rotated on every use; reuse of a rotated token revokes the whole session family.",
  ],
  ["Tenant isolation", "Every query is scoped to your organization in the service layer."],
  ["RBAC", "Five roles with backend-enforced permissions on every endpoint and AI tool."],
  ["Rate limiting", "Stricter limits on authentication endpoints to slow credential stuffing."],
  [
    "AI guardrails",
    "Documents are treated as untrusted content; AI tools re-check permissions; side-effectful actions require human approval.",
  ],
  ["Audit trail", "Sensitive actions — including every AI tool call — are logged."],
];

export default function SecuritySettingsPage() {
  return (
    <div className="max-w-2xl space-y-4">
      <Card>
        <CardHeader>
          <CardTitle className="flex items-center gap-2">
            <ShieldCheck className="h-4 w-4 text-primary" /> Security measures
          </CardTitle>
          <CardDescription>How this workspace protects your data</CardDescription>
        </CardHeader>
        <CardContent>
          <ul className="space-y-3">
            {MEASURES.map(([title, description]) => (
              <li key={title} className="text-sm">
                <p className="font-medium">{title}</p>
                <p className="text-xs text-muted-foreground">{description}</p>
              </li>
            ))}
          </ul>
        </CardContent>
      </Card>
      <Card>
        <CardHeader>
          <CardTitle>Change password</CardTitle>
          <CardDescription>
            Use the password reset flow: sign out, then choose “Forgot password?” on the login
            screen. All sessions are revoked after a reset.
          </CardDescription>
        </CardHeader>
      </Card>
    </div>
  );
}
