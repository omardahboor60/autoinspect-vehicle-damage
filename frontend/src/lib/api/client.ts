import type { z } from "zod";

import { API_PREFIX, apiBaseUrl } from "@/lib/api/config";
import {
  problemDetailSchema,
  sessionSchema,
  type ProblemDetail,
  type SessionInfo,
} from "@/lib/api/schemas";

/**
 * Typed API client.
 *
 * Security model (see docs/SYSTEM_ARCHITECTURE.md §16):
 * - Authentication uses HttpOnly cookies set by the API. Nothing secret is stored in
 *   localStorage/sessionStorage, and this module never sees the session tokens.
 * - State-changing requests send the session-bound CSRF token (kept in memory only) in
 *   `X-CSRF-Token`, plus `X-Requested-With` on every request.
 * - A 401 triggers one shared refresh attempt; if it fails, listeners are told the session
 *   ended (the UI then clears user data and shows the sign-in page).
 */

/** Stable error codes the UI can branch on (backend codes plus client-side ones). */
export type ApiErrorCode =
  "NETWORK_ERROR" | "TIMEOUT" | "INVALID_RESPONSE" | "ABORTED" | (string & {});

export class ApiError extends Error {
  readonly code: ApiErrorCode;
  readonly status: number | null;
  readonly requestId: string | null;
  readonly problem: ProblemDetail | null;

  constructor(
    message: string,
    opts: {
      code: ApiErrorCode;
      status?: number | null;
      requestId?: string | null;
      problem?: ProblemDetail | null;
    },
  ) {
    super(message);
    this.name = "ApiError";
    this.code = opts.code;
    this.status = opts.status ?? null;
    this.requestId = opts.requestId ?? null;
    this.problem = opts.problem ?? null;
  }

  /** True when the backend could not be reached at all (offline, stopped, timed out). */
  get isUnreachable() {
    return this.code === "NETWORK_ERROR" || this.code === "TIMEOUT";
  }
}

export function isApiError(value: unknown): value is ApiError {
  return value instanceof ApiError;
}

export function errorMessage(error: unknown, fallback = "Something went wrong."): string {
  if (isApiError(error)) return error.message;
  return fallback;
}

// ------------------------------------------------------------------ session state (memory only)
let csrfToken: string | null = null;
const sessionEndedListeners = new Set<() => void>();
const sessionRefreshedListeners = new Set<(session: SessionInfo) => void>();

export function setCsrfToken(token: string | null) {
  csrfToken = token;
}

export function onSessionEnded(listener: () => void) {
  sessionEndedListeners.add(listener);
  return () => {
    sessionEndedListeners.delete(listener);
  };
}

export function onSessionRefreshed(listener: (session: SessionInfo) => void) {
  sessionRefreshedListeners.add(listener);
  return () => {
    sessionRefreshedListeners.delete(listener);
  };
}

function endSession() {
  csrfToken = null;
  for (const listener of sessionEndedListeners) listener();
}

const UNSAFE = new Set(["POST", "PUT", "PATCH", "DELETE"]);
const NO_REFRESH_PATHS = ["/auth/login", "/auth/register", "/auth/refresh", "/auth/logout"];
const DEFAULT_TIMEOUT_MS = 15_000;

type Method = "GET" | "POST" | "PATCH" | "DELETE";

function url(path: string) {
  return path.startsWith(API_PREFIX)
    ? `${apiBaseUrl()}${path}`
    : `${apiBaseUrl()}${API_PREFIX}${path}`;
}

function headersFor(method: Method, body: unknown): Record<string, string> {
  const headers: Record<string, string> = {
    Accept: "application/json",
    "X-Requested-With": "fetch",
  };
  if (body !== undefined && !(body instanceof FormData))
    headers["Content-Type"] = "application/json";
  if (UNSAFE.has(method) && csrfToken) headers["X-CSRF-Token"] = csrfToken;
  return headers;
}

