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
export function stage(job: Job) {
  if (job.status === "ready") return "已就绪";
  if (job.status === "failed") return "处理失败";
  const labels: Record<string, string> = {
    reading: "读取文件",
    extracting: "提取原文",
    embedding: "建立索引",
    backoff: "等待自动重试",
    waiting: "等待处理",
  };
  return labels[job.step] ?? "处理中";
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
        () => reject(new Error("未收到服务器响应，请检查连接后重试。"));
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
