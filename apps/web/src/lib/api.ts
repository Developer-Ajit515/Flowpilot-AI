"use client";

/**
 * API client: bearer auth, automatic refresh-token rotation, and the
 * X-Organization-Id tenancy header on every org-scoped request.
 */

export const API_URL = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000";
const V1 = `${API_URL}/api/v1`;

const STORAGE_KEYS = {
  access: "fp_access_token",
  refresh: "fp_refresh_token",
  org: "fp_org_id",
};

export class ApiError extends Error {
  code: string;
  status: number;
  constructor(status: number, code: string, message: string) {
    super(message);
    this.code = code;
    this.status = status;
  }
}

export const tokenStore = {
  get access() {
    return typeof window === "undefined" ? null : localStorage.getItem(STORAGE_KEYS.access);
  },
  get refresh() {
    return typeof window === "undefined" ? null : localStorage.getItem(STORAGE_KEYS.refresh);
  },
  get orgId() {
    return typeof window === "undefined" ? null : localStorage.getItem(STORAGE_KEYS.org);
  },
  setTokens(access: string, refresh: string) {
    localStorage.setItem(STORAGE_KEYS.access, access);
    localStorage.setItem(STORAGE_KEYS.refresh, refresh);
  },
  setOrg(orgId: string) {
    localStorage.setItem(STORAGE_KEYS.org, orgId);
  },
  clear() {
    localStorage.removeItem(STORAGE_KEYS.access);
    localStorage.removeItem(STORAGE_KEYS.refresh);
    localStorage.removeItem(STORAGE_KEYS.org);
  },
};

let refreshPromise: Promise<boolean> | null = null;

async function tryRefresh(): Promise<boolean> {
  if (!refreshPromise) {
    refreshPromise = (async () => {
      const refresh = tokenStore.refresh;
      if (!refresh) return false;
      try {
        const response = await fetch(`${V1}/auth/refresh`, {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ refresh_token: refresh }),
        });
        if (!response.ok) return false;
        const data = await response.json();
        tokenStore.setTokens(data.access_token, data.refresh_token);
        return true;
      } catch {
        return false;
      } finally {
        setTimeout(() => (refreshPromise = null), 0);
      }
    })();
  }
  return refreshPromise;
}

interface RequestOptions {
  method?: string;
  body?: unknown;
  formData?: FormData;
  params?: Record<string, string | number | boolean | undefined | null>;
  skipOrg?: boolean;
  retry?: boolean;
}

export async function api<T>(path: string, options: RequestOptions = {}): Promise<T> {
  const { method = "GET", body, formData, params, skipOrg = false, retry = true } = options;
  const url = new URL(`${V1}${path}`);
  if (params) {
    for (const [key, value] of Object.entries(params)) {
      if (value !== undefined && value !== null && value !== "") {
        url.searchParams.set(key, String(value));
      }
    }
  }
  const headers: Record<string, string> = {};
  const access = tokenStore.access;
  if (access) headers.Authorization = `Bearer ${access}`;
  const orgId = tokenStore.orgId;
  if (orgId && !skipOrg) headers["X-Organization-Id"] = orgId;
  if (body !== undefined) headers["Content-Type"] = "application/json";

  const response = await fetch(url.toString(), {
    method,
    headers,
    body: formData ?? (body !== undefined ? JSON.stringify(body) : undefined),
  });

  if (response.status === 401 && retry && tokenStore.refresh) {
    const refreshed = await tryRefresh();
    if (refreshed) return api<T>(path, { ...options, retry: false });
    tokenStore.clear();
    if (typeof window !== "undefined" && !window.location.pathname.startsWith("/login")) {
      window.location.href = "/login";
    }
  }

  if (!response.ok) {
    let code = "UNKNOWN";
    let message = `Request failed (${response.status})`;
    try {
      const data = await response.json();
      code = data?.error?.code ?? code;
      message = data?.error?.message ?? message;
    } catch {
      // non-JSON error body
    }
    throw new ApiError(response.status, code, message);
  }
  if (response.status === 204) return undefined as T;
  const contentType = response.headers.get("content-type") ?? "";
  if (!contentType.includes("application/json")) {
    return (await response.blob()) as unknown as T;
  }
  return response.json();
}

export async function login(email: string, password: string) {
  const data = await api<{ access_token: string; refresh_token: string }>("/auth/login", {
    method: "POST",
    body: { email, password },
    skipOrg: true,
    retry: false,
  });
  tokenStore.setTokens(data.access_token, data.refresh_token);
  return data;
}

export async function register(input: {
  email: string;
  password: string;
  full_name: string;
  organization_name: string;
}) {
  const data = await api<{ access_token: string; refresh_token: string }>("/auth/register", {
    method: "POST",
    body: input,
    skipOrg: true,
    retry: false,
  });
  tokenStore.setTokens(data.access_token, data.refresh_token);
  return data;
}

export async function logout() {
  const refresh = tokenStore.refresh;
  if (refresh) {
    try {
      await api("/auth/logout", { method: "POST", body: { refresh_token: refresh }, retry: false });
    } catch {
      // best effort
    }
  }
  tokenStore.clear();
}

export function wsUrl(): string | null {
  const access = tokenStore.access;
  if (!access) return null;
  const base = API_URL.replace(/^http/, "ws");
  return `${base}/ws?token=${encodeURIComponent(access)}`;
}
