// ---------------------------------------------------------------------------
// Typed API client.
//
// * Speaks the legacy error contract: every failure body is {"errors": [...]}.
// * One place to swap the base URL (env var, proxy, ...).
// * All helpers throw ApiError so React Query error boundaries work.
// ---------------------------------------------------------------------------

import type { ApiErrorBody } from "./types";

export const API_BASE =
  process.env.NEXT_PUBLIC_API_URL?.replace(/\/$/, "") || "http://localhost:8000";

export class ApiError extends Error {
  readonly status: number;
  readonly errors: string[];

  constructor(status: number, errors: string[]) {
    super(errors.join("\n") || `Request failed (${status})`);
    this.name = "ApiError";
    this.status = status;
    this.errors = errors;
  }

  /** First error message — what most UI surfaces show. */
  get first(): string {
    return this.errors[0] ?? this.message;
  }
}

async function parseError(res: Response): Promise<ApiError> {
  let body: unknown = null;
  try {
    body = await res.json();
  } catch {
    // non-JSON error body
  }
  const errors =
    body && typeof body === "object" && "errors" in body
      ? ((body as ApiErrorBody).errors ?? [])
      : [];
  return new ApiError(
    res.status,
    errors.length ? errors : [`${res.status} ${res.statusText}`],
  );
}

export interface RequestOptions {
  method?: "GET" | "POST" | "PUT" | "PATCH" | "DELETE";
  body?: unknown;
  signal?: AbortSignal;
  /** Query string params; undefined/null values are dropped. */
  params?: Record<string, string | number | boolean | undefined | null>;
  /** Skip JSON parsing (used for CSV download). */
  raw?: boolean;
}

function buildUrl(path: string, params?: RequestOptions["params"]): string {
  const url = new URL(API_BASE + path);
  if (params) {
    for (const [key, value] of Object.entries(params)) {
      if (value !== undefined && value !== null && value !== "") {
        url.searchParams.set(key, String(value));
      }
    }
  }
  return url.toString();
}

export async function request<T>(path: string, options: RequestOptions = {}): Promise<T> {
  const { method = "GET", body, signal, params, raw } = options;

  const init: RequestInit = {
    method,
    signal,
    headers: { Accept: "application/json" },
    credentials: "include",
  };

  if (body !== undefined && method !== "GET") {
    init.headers = { ...init.headers, "Content-Type": "application/json" };
    init.body = JSON.stringify(body);
  }

  const res = await fetch(buildUrl(path, params), init);
  if (!res.ok) throw await parseError(res);
  if (raw) return (await res.text()) as T;
  if (res.status === 204) return undefined as T;
  return (await res.json()) as T;
}

export const api = {
  get: <T>(path: string, params?: RequestOptions["params"], signal?: AbortSignal) =>
    request<T>(path, { method: "GET", params, signal }),
  post: <T>(path: string, body?: unknown) =>
    request<T>(path, { method: "POST", body: body ?? {} }),
  put: <T>(path: string, body?: unknown) =>
    request<T>(path, { method: "PUT", body: body ?? {} }),
  patch: <T>(path: string, body?: unknown) =>
    request<T>(path, { method: "PATCH", body: body ?? {} }),
  del: <T>(path: string, body?: unknown) =>
    request<T>(path, { method: "DELETE", body: body ?? {} }),
  /** Full URL for direct links (CSV export, backup download). */
  url: (path: string, params?: RequestOptions["params"]) => buildUrl(path, params),
};

/** Extract a human message from any thrown value. */
export function errorMessage(err: unknown): string {
  if (err instanceof ApiError) return err.first;
  if (err instanceof Error) return err.message;
  return "Something went wrong.";
}
