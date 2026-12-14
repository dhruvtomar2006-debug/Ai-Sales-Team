const API_BASE_URL = process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000";

export class ApiError extends Error {
  status: number;
  constructor(message: string, status: number) {
    super(message);
    this.status = status;
  }
}

let _refreshPromise: Promise<boolean> | null = null;

async function refreshSessionOnce(): Promise<boolean> {
  if (!_refreshPromise) {
    _refreshPromise = fetch(`${API_BASE_URL}/api/v1/auth/refresh`, {
      method: "POST",
      credentials: "include",
      headers: {
        "X-Requested-With": "XMLHttpRequest",
      },
    })
      .then((res) => res.ok)
      .catch(() => false)
      .finally(() => {
        _refreshPromise = null;
      });
  }
  return _refreshPromise;
}

const _NO_REFRESH_PATHS = new Set([
  "/api/v1/auth/login",
  "/api/v1/auth/register",
  "/api/v1/auth/refresh",
  "/api/v1/auth/logout",
]);

export async function apiFetch<T>(
  path: string,
  options: RequestInit & { bearerToken?: string; _retried?: boolean } = {}
): Promise<T> {
  const { bearerToken, _retried = false, headers, body, ...rest } = options;
  const resolvedHeaders = new Headers(headers);

  // Required for CSRF protection on cookie-authenticated write operations
  resolvedHeaders.set("X-Requested-With", "XMLHttpRequest");
  if (bearerToken) {
    resolvedHeaders.set("Authorization", `Bearer ${bearerToken}`);
  }
  if (body && !(body instanceof FormData) && !resolvedHeaders.has("Content-Type")) {
    resolvedHeaders.set("Content-Type", "application/json");
  }

  const response = await fetch(`${API_BASE_URL}${path}`, {
    ...rest,
    credentials: "include",
    headers: resolvedHeaders,
    body,
  });

  if (response.status === 401 && !_retried && !bearerToken && !_NO_REFRESH_PATHS.has(path)) {
    const refreshed = await refreshSessionOnce();
    if (refreshed) {
      return apiFetch<T>(path, { ...options, _retried: true });
    }
  }

  if (!response.ok) {
    let detail = `Request failed (${response.status})`;
    try {
      const errData = await response.json();
      if (typeof errData?.detail === "string") {
        detail = errData.detail;
      } else if (Array.isArray(errData?.detail)) {
        const parts = errData.detail
          .map((item: { msg?: string; loc?: unknown[] }) => {
            const loc = Array.isArray(item?.loc) ? item.loc.slice(1).join(".") : "";
            return loc && item?.msg ? `${loc}: ${item.msg}` : item?.msg;
          })
          .filter(Boolean);
        if (parts.length > 0) {
          detail = parts.join("; ");
        }
      }
    } catch {
      // keep HTTP status fallback
    }
    throw new ApiError(detail, response.status);
  }

  if (response.status === 204) {
    return undefined as T;
  }
  return (await response.json()) as T;
}

export function formatApiError(err: unknown, fallback = "Request failed."): string {
  if (err instanceof ApiError) {
    if (err.status === 401) {
      return "Session expired or unauthenticated. Please sign in again.";
    }
    if (err.status === 429) {
      return `Rate limit reached (429): ${err.message}`;
    }
    return `${err.message} (HTTP ${err.status})`;
  }
  if (err instanceof Error) {
    return err.message;
  }
  return fallback;
}
