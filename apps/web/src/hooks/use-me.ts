"use client";

import { useQuery } from "@tanstack/react-query";

import { api, tokenStore } from "@/lib/api";
import type { MeResponse, MembershipWithOrg } from "@/lib/types";

export function useMe() {
  const query = useQuery({
    queryKey: ["me"],
    queryFn: () => api<MeResponse>("/auth/me", { skipOrg: true }),
    enabled: typeof window !== "undefined" && !!tokenStore.access,
    staleTime: 5 * 60_000,
  });

  const memberships = query.data?.memberships ?? [];
  let activeMembership: MembershipWithOrg | undefined;
  if (memberships.length > 0) {
    const stored = tokenStore.orgId;
    activeMembership = memberships.find((m) => m.organization_id === stored) ?? memberships[0];
    if (typeof window !== "undefined" && activeMembership.organization_id !== stored) {
      tokenStore.setOrg(activeMembership.organization_id);
    }
  }

  const can = (permission: string) => activeMembership?.permissions.includes(permission) ?? false;

  return { ...query, me: query.data, memberships, activeMembership, can };
}
