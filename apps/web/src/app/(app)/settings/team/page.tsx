"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Plus, Trash2 } from "lucide-react";
import * as React from "react";
import { toast } from "sonner";

import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { Dialog } from "@/components/ui/dialog";
import { Input, Label, Select } from "@/components/ui/input";
import { Table, Td, Th } from "@/components/ui/misc";
import { useMe } from "@/hooks/use-me";
import { api, ApiError } from "@/lib/api";
import type { Member } from "@/lib/types";
import { initials, titleCase } from "@/lib/utils";

export default function TeamSettingsPage() {
  const queryClient = useQueryClient();
  const { can, activeMembership } = useMe();
  const [showInvite, setShowInvite] = React.useState(false);

  const { data: members } = useQuery({
    queryKey: ["members"],
    queryFn: () => api<Member[]>("/organization/members"),
    enabled: !!activeMembership,
  });

  const invite = useMutation({
    mutationFn: (body: Record<string, unknown>) =>
      api<Member>("/organization/members", { method: "POST", body }),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["members"] });
      setShowInvite(false);
      toast.success("Member added");
    },
    onError: (error) => toast.error(error instanceof ApiError ? error.message : "Failed"),
  });
  const changeRole = useMutation({
    mutationFn: ({ memberId, role }: { memberId: string; role: string }) =>
      api(`/organization/members/${memberId}/role`, { method: "PATCH", body: { role } }),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["members"] });
      toast.success("Role updated");
    },
    onError: (error) => toast.error(error instanceof ApiError ? error.message : "Failed"),
  });
  const remove = useMutation({
    mutationFn: (memberId: string) =>
      api(`/organization/members/${memberId}`, { method: "DELETE" }),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["members"] });
      toast.success("Member removed");
    },
    onError: (error) => toast.error(error instanceof ApiError ? error.message : "Failed"),
  });

  const canManage = can("members:manage");

  return (
    <div className="max-w-3xl">
      <div className="mb-4 flex justify-end">
        {canManage && (
          <Button onClick={() => setShowInvite(true)}>
            <Plus className="h-4 w-4" /> Add member
          </Button>
        )}
      </div>
      <Card className="overflow-hidden p-0">
        <Table>
          <thead>
            <tr>
              <Th>Member</Th>
              <Th>Role</Th>
              {canManage && <Th className="w-10"> </Th>}
            </tr>
          </thead>
          <tbody>
            {(members ?? []).map((member) => (
              <tr key={member.id}>
                <Td>
                  <div className="flex items-center gap-3">
                    <div className="flex h-8 w-8 items-center justify-center rounded-full bg-primary/15 text-xs font-semibold text-primary">
                      {initials(member.full_name)}
                    </div>
                    <div>
                      <p className="text-sm font-medium">{member.full_name}</p>
                      <p className="text-xs text-muted-foreground">{member.email}</p>
                    </div>
                  </div>
                </Td>
                <Td>
                  {canManage && member.role !== "owner" ? (
                    <Select
                      className="h-8 w-32 text-xs"
                      value={member.role}
                      onChange={(event) =>
                        changeRole.mutate({ memberId: member.id, role: event.target.value })
                      }
                    >
                      {["admin", "manager", "employee", "client"].map((role) => (
                        <option key={role} value={role}>
                          {titleCase(role)}
                        </option>
                      ))}
                    </Select>
                  ) : (
                    <span className="text-sm capitalize">{member.role}</span>
                  )}
                </Td>
                {canManage && (
                  <Td>
                    {member.role !== "owner" && (
                      <Button
                        variant="ghost"
                        size="icon"
                        onClick={() => {
                          if (confirm(`Remove ${member.full_name} from the organization?`)) {
                            remove.mutate(member.id);
                          }
                        }}
                      >
                        <Trash2 className="h-4 w-4 text-muted-foreground" />
                      </Button>
                    )}
                  </Td>
                )}
              </tr>
            ))}
          </tbody>
        </Table>
      </Card>

      <Dialog open={showInvite} onClose={() => setShowInvite(false)} title="Add member">
        <form
          onSubmit={(event) => {
            event.preventDefault();
            const form = new FormData(event.currentTarget);
            invite.mutate(Object.fromEntries(form.entries()));
          }}
          className="space-y-3"
        >
          <div className="grid grid-cols-2 gap-3">
            <div>
              <Label>Full name *</Label>
              <Input name="full_name" required />
            </div>
            <div>
              <Label>Email *</Label>
              <Input name="email" type="email" required />
            </div>
            <div>
              <Label>Role</Label>
              <Select name="role" defaultValue="employee">
                {["admin", "manager", "employee"].map((role) => (
                  <option key={role} value={role}>
                    {titleCase(role)}
                  </option>
                ))}
              </Select>
            </div>
            <div>
              <Label>Initial password *</Label>
              <Input name="password" type="password" required minLength={8} />
            </div>
          </div>
          <p className="text-[11px] text-muted-foreground">
            In production this flow sends an invite email instead of setting a password directly.
          </p>
          <div className="flex justify-end gap-2 pt-1">
            <Button type="button" variant="ghost" onClick={() => setShowInvite(false)}>
              Cancel
            </Button>
            <Button type="submit" loading={invite.isPending}>
              Add member
            </Button>
          </div>
        </form>
      </Dialog>
    </div>
  );
}