async function rawFetch(
  path: string,
  method: Method,
  body: unknown,
  signal: AbortSignal | undefined,
  timeoutMs: number,
): Promise<Response> {
  const timeout = AbortSignal.timeout(timeoutMs);
  try {
    return await fetch(url(path), {
      method,
      credentials: "include",
      headers: headersFor(method, body),
      body: body === undefined ? undefined : body instanceof FormData ? body : JSON.stringify(body),
      signal: signal ? AbortSignal.any([timeout, signal]) : timeout,
      cache: "no-store",
    });
  } catch (error) {
    if (error instanceof DOMException && error.name === "TimeoutError") {
      throw new ApiError("The server took too long to respond.", { code: "TIMEOUT" });
    }
    if (error instanceof DOMException && error.name === "AbortError") {
      throw new ApiError("The request was cancelled.", { code: "ABORTED" });
    }
    throw new ApiError("The backend could not be reached.", { code: "NETWORK_ERROR" });
  }
}

async function toApiError(response: Response): Promise<ApiError> {
  const requestId = response.headers.get("x-request-id");
  const payload: unknown = await response.json().catch(() => null);
  const problem = problemDetailSchema.safeParse(payload);
  if (problem.success) {
    return new ApiError(problem.data.detail, {
      code: problem.data.code,
      status: response.status,
      requestId: problem.data.request_id ?? requestId,
      problem: problem.data,
    });
  }
  return new ApiError(`Request failed with status ${response.status}.`, {
    code: "HTTP_ERROR",
    status: response.status,
    requestId,
  });
}

// ------------------------------------------------------------------ refresh (deduplicated)
let refreshing: Promise<SessionInfo | null> | null = null;

/** Rotate the refresh token once, shared by every request that hit a 401 at the same time. */
export function refreshSession(): Promise<SessionInfo | null> {
  refreshing ??= (async () => {
    try {
      const res = await rawFetch("/auth/refresh", "POST", undefined, undefined, DEFAULT_TIMEOUT_MS);
      if (!res.ok) return null;
      const parsed = sessionSchema.safeParse(await res.json().catch(() => null));
      if (!parsed.success) return null;
      csrfToken = parsed.data.csrf_token;
      for (const listener of sessionRefreshedListeners) listener(parsed.data);
      return parsed.data;
    } catch {
      return null;
    }
  })().finally(() => {
    refreshing = null;
  });
  return refreshing;
}

/** Re-read the CSRF token (another tab may have rotated the session). */
async function reloadCsrf(): Promise<boolean> {
  try {
    const res = await rawFetch("/auth/me", "GET", undefined, undefined, DEFAULT_TIMEOUT_MS);
    if (!res.ok) return false;
    const parsed = sessionSchema.safeParse(await res.json().catch(() => null));
    if (!parsed.success) return false;
    csrfToken = parsed.data.csrf_token;
    return true;
  } catch {
    return false;
  }
}

interface RequestOptions<T> {
  schema: z.ZodType<T>;
  method?: Method;
  body?: unknown;
  signal?: AbortSignal;
  timeoutMs?: number;
  /** Treat these non-2xx statuses as valid responses parsed with `schema`. */
  acceptStatuses?: readonly number[];
}

async function send(
  path: string,
  method: Method,
  body: unknown,
  signal: AbortSignal | undefined,
  timeoutMs: number,
  accept: readonly number[] | undefined,
): Promise<Response> {
  let response = await rawFetch(path, method, body, signal, timeoutMs);
  const mayRefresh = !NO_REFRESH_PATHS.some((p) => path.startsWith(p));

  if (response.status === 401 && mayRefresh && !accept?.includes(401)) {
    const session = await refreshSession();
    if (!session) {
      endSession();
      return response;
    }
    response = await rawFetch(path, method, body, signal, timeoutMs);
  } else if (response.status === 403 && UNSAFE.has(method) && mayRefresh) {
    const err = await response
      .clone()
      .json()
      .catch(() => null);
    if (err && typeof err === "object" && "code" in err && err.code === "CSRF_FAILED") {
      if (await reloadCsrf()) response = await rawFetch(path, method, body, signal, timeoutMs);
    }
  }
  return response;
}

