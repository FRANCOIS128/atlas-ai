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
export async function json<T>(
  path: string,
  init: RequestInit = {},
): Promise<T> {
  const headers = new Headers(init.headers);
  if (init.method && init.method !== "GET") headers.set("X-Atlas-CSRF", "1");
  const res = await fetch("/api" + path, { ...init, cache: "no-store", headers });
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
