"use client";

import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input, Label } from "@/components/ui/input";
import { useMe } from "@/hooks/use-me";
import { formatDate, titleCase } from "@/lib/utils";

export default function ProfileSettingsPage() {
  const { me, activeMembership } = useMe();
  if (!me) return null;
  return (
    <div className="max-w-lg space-y-4">
      <Card>
        <CardHeader>
          <CardTitle>Profile</CardTitle>
          <CardDescription>Your account details</CardDescription>
        </CardHeader>
        <CardContent className="space-y-3">
          <div>
            <Label>Full name</Label>
            <Input value={me.user.full_name} readOnly />
          </div>
          <div>
            <Label>Email</Label>
            <Input value={me.user.email} readOnly />
          </div>
          <div className="grid grid-cols-2 gap-3 text-sm">
            <div>
              <Label>Role</Label>
              <p className="font-medium">{titleCase(activeMembership?.role ?? "")}</p>
            </div>
            <div>
              <Label>Member since</Label>
              <p className="font-medium">{formatDate(me.user.created_at)}</p>
            </div>
            <div>
              <Label>Email verified</Label>
              <p className="font-medium">{me.user.is_email_verified ? "Yes" : "Pending"}</p>
            </div>
            <div>
              <Label>Organization</Label>
              <p className="font-medium">{activeMembership?.organization.name}</p>
            </div>
          </div>
        </CardContent>
      </Card>
      <Card>
        <CardHeader>
          <CardTitle>Your permissions</CardTitle>
          <CardDescription>Granted by your role, enforced by the backend</CardDescription>
        </CardHeader>
        <CardContent className="flex flex-wrap gap-1.5">
          {(activeMembership?.permissions ?? []).map((permission) => (
            <span key={permission} className="rounded-full bg-muted px-2 py-0.5 text-[11px] text-muted-foreground">
              {permission}
            </span>
          ))}
        </CardContent>
      </Card>
    </div>
  );
}
