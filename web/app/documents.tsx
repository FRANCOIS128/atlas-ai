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
import { json, library, scopedSignal, type DocumentInfo } from "../lib/api";
import { useLanguage } from "./language";
import type { Key } from "../lib/i18n";
import {
  stage,
  upload,
  uploadIssue,
  importIssue,
  type Job,
} from "../lib/imports";
import Permissions from "./permissions";
import "./documents.css";

type Failure = { file: File; message: Key; documentId?: number };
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
  const { t, number, plural } = useLanguage();
  const [rows, setRows] = useState<{ doc: DocumentInfo; job?: Job }[]>();
  const [policyDoc, setPolicyDoc] = useState<DocumentInfo>();
  const [writable, setWritable] = useState(new Set<number>());
  const canEdit = (target: number) =>
    role === "owner" || (role === "editor" && writable.has(target));
  const [revision, refresh] = useState(0);
  const [notice, setNotice] = useState<Key | "">("");
  const [failures, setFailures] = useState<Failure[]>([]);
  const [active, setActive] = useState<{
    name: string;
    percent?: number | null;
  }>();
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
        setNotice("docLoadError");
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
      setActive({ name: file.name });
      const invalid =
        file.size > 1048576
          ? "docTooLarge"
          : !/\.(md|txt|docx|pdf)$/i.test(file.name)
            ? "docFormat"
            : null;
      if (invalid) {
        setFailures((all) => [
          ...all,
          { file, documentId: target, message: invalid },
        ]);
        continue;
      }
      try {
        await upload(
          file,
          id,
          target,
          (percent) => setActive({ name: file.name, percent }),
          batch,
        );
        changed = true;
      } catch (e) {
        if (batch.aborted) break;
        const message = uploadIssue(e, file);
        setFailures((all) => [...all, { file, documentId: target, message }]);
      }
    }
    if (changed && !batch.aborted) reload();
    transfer.current = null;
    setActive(undefined);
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
      setNotice("docActionError");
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
    <section className="documents" aria-label={t("docLibrary")}>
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
            <strong>{t("docUpload")}</strong>
            <small>{t("docDrop")}</small>
          </button>
        </>
      )}
      <div aria-live="polite">
        {active && (
          <p className="transfer">
            {active.name} ·{" "}
            {active.percent === undefined
              ? t("docUploading")
              : active.percent === null
                ? t("docValidating")
                : t("docProgress", { percent: active.percent })}
          </p>
        )}
        {failures.map((f, i) => {
          const dismiss = () =>
            setFailures((fs) => fs.filter((item) => item !== f));
          return (
            <div className="warning" key={i}>
              <button
                className="icon"
                aria-label={t("docDismiss")}
                onClick={dismiss}
              >
                <X />
              </button>
              <p role="alert">
                {t("docUploadFailed", {
                  name: f.file.name,
                  reason: t(f.message),
                })}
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
                {t("docRetryUpload")}
              </button>
            </div>
          );
        })}
        {notice && (
          <div className="warning">
            {t(notice)}
            <button
              onClick={() => {
                setNotice("");
                reload();
              }}
            >
              {t("docRefresh")}
            </button>
          </div>
        )}
        {cleanup.map((item) => (
          <div key={item.id} className="warning">
            {t("docCleanup", { name: item.filename })}
            <button
              disabled={busy}
              onClick={() => act("/documents/" + item.id, item)}
            >
              {t("docRetryCleanup")}
            </button>
          </div>
        ))}
      </div>
      <h2>
        {t("docHeading")} {rows && <span>{number(rows.length)}</span>}
      </h2>
      {!rows ? (
        <p>{t("docLoading")}</p>
      ) : !rows.length ? (
        <p>{t("docEmpty")}</p>
      ) : (
        rows.map(({ doc, job }) => {
          const editable = canEdit(doc.id);
          const pending = job && job.status !== "ready";
          const pages = job?.ocr_pages ?? doc.ocr_pages;
          return (
            <article
              className="doc"
              key={doc.id}
              aria-labelledby={`filename-${doc.id}`}
            >
              <FileText />
              <div className="file-info">
                <div className="filename" id={`filename-${doc.id}`}>
                  {job?.filename ?? doc.filename}
                </div>
                <div className="state">
                  v{number(job?.number ?? doc.number)} ·{" "}
                  <span className={pending ? job.status : doc.status}>
                    {job
                      ? t(stage(job))
                      : doc.status === "indexed"
                        ? t("docReady")
                        : doc.status === "failed"
                          ? t("docFailed")
                          : t("docIndexPending")}
                  </span>
                  {!editable && <> · {t("docReadOnly")}</>}
                </div>
                {pending &&
                  doc.version_id !== job.version_id &&
                  doc.status === "indexed" && (
                    <p>{t("docStillUsing", { version: doc.number })}</p>
                  )}
                {pages.length > 0 && (
                  <p>
                    {t(
                      plural(pages.length) === "one"
                        ? "docPageSkipped"
                        : "docPagesSkipped",
                      {
                        pages: pages
                          .map((n) => number(n))
                          .join(t("docSeparator")),
                      },
                    )}
                  </p>
                )}
                {job?.error && (
                  <p role="alert">
                    {t(
                      importIssue(
                        job.error,
                        job.retryable ? "docService" : "docInvalid",
                      ),
                    )}
                  </p>
                )}
                {editable && (
                  <div className="file-actions">
                    {pending && job.retryable && (
                      <button
                        aria-label={t("docRetryProcessing")}
                        disabled={busy}
                        onClick={() => act("/imports/" + job.id + "/retry")}
                      >
                        <RefreshCw />
                        {t("docRetry")}
                      </button>
                    )}
                    <button disabled={!!active} onClick={() => select(doc.id)}>
                      <FileUp />
                      {t("docUpdate")}
                    </button>
                    <div className="file-options">
                      {role === "owner" && (
                        <button
                          aria-label={t("docPermissions")}
                          title={t("docPermissions")}
                          onClick={() => setPolicyDoc(doc)}
                        >
                          <ShieldCheck />
                          {t("docAccess")}
                        </button>
                      )}
                      <button
                        aria-label={t("docDelete")}
                        title={t("docDelete")}
                        disabled={busy || !!active}
                        onClick={() => {
                          setDeleting({ id: doc.id, filename: doc.filename });
                          modal.current?.showModal();
                        }}
                      >
                        <Trash2 />
                      </button>
                    </div>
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
          <h2 id="remove-title">{t("docDeleteHeading")}</h2>
          <p>{t("docDeleteWarning", { name: deleting?.filename ?? "" })}</p>
          <div className="actions">
            <button onClick={() => modal.current?.close()}>
              {t("docCancel")}
            </button>
            <button
              className="danger"
              onClick={() => {
                modal.current?.close();
                if (deleting) act("/documents/" + deleting.id, deleting);
              }}
            >
              {t("docConfirmDelete")}
            </button>
          </div>
        </dialog>
      )}
    </section>
  );
}
