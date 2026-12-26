import type { Locale } from "./i18n";
import { ApiError, request, checkAccess, scopedSignal } from "./api";

export type Citation = {
  source_id: number;
  document_id: number;
  version_id: number;
  chunk_id: number;
  filename: string;
  section: string;
  line_start: number | null;
  line_end: number | null;
  page: number | null;
  block: number | null;
  excerpt: string;
  quotes?: string[];
};
type Strategy = "dense" | "keyword" | "rrf" | "rerank";
export type RetrievalOptions = {
  strategy: Strategy | null;
  document_ids: number[] | null;
  top_k: number;
};
type Turn = {
  ui_language?: Locale;
  question: string;
  request_id: string;
} & Partial<RetrievalOptions>;
export type Entry = Turn & {
  id: number;
  conversation_id: number;
  status: string;
  answer: string;
  citations: Citation[];
  retrieval?: {
    options?: RetrievalOptions;
    used?: Strategy | null;
    degraded?: string | null;
  } | null;
};
export type StreamEvent = {
  type:
    "retrieval" | "generation" | "complete" | "error" | "cancelled" | "revoked";
  message_id: number;
  seq: number;
  message?: Entry;
};

function requireValid(value: unknown): asserts value {
  if (!value) throw new Error("invalid_stream");
}
function positive(value: number) {
  return Number.isSafeInteger(value) && value > 0;
}
function validCitation(cite: Citation) {
  return (
    cite &&
    [cite.document_id, cite.version_id, cite.chunk_id, cite.source_id].every(
      positive,
    ) &&
    [cite.filename, cite.section, cite.excerpt].every(
      (v) => typeof v === "string",
    ) &&
    (cite.quotes === undefined ||
      (Array.isArray(cite.quotes) &&
        cite.quotes.every(
          (q) => typeof q === "string" && cite.excerpt.includes(q),
        ))) &&
    [cite.line_start, cite.line_end, cite.page, cite.block].every(
      (v) => v === null || positive(v),
    )
  );
}

// A blank line dispatches a frame. Preserve data field boundaries and ignore comments.
function parseFrame(lines: string[]) {
  let type = "",
    id = "";
  const data: string[] = [];
  for (const line of lines) {
    const colon = line.indexOf(":");
    const field = colon < 0 ? line : line.slice(0, colon);
    const value = colon < 0 ? "" : line.slice(colon + 1).replace(/^ /, "");
    if (field === "data") data.push(value);
    if (field === "event") type = value;
    if (field === "id") id = value;
  }
  if (!data.length) return;
  let event: StreamEvent;
  try {
    event = JSON.parse(data.join("\n"));
  } catch {
    throw new Error("invalid_stream");
  }
  requireValid(
    event &&
      positive(event.message_id) &&
      type === event.type &&
      id === event.message_id + ":" + event.seq,
  );
  return event;
}

function terminal(event: StreamEvent, body: Turn, path: string) {
  const item = event.message;
  const thread = path.match(/\/conversations\/(\d+)\/stream$/);
  requireValid(
    item &&
      event.message_id === item.id &&
      positive(item.conversation_id) &&
      (!thread || item.conversation_id === Number(thread[1])) &&
      item.request_id === body.request_id &&
      item.question === body.question.trim() &&
      typeof item.answer === "string" &&
      typeof item.status === "string" &&
      Array.isArray(item.citations) &&
      item.citations.every(validCitation),
  );
  if (event.type === "complete") {
    requireValid(
      ["answered", "insufficient_evidence", "empty_library"].includes(
        item.status,
      ),
    );
    const cited = item.citations.length > 0;
    requireValid(
      item.answer.trim().length > 0 && (item.status === "answered") === cited,
    );
  } else {
    requireValid(
      item.answer === "" &&
        item.citations.length === 0 &&
        ((event.type === "cancelled" && item.status === "cancelled") ||
          (event.type === "error" &&
            [
              "interrupted",
              "model_timeout",
              "model_error",
              "model_unavailable",
              "invalid_citation",
              "model_mismatch",
              "source_changed",
            ].includes(item.status))),
    );
  }
  return item;
}

export async function streamTurn(
  path: string,
  body: Turn,
  signal: AbortSignal,
  progress: (event: StreamEvent) => void,
): Promise<Entry> {
  signal = scopedSignal(signal);
  signal.throwIfAborted();
  const response = await request(path, {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
      Accept: "text/event-stream",
      "X-Atlas-CSRF": "1",
    },
    body: JSON.stringify(body),
    cache: "no-store",
    signal,
  });
  if (!response.ok) {
    const error = await response.json().catch(() => null);
    throw new ApiError(
      response.status,
      error?.status || "request_failed",
      error?.detail,
    );
  }
  if (
    !response.body ||
    response.headers.get("content-type")?.split(";")[0].trim().toLowerCase() !==
      "text/event-stream"
  ) {
    await response.body?.cancel();
    throw new Error("invalid_stream");
  }
  const reader = response.body.getReader();
  const decoder = new TextDecoder("utf-8", { fatal: true });
  const cancel = () => {
    void reader.cancel().catch(() => {});
  };
  signal.addEventListener("abort", cancel, { once: true });
  let line = "",
    cr = false;
  const lines: string[] = [];
  let result: Entry | undefined;
  let finished = false;
  let messageId: number | undefined,
    seq = 0;
  try {
    for (;;) {
      signal.throwIfAborted();
      const { value, done } = await reader.read();
      signal.throwIfAborted();
      if (done) {
        finished = true;
        if (!result) throw new Error("stream_interrupted");
        requireValid(!decoder.decode() && !line && !lines.length);
        return result;
      }
      for (const char of decoder.decode(value, { stream: true })) {
        // CR can be the final byte in a packet, followed by LF in the next.
        const skip = cr && char === "\n";
        cr = char === "\r";
        if (skip) continue;
        if (!cr && char !== "\n") {
          line += char;
          continue;
        }
        if (line) {
          lines.push(line);
          line = "";
          continue;
        }
        const event = parseFrame(lines);
        lines.length = 0;
        if (!event) continue;
        requireValid(!result);
        messageId ??= event.message_id;
        seq += 1;
        requireValid(event.message_id === messageId && event.seq === seq);
        if (event.type === "revoked") {
          requireValid(!event.message);
          checkAccess(403);
          throw new ApiError(403, "revoked", null);
        }
        if (event.type !== "retrieval" && event.type !== "generation") {
          // This endpoint closes after one terminal event. Drain through EOF so
          // a successful browser request is never cancelled during teardown.
          result = terminal(event, body, path);
          continue;
        }
        requireValid(
          !event.message && seq === (event.type === "retrieval" ? 1 : 2),
        );
        progress(event);
        signal.throwIfAborted();
      }
    }
  } finally {
    signal.removeEventListener("abort", cancel);
    if (!finished) cancel();
    reader.releaseLock();
  }
}
