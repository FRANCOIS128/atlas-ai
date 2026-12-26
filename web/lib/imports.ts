import type { Key } from "./i18n";
import { ApiError, checkAccess, scopedHeaders, scopedSignal } from "./api";
export type Job = {
  id: number;
  document_id: number;
  version_id: number;
  filename: string;
  number: number;
  status: "queued" | "processing" | "failed" | "ready";
  step: string;
  attempts: number;
  chunk_count: number;
  retryable: boolean;
  error: string | null;
  ocr_pages: number[];
};
const steps = new Map<string, Key>([
  ["reading", "docReading"],
  ["extracting", "docExtracting"],
  ["embedding", "docEmbedding"],
  ["backoff", "docBackoff"],
  ["waiting", "docQueued"],
]);
export function stage(job: Job): Key {
  if (job.status === "ready") return "docReady";
  if (job.status === "failed") return "docFailed";
  return steps.get(job.step) ?? "docProcessing";
}

// The import API still returns English detail strings. Never display arbitrary
// server text or use it as a translation key.
const details = new Map<string, Key>([
  ["Broker unavailable. Start Redis and retry this import.", "docBroker"],
  [
    "Write access lost. Retry with a permitted editor or owner.",
    "docLostAccess",
  ],
  ["Check the local model and object services, then retry.", "docStorage"],
  ["No extractable text. Upload a text PDF.", "docNoText"],
  ["Use a plain filename of at most 255 bytes.", "docInvalidName"],
  ["Expected UTF-8 text.", "docInvalidText"],
  ["NUL characters are not supported.", "docInvalidText"],
  ["Invalid extracted text.", "docInvalidText"],
  ["Too many passages or heading path too long.", "docSplit"],
  ["No non-empty passages.", "docEmptyFile"],
  ["Extraction timed out. Try a smaller document.", "docTimeout"],
  ["Unreadable document. Re-export without encryption.", "docUnreadable"],
  ["Re-export the PDF without damage or encryption.", "docUnreadable"],
  ["Split the PDF into at most 500 pages per upload.", "docSplitPdf"],
  ["Too much extracted text. Split the PDF.", "docSplitPdf"],
  ["Split the DOCX or shorten its headings.", "docSplitDocx"],
  ["Flatten nested tables before importing the DOCX.", "docNested"],
  ["No body text. Include paragraphs or simple tables.", "docEmptyFile"],
  [
    "Embedding model mismatch. Use the original model or a fresh database.",
    "docModelChanged",
  ],
  ["Unexpected embedding model in response.", "docModelChanged"],
  ["Source changed during embedding.", "docSourceChanged"],
  ["Save a macro-free DOCX.", "docMacros"],
  ["DOCX exceeds 1024 members or 32 MiB expanded.", "docExpanded"],
  ["Expanded DOCX exceeds 32 MiB.", "docExpanded"],
  ["Incomplete PDF. Export the document again.", "docUnreadable"],
]);

const responses = new Map<number, Key>([
  [401, "docSession"],
  [403, "docDenied"],
  [404, "docUnavailable"],
  [410, "docUnavailable"],
  [408, "docTimeout"],
  [413, "docTooLarge"],
  [415, "docFormat"],
  [422, "docInvalid"],
]);

export function importIssue(detail: unknown, fallback: Key): Key {
  return typeof detail === "string"
    ? (details.get(detail) ?? fallback)
    : fallback;
}

export function uploadIssue(error: unknown, file: File): Key {
  if (!(error instanceof ApiError)) return "docConnection";
  const fallback =
    error.code === 422 && /\.docx$/i.test(file.name)
      ? "docCorrupt"
      : (responses.get(error.code) ?? "docService");
  return importIssue(error.detail, fallback);
}

export function upload(
  file: File,
  collection: number,
  documentId: number | undefined,
  onProgress: (percent: number | null) => void,
  signal: AbortSignal,
) {
  signal = scopedSignal(signal);
  signal.throwIfAborted();
  return new Promise<void>((resolve, reject) => {
    const xhr = new XMLHttpRequest();
    const query = new URLSearchParams({ collection_id: String(collection) });
    if (documentId) query.set("document_id", String(documentId));
    xhr.open("POST", "/api/imports?" + query);
    scopedHeaders({ "X-Atlas-CSRF": "1" }).forEach((value, name) =>
      xhr.setRequestHeader(name, value),
    );
    xhr.responseType = "json";
    xhr.timeout = 60000;
    const abort = () => xhr.abort();
    signal.addEventListener("abort", abort, { once: true });
    xhr.onloadend = () => signal.removeEventListener("abort", abort);
    xhr.upload.onprogress = (e) => {
      if (e.lengthComputable)
        onProgress(Math.floor((e.loaded * 100) / e.total));
    };
    xhr.upload.onload = () => onProgress(null);
    xhr.onerror =
      xhr.ontimeout =
      xhr.onabort =
        () => reject(new Error("upload_unavailable"));
    xhr.onload = () => {
      checkAccess(xhr.status);
      if (xhr.status === 202 && xhr.response?.id) return resolve();
      reject(new ApiError(xhr.status, "upload_failed", xhr.response?.detail));
    };
    const body = new FormData();
    body.append("file", file);
    xhr.send(body);
  });
}
