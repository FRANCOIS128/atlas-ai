export type Collection = { id: number; name: string };
export type DocumentInfo = {
  id: number;
  version_id: number;
  number: number;
  filename: string;
  status: "pending" | "failed" | "indexed";
  ocr_pages: number[];
  model: string | null;
};
export class ApiError extends Error {
  constructor(
    public code: number,
    public reason: string,
    public detail: unknown,
  ) {
    super(reason);
  }
}
// This state belongs to one browser tab. It holds no cookie or document data.
let scope = new AbortController();
let account: number | undefined;
let workspace: number | undefined;

export function selectScope(user?: number, team?: number) {
  scope.abort();
  scope = new AbortController();
  account = user;
  workspace = team;
}
export function scopedHeaders(init?: HeadersInit) {
  const headers = new Headers(init);
  if (account) headers.set("X-Atlas-Account", String(account));
  if (workspace) headers.set("X-Atlas-Workspace", String(workspace));
  return headers;
}
export function scopedSignal(signal?: AbortSignal | null) {
  if (!account && signal) return signal;
  return signal ? AbortSignal.any([signal, scope.signal]) : scope.signal;
}
export function checkAccess(status: number) {
  if (typeof window !== "undefined" && (status === 401 || status === 403))
    window.dispatchEvent(new Event("atlas:refresh"));
}
export async function request(path: string, init: RequestInit = {}) {
  const signal = scopedSignal(init.signal);
  const headers = scopedHeaders(init.headers);
  if (init.method && init.method !== "GET") headers.set("X-Atlas-CSRF", "1");
  const res = await fetch("/api" + path, {
    ...init,
    cache: "no-store",
    headers,
    signal,
  });
  signal.throwIfAborted();
  if (!path.startsWith("/auth/")) checkAccess(res.status);
  return res;
}
export async function json<T>(
  path: string,
  init: RequestInit = {},
): Promise<T> {
  const res = await request(path, init);
  if (res.status === 204) return undefined as T;
  const body = await res.json();
  if (!res.ok)
    throw new ApiError(
      res.status,
      body.status || "request_failed",
      body.detail,
    );
  return body as T;
}
export function post<T>(path: string, body: unknown, signal?: AbortSignal) {
  return json<T>(path, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
    signal,
  });
}
export const library = {
  collections: (signal: AbortSignal) =>
    json<Collection[]>("/collections", { signal }),
  create: (name: string) => post<Collection>("/collections", { name }),
  documents: (id: number, signal: AbortSignal) =>
    json<DocumentInfo[]>("/documents?collection_id=" + id, { signal }),
};
