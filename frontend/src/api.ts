export class ApiError extends Error {
  constructor(readonly status: number) {
    super("Workspace request failed");
  }
}

export async function read<T>(path: string, signal?: AbortSignal): Promise<T> {
  const response = await fetch(`/api/v1${path}`, {
    signal,
    credentials: "same-origin",
    headers: { Accept: "application/json" },
  });
  if (!response.ok) throw new ApiError(response.status);
  return response.json() as Promise<T>;
}

export type Workspace = {
  id: string;
  name: string;
  role: string;
  currency: string;
  timezone: string;
  modules: string[];
  manages_automation?: boolean;
  manages_journey?: boolean;
  manages_delivery?: boolean;
  manages_portal?: boolean;
  manages_campaigns?: boolean;
  manages_procurement?: boolean;
  manages_ledger?: boolean;
  manages_costing?: boolean;
  views_inbox?: boolean;
  views_reports?: boolean;
  manages_integrations?: boolean;
};

export type Session = { user: { username: string }; workspaces: Workspace[] };
export type Overview = { lead_metrics: { total: number; new: number; due: number } | null };

export function selectWorkspace(workspaces: Workspace[], selectedId?: string) {
  return workspaces.find((workspace) => workspace.id === selectedId) ?? workspaces[0];
}

export async function signOut() {
  const { csrf_token } = await read<{ csrf_token: string }>("/csrf");
  const response = await fetch("/api/v1/logout", {
    method: "POST",
    credentials: "same-origin",
    headers: { "X-CSRFToken": csrf_token },
  });
  if (!response.ok) throw new ApiError(response.status);
}

export async function mutate<T>(path: string, payload: unknown, method = "POST"): Promise<T> {
  const { csrf_token } = await read<{ csrf_token: string }>("/csrf");
  const response = await fetch(`/api/v1${path}`, {
    method,
    credentials: "same-origin",
    headers: { "X-CSRFToken": csrf_token, "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
  if (!response.ok) throw new ApiError(response.status);
  if (response.status === 202 || response.status === 204) return undefined as T;
  return response.json() as Promise<T>;
}

export async function uploadPrivateFile(path: string, file: File) {
  const {csrf_token} = await read<{csrf_token: string}>("/csrf");
  const body = new FormData();
  body.append("file", file);
  const response = await fetch(`/api/v1${path}`, {
    method: "POST", credentials: "same-origin", headers: {"X-CSRFToken": csrf_token}, body,
  });
  if (!response.ok) throw new ApiError(response.status);
  return response.json() as Promise<{id: string; scan_state: string}>;
}
