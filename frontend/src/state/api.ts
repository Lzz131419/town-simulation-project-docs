/** HTTP client: same-origin cookies, JSON in/out, readable Chinese errors, timeouts. */

export class ApiError extends Error {
  constructor(
    message: string,
    readonly status: number,
  ) {
    super(message);
  }
}

async function request<T>(method: string, path: string, body?: unknown, timeout = 15000, key?: string): Promise<T> {
  const ctrl = new AbortController();
  const timer = setTimeout(() => ctrl.abort(), timeout);
  try {
    const res = await fetch(path, {
      method,
      credentials: "same-origin",
      headers:
        body === undefined
          ? undefined
          : {
              "Content-Type": "application/json",
              ...(key ? { "Idempotency-Key": key } : {}),
            },
      body: body === undefined ? undefined : JSON.stringify(body),
      signal: ctrl.signal,
    });
    const text = await res.text();
    const data = text ? JSON.parse(text) : null;
    if (!res.ok) {
      const detail = data?.detail;
      const message =
        typeof detail === "string"
          ? detail
          : Array.isArray(detail)
            ? "填写的内容不符合要求"
            : `请求失败（${res.status}）`;
      throw new ApiError(message, res.status);
    }
    return data as T;
  } catch (e) {
    if (e instanceof ApiError) throw e;
    if ((e as Error).name === "AbortError") throw new ApiError("小镇响应太慢了，请稍后再试", 0);
    throw new ApiError("连不上小镇服务器，请确认后端已经启动", 0);
  } finally {
    clearTimeout(timer);
  }
}

/** One ID per user action. Reuse it only when retrying the same network operation. */
function requestKey(): string {
  if (globalThis.crypto.randomUUID) return globalThis.crypto.randomUUID();
  return Array.from(globalThis.crypto.getRandomValues(new Uint8Array(16)), (b) => b.toString(16).padStart(2, "0")).join(
    "",
  );
}

async function post<T>(path: string, body?: unknown, timeout?: number): Promise<T> {
  const command = path === "/api/command";
  const model = path === "/api/agent/plan" || path === "/api/agent/test";
  const id = command || model ? requestKey() : undefined;
  try {
    return await request<T>("POST", path, body ?? {}, timeout, id);
  } catch (e) {
    if (!command || !id || !(e instanceof ApiError) || ![0, 504].includes(e.status)) throw e;
    return request<T>("POST", path, body ?? {}, timeout, id);
  }
}

export const api = {
  get: <T>(path: string) => request<T>("GET", path),
  post,
  put: <T>(path: string, body: unknown) => request<T>("PUT", path, body),
  del: <T>(path: string) => request<T>("DELETE", path),
};
