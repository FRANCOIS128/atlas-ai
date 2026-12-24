import { Fragment, useEffect, useRef, useState } from "react";
import {
  ArrowLeft,
  ChevronLeft,
  ChevronRight,
  Download,
  FileText,
  Quote,
} from "lucide-react";
import { ApiError, json, request } from "../lib/api";
import type { Citation, Entry } from "../lib/stream";
import "./reader.css";

type Passage = Omit<
  Citation,
  "source_id" | "document_id" | "chunk_id" | "excerpt" | "quotes"
> & { id: number; position: number; text: string };
type Context = { number: number; focus_id: number; passages: Passage[] };
export type Selection = {
  entry: Entry;
  index: number;
  trigger: HTMLButtonElement;
};
type Target = (value: Selection | undefined) => void;

function location(c: Passage | Citation) {
  if (c.page) return "物理页 " + c.page;
  if (c.block) return "段落块 " + c.block;
  if (c.line_start && c.line_end)
    return (
      "第 " +
      c.line_start +
      (c.line_start === c.line_end ? "" : "–" + c.line_end) +
      " 行"
    );
  return "摘录";
}
export function CitedAnswer({
  entry,
  selection,
  show,
}: {
  entry: Entry;
  selection?: Selection;
  show: Target;
}) {
  const cites = entry.citations;
  const open = (index: number, trigger: HTMLButtonElement) =>
    show({ entry, index, trigger });
  const current = (i: number) =>
    selection?.entry.id === entry.id && selection?.index === i;
  return (
    <>
      <div className="answer-copy">
        {entry.answer.split(/(\[\d+\])/g).map((part, i) => {
          const index = cites.findIndex(
            (c) => "[" + c.source_id + "]" === part,
          );
          return index < 0 ? (
            part
          ) : (
            <button
              key={i}
              className="marker"
              aria-label={"引用 " + cites[index].source_id}
              aria-pressed={current(index)}
              title={cites[index].filename}
              onClick={(e) => open(index, e.currentTarget)}
            >
              {cites[index].source_id}
            </button>
          );
        })}
      </div>
      {cites.length > 0 && (
        <div className="citations">
          {cites.map((c, i) => (
            <button
              className="cite"
              key={c.source_id}
              onClick={(e) => open(i, e.currentTarget)}
              aria-pressed={current(i)}
            >
              <FileText />
              <span>{c.filename}</span>
              <small>{location(c)}</small>
            </button>
          ))}
        </div>
      )}
    </>
  );
}

function Excerpt({ text, quotes }: { text: string; quotes?: string[] }) {
  // Older snapshots have an exact passage but no verified sentence boundaries.
  const spans = (quotes ?? [])
    .filter((q) => q && text.indexOf(q) === text.lastIndexOf(q))
    .map((quote) => ({ start: text.indexOf(quote), size: quote.length }))
    .filter((s) => s.start >= 0)
    .sort((a, b) => a.start - b.start || b.size - a.size);
  if (!spans.length) return <mark>{text}</mark>;
  let at = 0;
  const parts: React.ReactNode[] = [];
  for (const { start, size } of spans) {
    if (start < at) continue;
    parts.push(
      text.slice(at, start),
      <mark key={start}>{text.slice(start, start + size)}</mark>,
    );
    at = start + size;
  }
  return (
    <>
      {parts}
      {text.slice(at)}
    </>
  );
}

function OriginalFile({ path, filename }: { path: string; filename: string }) {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const task = useRef<AbortController | null>(null);
  useEffect(() => () => task.current?.abort(), []);
  async function download() {
    setBusy(true);
    setError("");
    const c = new AbortController();
    task.current = c;
    try {
      const res = await request(path, {
        signal: c.signal,
        cache: "no-store",
      });
      if ([404, 410].includes(res.status)) {
        setError("此版本未保留原文件。");
        return;
      }
      if (
        !res.ok ||
        !res.headers.get("content-type")?.includes("application/octet-stream")
      )
        throw new Error();
      const blob = await res.blob();
      if (c.signal.aborted) return;
      const a = document.createElement("a");
      a.href = URL.createObjectURL(blob);
      a.download = filename;
      a.click();
      window.setTimeout(() => URL.revokeObjectURL(a.href), 1000);
    } catch {
      if (!c.signal.aborted) setError("下载失败，请检查本机服务后重试。");
    } finally {
      setBusy(false);
    }
  }
  return (
    <>
      <button className="download" disabled={busy} onClick={download}>
        <Download />
        下载此版本原件
      </button>
      {error && (
        <p className="file-error" role="alert">
          {error}
        </p>
      )}
    </>
  );
}

