const API_BASE_URL = process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000";

export class ApiError extends Error {
  status: number;
  constructor(message: string, status: number) {
    super(message);
    this.status = status;
  }
}

export async function apiFetch<T>(
  path: string,
  options: RequestInit & { bearerToken?: string } = {}
): Promise<T> {
  const { bearerToken, headers, body, ...rest } = options;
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

  if (!response.ok) {
    let detail = `Request failed (${response.status})`;
    try {
      const errData = await response.json();
      if (typeof errData?.detail === "string") {
        detail = errData.detail;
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
