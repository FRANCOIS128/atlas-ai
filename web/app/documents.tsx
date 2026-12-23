import { useState, useEffect, useRef } from "react";
import {
  FileText,
  FileUp,
  CloudUpload,
  ShieldCheck,
  Trash2,
  X,
  RefreshCw,
} from "lucide-react";
import {
  ApiError,
  json,
  library,
  scopedSignal,
  type DocumentInfo,
} from "../lib/api";
import { stage, upload, type Job } from "../lib/imports";
import Permissions from "./permissions";
import "./documents.css";

type Failure = { file: File; message: string; documentId?: number };
type Removal = { id: number; filename: string };
const formats = ".txt,.md,.pdf,.docx";

export default function Documents({
  id,
  role,
  workspaceId,
  removed,
}: {
  id: number;
  role: "owner" | "editor" | "viewer";
  workspaceId: number;
  removed: (id: number) => void;
}) {
  const [rows, setRows] = useState<{ doc: DocumentInfo; job?: Job }[]>();
  const [policyDoc, setPolicyDoc] = useState<DocumentInfo>();
  const [writable, setWritable] = useState(new Set<number>());
  const canEdit = (target: number) =>
    role === "owner" || (role === "editor" && writable.has(target));
  const [revision, refresh] = useState(0);
  const [notice, setNotice] = useState("");
  const [failures, setFailures] = useState<Failure[]>([]);
  const [active, setActive] = useState("");
  const [deleting, setDeleting] = useState<Removal>();
  const [cleanup, setCleanup] = useState<Removal[]>([]);
  const [dragging, drag] = useState(false);
  const [busy, setBusy] = useState(false);
  const modal = useRef<HTMLDialogElement>(null);
  const picker = useRef<HTMLInputElement>(null);
  const transfer = useRef<AbortController | null>(null);
  const version = useRef<number | undefined>(undefined);
  const reload = () => refresh((n) => n + 1);
  useEffect(() => () => transfer.current?.abort(), []);
  useEffect(() => {
    const c = new AbortController();
    let timer: number;
    async function load() {
      try {
        const [docs, jobs, pending, editable] = await Promise.all([
          library.documents(id, c.signal),
          json<Job[]>("/imports?collection_id=" + id, { signal: c.signal }),
          role === "viewer"
            ? []
            : json<Removal[]>(
                "/documents/cleanup-pending?collection_id=" + id,
                {
                  signal: c.signal,
                },
              ),
          role === "editor"
            ? json<number[]>("/collections/" + id + "/writable-documents", {
                signal: c.signal,
              })
            : [],
        ]);
        if (c.signal.aborted) return;
        setCleanup(pending);
        setWritable(new Set(editable));
        const byDoc = new Map(jobs.map((j) => [j.document_id, j]));
        setRows(docs.map((doc) => ({ doc, job: byDoc.get(doc.id) })));
        if (jobs.some((j) => ["processing", "queued"].includes(j.status)))
          timer = window.setTimeout(load, 1000);
      } catch {
        if (c.signal.aborted) return;
        setRows(undefined);
        setCleanup([]);
        setWritable(new Set());
        setNotice("读取文档失败，请检查本机服务。");
      }
    }
    load();
    return () => {
      c.abort();
      clearTimeout(timer);
    };
  }, [id, role, revision]);
  async function send(files: File[], target?: number) {
    if (!files.length || transfer.current || role === "viewer") return;
    if (target && !canEdit(target)) return;
    const c = new AbortController();
    const batch = scopedSignal(c.signal);
    transfer.current = c;
    let changed = false;
    for (const file of files) {
      if (batch.aborted) break;
      setActive(file.name + " · 正在上传");
      try {
        if (file.size > 1048576) throw new Error("请选用不超过 1 MiB 的文件。");
        if (!/\.(md|txt|docx|pdf)$/i.test(file.name))
          throw new Error("请上传 TXT、MD、PDF 或 DOCX。");
        await upload(
          file,
          id,
          target,
          (percent) =>
            setActive(
              file.name +
                " · " +
                (percent === null ? "正在校验" : "上传 " + percent + "%"),
            ),
          batch,
        );
        changed = true;
      } catch (e) {
        if (batch.aborted) break;
        const message =
          e instanceof ApiError
            ? typeof e.detail === "string"
              ? e.detail
              : "请检查本机服务后重试。"
            : (e as Error).message;
        setFailures((all) => [...all, { file, documentId: target, message }]);
      }
    }
    if (changed && !batch.aborted) reload();
    transfer.current = null;
    setActive("");
  }
  async function act(path: string, removal?: Removal) {
    if (busy) return;
    setBusy(true);
    setNotice("");
    try {
      await json(path, {
        method: removal ? "DELETE" : "POST",
      });
      if (removal) {
        removed(removal.id);
        setFailures((old) => old.filter((f) => f.documentId !== removal.id));
      }
    } catch {
      setNotice("操作失败，请检查服务，刷新状态后重试。");
    } finally {
      setBusy(false);
      reload();
    }
  }
  function select(target?: number) {
    version.current = target;
    if (picker.current) {
      picker.current.multiple = !target;
      picker.current.click();
    }
  }
  return (
    <section className="documents" aria-label="文档管理">
      {role !== "viewer" && (
        <>
          <input
            type="file"
            hidden
            multiple
            ref={picker}
            id="add-files"
            accept={formats}
            onChange={(e) => {
              const files = Array.from(e.target.files ?? []);
              send(files, version.current);
              version.current = undefined;
              e.target.value = "";
            }}
          />
          <button
            className={"drop" + (dragging ? " over" : "")}
            disabled={!!active}
            onClick={() => select()}
            onDragOver={(e) => {
              e.preventDefault();
              drag(true);
            }}
            onDragLeave={() => drag(false)}
            onDrop={(e) => {
              e.preventDefault();
              drag(false);
              send(Array.from(e.dataTransfer.files));
            }}
          >
            <CloudUpload />
            <strong>上传文档</strong>
            <small>或拖放 TXT、MD、PDF、DOCX</small>
          </button>
        </>
      )}
      <div aria-live="polite">
        {active && <p className="transfer">{active}</p>}
        {failures.map((f, i) => {
          const dismiss = () =>
            setFailures((fs) => fs.filter((item) => item !== f));
          return (
            <div className="warning" key={i}>
              <button className="icon" aria-label="关闭提示" onClick={dismiss}>
                <X />
              </button>
              <p role="alert">
                {f.file.name} 上传失败。{f.message}
              </p>
              <button
                disabled={
                  !!active ||
                  (f.documentId !== undefined && !canEdit(f.documentId))
                }
                onClick={() => {
                  dismiss();
                  send([f.file], f.documentId);
                }}
              >
                重试上传
              </button>
            </div>
          );
        })}
        {notice && (
          <div className="warning">
            {notice}
            <button
              onClick={() => {
                setNotice("");
                reload();
              }}
            >
              刷新状态
            </button>
          </div>
        )}
        {cleanup.map((item) => (
          <div key={item.id} className="warning">
            {item.filename} 已删除，原文件等待清理。
            <button
              disabled={busy}
              onClick={() => act("/documents/" + item.id, item)}
            >
              重试清理
            </button>
          </div>
        ))}
      </div>
      <h2>文档 {rows && <span>{rows.length}</span>}</h2>
      {!rows ? (
        <p>正在加载…</p>
      ) : !rows.length ? (
        <p>还没有文档</p>
      ) : (
        rows.map(({ doc, job }) => {
          const editable = canEdit(doc.id);
          const pending = job && job.status !== "ready";
          const pages = job?.ocr_pages ?? doc.ocr_pages;
          return (
            <article className="doc" key={doc.id}>
              <FileText />
              <div className="file-info">
                <div className="filename">{job?.filename ?? doc.filename}</div>
                <div className="state">
                  v{job?.number ?? doc.number} ·{" "}
                  <span className={pending ? job.status : doc.status}>
                    {job
                      ? stage(job)
                      : doc.status === "indexed"
                        ? "已就绪"
                        : doc.status === "failed"
                          ? "处理失败"
                          : "等待索引"}
                  </span>
                  {!editable && " · 只读"}
                </div>
                {pending &&
                  doc.version_id !== job.version_id &&
                  doc.status === "indexed" && <p>仍使用 v{doc.number}</p>}
                {pages.length > 0 && <p>第 {pages.join("、")} 页未提取文字</p>}
                {job?.error && <p role="alert">{job.error}</p>}
                {editable && (
                  <div className="file-actions">
                    {pending && job.retryable && (
                      <button
                        aria-label="重试处理"
                        disabled={busy}
                        onClick={() => act("/imports/" + job.id + "/retry")}
                      >
                        <RefreshCw />
                        重试
                      </button>
                    )}
                    <button disabled={!!active} onClick={() => select(doc.id)}>
                      <FileUp />
                      更新版本
                    </button>
                    {role === "owner" && (
                      <button
                        aria-label="文档权限"
                        title="文档权限"
                        onClick={() => setPolicyDoc(doc)}
                      >
                        <ShieldCheck />
                        权限
                      </button>
                    )}
                    <button
                      aria-label="删除文档"
                      title="删除文档"
                      disabled={busy || !!active}
                      onClick={() => {
                        setDeleting({ id: doc.id, filename: doc.filename });
                        modal.current?.showModal();
                      }}
                    >
                      <Trash2 />
                    </button>
                  </div>
                )}
              </div>
            </article>
          );
        })
      )}
      {policyDoc && role === "owner" && (
        <Permissions
          doc={policyDoc}
          workspaceId={workspaceId}
          close={() => setPolicyDoc(undefined)}
        />
      )}
      {role !== "viewer" && (
        <dialog ref={modal} aria-labelledby="remove-title">
          <h2 id="remove-title">删除文档？</h2>
          <p>
            将删除「{deleting?.filename}」的所有版本。过去的引用将无法打开。
          </p>
          <div className="actions">
            <button onClick={() => modal.current?.close()}>取消</button>
            <button
              className="danger"
              onClick={() => {
                modal.current?.close();
                if (deleting) act("/documents/" + deleting.id, deleting);
              }}
            >
              确认删除
            </button>
          </div>
        </dialog>
      )}
    </section>
  );
}