export async function apiRequest<T>(path: string, options: RequestOptions<T>): Promise<T> {
  const { schema, method = "GET", body, signal, timeoutMs = DEFAULT_TIMEOUT_MS } = options;
  const response = await send(path, method, body, signal, timeoutMs, options.acceptStatuses);

  if (!response.ok && !options.acceptStatuses?.includes(response.status)) {
    throw await toApiError(response);
  }
  const requestId = response.headers.get("x-request-id");
  const payload: unknown =
    response.status === 204 ? undefined : await response.json().catch(() => null);
  const parsed = schema.safeParse(payload);
  if (!parsed.success) {
    throw new ApiError("The server returned an unexpected response.", {
      code: "INVALID_RESPONSE",
      status: response.status,
      requestId,
    });
  }
  return parsed.data;
}

/** Fetch private bytes (e.g. a photo) with the session cookie; refreshes once on 401. */
export async function apiBlob(path: string, signal?: AbortSignal): Promise<Blob> {
  const response = await send(path, "GET", undefined, signal, 60_000, undefined);
  if (!response.ok) throw await toApiError(response);
  return response.blob();
}

/**
 * Multipart upload with progress (fetch cannot report upload progress). Retries once after
 * a session refresh or a CSRF token reload, like `apiRequest`.
 */
export function apiUpload<T>(
  path: string,
  form: FormData,
  schema: z.ZodType<T>,
  onProgress?: (fraction: number) => void,
  signal?: AbortSignal,
): Promise<T> {
  const attempt = () =>
    new Promise<{ status: number; text: string; requestId: string | null }>((resolve, reject) => {
      const xhr = new XMLHttpRequest();
      xhr.open("POST", url(path));
      xhr.withCredentials = true;
      xhr.timeout = 120_000;
      xhr.setRequestHeader("Accept", "application/json");
      xhr.setRequestHeader("X-Requested-With", "fetch");
      if (csrfToken) xhr.setRequestHeader("X-CSRF-Token", csrfToken);
      xhr.upload.onprogress = (e) => {
        if (e.lengthComputable) onProgress?.(e.loaded / e.total);
      };
      xhr.onload = () =>
        resolve({
          status: xhr.status,
          text: xhr.responseText,
          requestId: xhr.getResponseHeader("x-request-id"),
        });
      xhr.onerror = () =>
        reject(new ApiError("The backend could not be reached.", { code: "NETWORK_ERROR" }));
      xhr.ontimeout = () => reject(new ApiError("The upload took too long.", { code: "TIMEOUT" }));
      xhr.onabort = () => reject(new ApiError("The upload was cancelled.", { code: "ABORTED" }));
      signal?.addEventListener("abort", () => xhr.abort(), { once: true });
      xhr.send(form);
    });

  const parse = (r: { status: number; text: string; requestId: string | null }): T => {
    let payload: unknown = null;
    try {
      payload = JSON.parse(r.text);
    } catch {
      payload = null;
    }
    if (r.status < 200 || r.status >= 300) {
      const problem = problemDetailSchema.safeParse(payload);
      if (problem.success) {
        throw new ApiError(problem.data.detail, {
          code: problem.data.code,
          status: r.status,
          requestId: problem.data.request_id ?? r.requestId,
          problem: problem.data,
        });
      }
      throw new ApiError(`Upload failed with status ${r.status}.`, {
        code: "HTTP_ERROR",
        status: r.status,
        requestId: r.requestId,
      });
    }
    const parsed = schema.safeParse(payload);
    if (!parsed.success) {
      throw new ApiError("The server returned an unexpected response.", {
        code: "INVALID_RESPONSE",
        status: r.status,
        requestId: r.requestId,
      });
    }
    return parsed.data;
  };

  return (async () => {
    let result = await attempt();
    if (result.status === 401) {
      if (!(await refreshSession())) {
        endSession();
        return parse(result);
      }
      onProgress?.(0);
      result = await attempt();
    } else if (result.status === 403 && result.text.includes("CSRF_FAILED")) {
      if (await reloadCsrf()) result = await attempt();
    }
    return parse(result);
  })();
}

export { DEFAULT_TIMEOUT_MS };