function isOcr(p: Passage | Citation) {
  return !!p.page && p.section.startsWith("OCR transcription | ");
}

function OcrPage({
  cite,
  unavailable,
}: {
  cite: Citation;
  unavailable: (message: string) => void;
}) {
  const [image, setImage] = useState<{ url: string; x: number; y: number }>();
  const [zoom, setZoom] = useState(false);
  const frame = useRef<HTMLDivElement>(null);
  const [, region, quality] = cite.section.split(" | ");
  const confidence = /^Vision confidence (0\.\d{2}|1\.00)$/.exec(quality)?.[1];
  useEffect(() => {
    const controller = new AbortController();
    const { signal } = controller;
    let url: string | undefined;
    const path = `/visual/${cite.document_id}/${cite.version_id}/${cite.chunk_id}`;
    async function load() {
      const res = await request(path, { signal, cache: "no-store" });
      if ([401, 403, 404, 410].includes(res.status)) {
        unavailable("版本已不可用");
        return;
      }
      if (!res.ok || res.headers.get("content-type") !== "image/png")
        throw new Error();
      const meta = JSON.parse(res.headers.get("x-atlas-region") ?? "null");
      if (
        !meta ||
        meta.document_id !== cite.document_id ||
        meta.version_id !== cite.version_id ||
        meta.chunk_id !== cite.chunk_id ||
        meta.page !== cite.page ||
        meta.method !== "ocr" ||
        meta.id !== region
      )
        throw new Error();
      const [left, top, right, bottom] = meta.display_box;
      if (!(
        0 <= left &&
        left < right &&
        right <= meta.width &&
        0 <= top &&
        top < bottom &&
        bottom <= meta.height
      ))
        throw new Error();
      const blob = await res.blob();
      signal.throwIfAborted();
      url = URL.createObjectURL(blob);
      setImage({
        url,
        x: (left + right) / (2 * meta.width),
        y: (top + bottom) / (2 * meta.height),
      });
    }
    load().catch(() => {
      if (!signal.aborted) unavailable("无法核对原页");
    });
    return () => {
      controller.abort();
      if (url) URL.revokeObjectURL(url);
    };
  }, [cite, region, unavailable]);

  useEffect(() => {
    const el = frame.current;
    if (el && image) {
      el.scrollLeft = zoom ? el.scrollWidth * image.x - el.clientWidth / 2 : 0;
      el.scrollTop = zoom ? el.scrollHeight * image.y - el.clientHeight / 2 : 0;
    }
  }, [image, zoom]);

  if (!image) return <div role="status">正在核对原页…</div>;
  return (
    <figure className="ocr-proof">
      <figcaption>
        PDF 原页 · {location(cite)}
        <span>{zoom ? "点击缩小" : "点击放大"}</span>
      </figcaption>
      <div className="ocr-frame" ref={frame}>
        <button
          className="ocr-zoom"
          aria-label="放大原页"
          aria-pressed={zoom}
          onClick={() => setZoom(!zoom)}
        >
          <img
            className="ocr-page"
            src={image.url}
            alt={`${location(cite)}，橙色标出引用区域`}
            onError={() => unavailable("无法核对原页")}
            onLoad={() => frame.current?.scrollIntoView({ block: "center" })}
          />
        </button>
      </div>
      <div>
        OCR 转录可能有误，请对照高亮区域。
        {confidence && `识别置信度 ${confidence}`}
      </div>
    </figure>
  );
}

