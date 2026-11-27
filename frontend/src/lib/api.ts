// Thin fetch wrapper: cookies carry the session (HttpOnly), the CSRF token is
// read from its readable cookie and sent on every state-changing request.

export class ApiError extends Error {
  status: number;
  data?: any;
  constructor(status: number, message: string, data?: any) {
    super(message);
    this.status = status;
    this.data = data;
  }
}

function csrf(): string {
  const m = document.cookie.match(/(?:^|; )ms_csrf=([^;]+)/);
  return m ? decodeURIComponent(m[1]) : "";
}

async function request<T>(method: string, url: string, body?: unknown, form?: FormData, timeoutMs = 30000): Promise<T> {
  const controller = new AbortController();
  const generation = requestGeneration;
  const timeout = setTimeout(() => controller.abort(), timeoutMs);
  try {
  const headers: Record<string, string> = {};
  if (method !== "GET") headers["x-csrf-token"] = csrf();
  if (body !== undefined) headers["content-type"] = "application/json";
  const res = await fetch(url, {
    method,
    signal: controller.signal,
    credentials: "same-origin",
    headers,
    body: form ?? (body !== undefined ? JSON.stringify(body) : undefined),
  });
  if (!res.ok) {
    if (res.status === 401 && generation === requestGeneration && !url.startsWith("/api/auth/")) {
      window.dispatchEvent(new Event("medshield:session-expired"));
    }
    let detail = res.statusText;
    let data: any = undefined;
    try {
      const j = await res.json();
      data = j;
      if (typeof j.detail === "string") {
        detail = j.detail;
      } else if (j.detail && typeof j.detail === "object") {
        detail = j.detail.detail || j.detail.message || JSON.stringify(j.detail);
      }
    } catch {
      /* not JSON */
    }
    throw new ApiError(res.status, detail, data);
  }
  const type = res.headers.get("content-type") || "";
  return await (type.includes("application/json") ? res.json() : res.blob()) as T;
  } catch (error) {
    if (controller.signal.aborted) throw new ApiError(0, "Request timed out. Check your connection and try again.");
    if (error instanceof TypeError) throw new ApiError(0, "Cannot reach the server. Check your connection and try again.");
    throw error;
  } finally {
    clearTimeout(timeout);
  }
}

const pendingGets = new Map<string, Promise<unknown>>();
// Only public configuration is cached. Document metadata, permissions and
// clinical content are deliberately excluded until revocation is supported.
const publicCacheTtl: Record<string, number> = { "/api/auth/config": 60000, "/api/policies": 300000 };
const publicCache = new Map<string, { value: unknown; expires: number }>();
let requestGeneration = 0;

export function clearPendingGets() {
  requestGeneration++;
  pendingGets.clear();
  publicCache.clear();
}

export const api = {
  get: <T,>(url: string): Promise<T> => {
    const cached = publicCache.get(url);
    if (cached && cached.expires > Date.now()) return Promise.resolve(cached.value as T);
    if (cached) publicCache.delete(url);
    const pending = pendingGets.get(url);
    if (pending) return pending as Promise<T>;
    const generation = requestGeneration;
    const result = request<T>("GET", url);
    pendingGets.set(url, result);
    void result.then(
      (value) => {
        if (pendingGets.get(url) === result) pendingGets.delete(url);
        const ttl = publicCacheTtl[url];
        if (ttl && generation === requestGeneration) publicCache.set(url, { value, expires: Date.now() + ttl });
      },
      () => { if (pendingGets.get(url) === result) pendingGets.delete(url); },
    );
    return result;
  },
  post: <T,>(url: string, body?: unknown, options?: { timeoutMs?: number }) => { clearPendingGets(); return request<T>("POST", url, body ?? {}, undefined, options?.timeoutMs); },
  upload: <T,>(url: string, form: FormData) => { clearPendingGets(); return request<T>("POST", url, undefined, form); },
};

export async function download(url: string, fallbackName: string) {
  const controller = new AbortController();
  const timeout = setTimeout(() => controller.abort(), 30000);
  try {
  const res = await fetch(url, { credentials: "same-origin", signal: controller.signal });
  if (!res.ok) {
    let detail = res.statusText;
    try {
      detail = (await res.json()).detail;
    } catch {
      /* ignore */
    }
    throw new ApiError(res.status, detail);
  }
  const blob = await res.blob();
  const cd = res.headers.get("content-disposition") || "";
  const name = cd.match(/filename="([^"]+)"/)?.[1] ?? fallbackName;
  const a = document.createElement("a");
  a.href = URL.createObjectURL(blob);
  a.download = name;
  a.click();
  setTimeout(() => URL.revokeObjectURL(a.href), 5000);
  } catch (error) {
    if (controller.signal.aborted) throw new ApiError(0, "Download timed out. Check your connection and try again.");
    if (error instanceof TypeError) throw new ApiError(0, "Cannot reach the server. Check your connection and try again.");
    throw error;
  } finally {
    clearTimeout(timeout);
  }
}
