/**
 * Backend API location. Set NEXT_PUBLIC_API_BASE_URL in .env.local to override.
 * The value is public (it is inlined into the client bundle); never put secrets here.
 *
 * Session cookies are SameSite, so the frontend and the API must use the same host name
 * (both `localhost`, or both `127.0.0.1`). When no URL is configured, the browser therefore
 * uses the page's own host name with port 8000.
 */
const DEFAULT_PORT = "8000";
const FALLBACK_API_BASE_URL = `http://localhost:${DEFAULT_PORT}`;

function normalizeBaseUrl(raw: string | undefined): string | null {
  const value = (raw ?? "").trim();
  if (!value) return null;
  try {
    const url = new URL(value);
    if (url.protocol !== "http:" && url.protocol !== "https:") return null;
    return url.origin;
  } catch {
    return null;
  }
}

const configured = normalizeBaseUrl(process.env.NEXT_PUBLIC_API_BASE_URL);

export function apiBaseUrl(): string {
  if (configured) return configured;
  if (typeof window !== "undefined" && window.location.hostname) {
    return `${window.location.protocol}//${window.location.hostname}:${DEFAULT_PORT}`;
  }
  return FALLBACK_API_BASE_URL;
}

/** Display value for status cards (resolved in the browser when not configured). */
export const API_BASE_URL = configured ?? FALLBACK_API_BASE_URL;
export const API_PREFIX = "/api/v1";