function Preview({ cite }: { cite: Citation }) {
  const [data, loaded] = useState<Context>();
  const [issue, failed] = useState("");
  const [retry, refresh] = useState(0);
  const anchor = useRef<HTMLParagraphElement>(null);
  const base =
    "/documents/" + cite.document_id + "/versions/" + cite.version_id;
  const path = base + "/chunks/" + cite.chunk_id + "/context";
  useEffect(() => {
    const c = new AbortController();
    failed("");
    json<Context>(path, { signal: c.signal })
      .then((result) => {
        if (c.signal.aborted) return;
        const focus = result.passages.find((p) => p.id === cite.chunk_id);
        if (
          result.focus_id !== cite.chunk_id ||
          !focus ||
          focus.text !== cite.excerpt ||
          focus.filename !== cite.filename ||
          location(focus) !== location(cite) ||
          focus.section !== cite.section ||
          result.passages.some((p) => p.version_id !== cite.version_id)
        ) {
          failed("版本已不可用");
          return;
        }
        loaded(result);
      })
      .catch((e) => {
        if (!c.signal.aborted)
          failed(
            e instanceof ApiError && [404, 410].includes(e.code)
              ? "版本已不可用"
              : "连接失败",
          );
      });
    return () => c.abort();
  }, [path, cite, retry]);
  useEffect(() => {
    if (data)
      (anchor.current?.querySelector("mark") ?? anchor.current)?.scrollIntoView(
        { block: "center" },
      );
  }, [data]);
  if (issue)
    return (
      <div className="empty" role="status">
        <h2>{issue}</h2>
        <p>
          {issue === "版本已不可用"
            ? "无法读取当时的文档版本，未替换为其他版本。"
            : "请检查本机服务后重试。"}
        </p>
        <button
          onClick={() => {
            loaded(undefined);
            refresh((n) => n + 1);
          }}
        >
          重新核对
        </button>
      </div>
    );
  if (!data)
    return (
      <div className="empty" role="status">
        正在打开原文…
      </div>
    );
  return (
    <>
      <div className="source-title">
        <FileText />
        <div>
          <h2>{cite.filename}</h2>
          <small>
            版本 {data.number} · {location(cite)}
          </small>
        </div>
      </div>
      <div className="paper" tabIndex={0} aria-label="原文摘录">
        {data.passages.map((p, i) => (
          <Fragment key={p.id}>
            {p.section && p.section !== data.passages[i - 1]?.section && (
              <h3>{isOcr(p) ? "OCR 转录 · " + location(p) : p.section}</h3>
            )}
            {p.id === cite.chunk_id && isOcr(cite) && (
              <OcrPage cite={cite} unavailable={failed} />
            )}
            {p.id === cite.chunk_id ? (
              <p className="evidence" ref={anchor}>
                <Excerpt text={p.text} quotes={cite.quotes} />
              </p>
            ) : (
              <p>{p.text}</p>
            )}
          </Fragment>
        ))}
      </div>
      <OriginalFile path={base + "/file"} filename={cite.filename} />
    </>
  );
}

export function Reader({
  selection,
  show,
  inert,
  removed,
}: {
  selection?: Selection;
  show: Target;
  inert: boolean;
  removed: number;
}) {
  const back = useRef<HTMLButtonElement>(null);
  const cite = selection?.entry.citations[selection.index];
  const count = selection?.entry.citations.length ?? 0;
  useEffect(() => {
    if (selection) back.current?.focus();
  }, [selection?.trigger]);
  function close() {
    show(undefined);
    requestAnimationFrame(() => selection?.trigger.focus());
  }
  return (
    <aside
      aria-label="原文"
      className={"reader" + (cite ? " open" : "")}
      inert={inert}
      onKeyDown={(e) => {
        if (e.key === "Escape") close();
      }}
    >
      <header>
        <Quote />
        原文核对
        {selection && (
          <button ref={back} className="back" onClick={close}>
            <ArrowLeft />
            返回对话
          </button>
        )}
      </header>
      {!selection || !cite ? (
        <div className="empty source-hint">
          <span className="quote">
            <Quote />
          </span>
          <h2>在这里核对原文</h2>
          <p>选择回答中的引用，查看对应版本的原文和位置。</p>
        </div>
      ) : (
        <>
          <div className="source-nav">
            <span>
              引用 {selection.index + 1} / {count}
            </span>
            <button
              className="icon"
              aria-label="上一条引用"
              title="上一条引用"
              disabled={!selection.index}
              onClick={() => show({ ...selection, index: selection.index - 1 })}
            >
              <ChevronLeft />
            </button>
            <button
              className="icon"
              aria-label="下一条引用"
              title="下一条引用"
              disabled={selection.index + 1 >= count}
              onClick={() => show({ ...selection, index: selection.index + 1 })}
            >
              <ChevronRight />
            </button>
          </div>
          {removed === cite.document_id ? (
            <div className="empty" role="status">
              版本已不可用
            </div>
          ) : (
            <Preview
              key={[
                selection.entry.id,
                selection.index,
                cite.document_id,
                cite.version_id,
                cite.chunk_id,
              ].join(".")}
              cite={cite}
            />
          )}
        </>
      )}
    </aside>
  );
}
