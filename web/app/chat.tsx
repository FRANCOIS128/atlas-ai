import { useLanguage } from "./language";
import type { Key } from "../lib/i18n";
import { useEffect, useRef, useState } from "react";
import {
  ArrowUp,
  ArrowUpRight,
  History,
  RefreshCw,
  Square,
  SquarePen,
  X,
} from "lucide-react";
import { json, post, scopedSignal } from "../lib/api";
import { streamTurn, type Entry, type RetrievalOptions } from "../lib/stream";
import { Book, Logo } from "./art";
import "./chat.css";
import { CitedAnswer, Reader, type Selection } from "./reader";

type Thread = { id: number; title: string };
type Pending = { question: string; request_id: string; stage: Key };
const failures: Record<string, Key> = {
  interrupted: "interrupted",
  cancelled: "cancelled",
  model_timeout: "modelTimeout",
  model_unavailable: "unavailableModel",
  model_mismatch: "mismatch",
  model_error: "modelError",
  invalid_citation: "invalidCitation",
  source_changed: "sourceChanged",
};

export default function Chat({
  prefix,
  id,
  drawer,
  removed,
  children,
}: {
  prefix: string;
  id: number;
  drawer: boolean;
  removed: number;
  children: React.ReactNode;
}) {
  const { t, locale } = useLanguage();
  const [selection, show] = useState<Selection>();
  const root = "/collections/" + id + "/conversations";
  const storageKey = prefix + "thread." + id;
  const [threads, setThreads] = useState<Thread[]>([]);
  const [thread, setThread] = useState(0);
  const [messages, setMessages] = useState<Entry[]>([]);
  const [draft, setDraft] = useState("");
  const [pending, setPending] = useState<Pending>();
  const [busy, loading] = useState(true);
  const [unavailable, setUnavailable] = useState(false);
  const history = useRef<HTMLDialogElement>(null);
  const input = useRef<HTMLTextAreaElement>(null);
  const log = useRef<HTMLDivElement>(null);
  const followLatest = useRef(true);
  const task = useRef<AbortController | null>(null);
  const list = useRef<AbortController | null>(null);

  function remember(target: number) {
    setThread(target);
    localStorage.setItem(storageKey, String(target));
  }
  function detach() {
    task.current?.abort();
    task.current = null;
    list.current?.abort();
    list.current = null;
  }
  async function open(target: number, initial = false) {
    detach();
    followLatest.current = true;
    history.current?.close();
    show(undefined);
    setMessages([]);
    setPending(undefined);
    setUnavailable(false);
    setDraft("");
    loading(true);
    const controller = new AbortController();
    list.current = controller;
    const options = { signal: controller.signal };
    try {
      if (initial) {
        const items = await json<Thread[]>(root, options);
        if (controller.signal.aborted) return;
        setThreads(items);
        if (!items.some((t) => t.id === target)) target = 0;
      }
      remember(target);
      const items = target
        ? await json<Entry[]>(root + "/" + target + "/messages", options)
        : [];
      if (!controller.signal.aborted) setMessages(items);
    } catch {
      if (!controller.signal.aborted) setUnavailable(true);
    } finally {
      if (!controller.signal.aborted) {
        loading(false);
        list.current = null;
      }
    }
  }
  useEffect(() => {
    open(Number(localStorage.getItem(storageKey)), true);
    return detach;
  }, [id]);
  useEffect(() => {
    if (followLatest.current && log.current)
      log.current.scrollTop = log.current.scrollHeight;
  }, [messages, pending]);
  function focus() {
    requestAnimationFrame(() => input.current?.focus());
  }

  async function send(value: string, options?: RetrievalOptions) {
    const question = value.trim();
    if (!question || task.current || list.current || busy || unavailable)
      return;
    const request_id = crypto.randomUUID();
    const controller = new AbortController();
    task.current = controller;
    const scope = scopedSignal();
    const current = () => task.current === controller && !scope.aborted;
    const body = {
      question,
      ui_language: locale,
      request_id,
      strategy: options?.strategy,
      document_ids: options?.document_ids,
      top_k: options?.top_k,
    };
    const progress = (stage: Key) => {
      if (current()) setPending({ ...body, stage });
    };
    followLatest.current = true;
    input.current?.focus();
    progress("preparing");
    setDraft("");
    let target = thread;
    const timeout = window.setTimeout(
      () => controller.abort(new DOMException("Timeout", "TimeoutError")),
      360000,
    );
    try {
      if (!target) {
        const item = await post<Thread>(
          root,
          { title: Array.from(question).slice(0, 54).join("") },
          controller.signal,
        );
        if (!current()) return;
        target = item.id;
        remember(target);
        setThreads((all) => [item, ...all]);
      }
      const entry = await streamTurn(
        root + "/" + target + "/stream",
        body,
        controller.signal,
        (event) =>
          progress(event.type === "retrieval" ? "retrieving" : "generating"),
      );
      if (current()) setMessages((old) => [...old, entry]);
    } catch {
      if (!current()) return;
      const stopped =
        controller.signal.aborted &&
        controller.signal.reason?.name === "AbortError";
      let entry: Entry | undefined;
      // A terminal write can win the race against a lost response or a stop.
      if (target) {
        const base = root + "/" + target + "/messages";
        try {
          if (stopped)
            entry = await post<Entry>(
              base + "/" + request_id + "/cancel",
              {},
              AbortSignal.timeout(5000),
            );
          else
            entry = (
              await json<Entry[]>(base, { signal: AbortSignal.timeout(5000) })
            ).find((item) => item.request_id === request_id);
        } catch {
          /* Keep a local retry option while the API is unavailable. */
        }
      }
      const fallback: Entry = {
        ...body,
        retrieval: { options },
        conversation_id: target,
        id: 0,
        status: stopped ? "cancelled" : "interrupted",
        answer: "",
        citations: [],
      };
      if (current()) setMessages((old) => [...old, entry ?? fallback]);
    } finally {
      clearTimeout(timeout);
      if (current()) {
        task.current = null;
        setPending(undefined);
      }
    }
  }

  return (
    <>
      <main className="center" inert={drawer}>
        <header className="chat-header">
          {children}
          <button
            className="icon"
            title={t("history")}
            aria-label={t("history")}
            onClick={() => history.current?.showModal()}
          >
            <History />
          </button>
          <button
            className="icon"
            title={t("newChat")}
            aria-label={t("newChat")}
            onClick={() => {
              open(0);
              focus();
            }}
          >
            <SquarePen />
          </button>
        </header>
        <dialog
          className="history"
          ref={history}
          aria-labelledby="history-title"
        >
          <div className="history-head">
            <h2 id="history-title">{t("history")}</h2>
            <button
              className="icon"
              aria-label={t("closeHistory")}
              onClick={() => history.current?.close()}
            >
              <X />
            </button>
          </div>
          {!threads.length && <p>{t("noHistory")}</p>}
          {threads.map((item) => (
            <button
              className="thread"
              key={item.id}
              aria-current={item.id === thread}
              onClick={() => {
                open(item.id);
                focus();
              }}
            >
              {item.title}
            </button>
          ))}
        </dialog>
        {busy ? (
          <div role="status" className="empty">
            {t("loadingChat")}
          </div>
        ) : unavailable ? (
          <div className="empty">
            <p role="alert">{t("historyFailed")}</p>
            <button
              onClick={() =>
                open(Number(localStorage.getItem(storageKey)), true)
              }
            >
              {t("reload")}
            </button>
          </div>
        ) : !messages.length && !pending ? (
          <div className="empty intro">
            <Book />
            <h1>{t("intro")}</h1>
            <p>{t("introHint")}</p>
            {!draft && (
              <div className="examples" role="group" aria-label={t("examples")}>
                {(
                  [
                    "finchChanges",
                    "finchLonger",
                    "finchSeconds",
                    "finchRefund",
                  ] as const
                ).map((key) => (
                  <button
                    key={key}
                    type="button"
                    onClick={() => {
                      setDraft(t(key));
                      focus();
                    }}
                  >
                    {t(key)}
                    <ArrowUpRight aria-hidden="true" />
                  </button>
                ))}
              </div>
            )}
          </div>
        ) : (
          <div
            className="log"
            role="log"
            aria-label={t("transcript")}
            tabIndex={0}
            ref={log}
            onScroll={({ currentTarget: el }) => {
              followLatest.current =
                el.scrollHeight - el.scrollTop - el.clientHeight <= 48;
            }}
          >
            {messages.map((item) => (
              <article className="turn" key={item.request_id}>
                <div className="question">{item.question}</div>
                <div className="byline">
                  <Logo />
                  Atlas AI
                </div>
                {item.retrieval?.degraded && (
                  <p role="status">
                    {item.retrieval.degraded === "forced_dense"
                      ? t("dense")
                      : t("rrf")}
                  </p>
                )}
                {failures[item.status] ? (
                  <div className="failure">
                    <p>{t(failures[item.status])}</p>
                    <button
                      aria-label={t("retryAnswer")}
                      disabled={!!pending}
                      onClick={() =>
                        send(item.question, item.retrieval?.options)
                      }
                    >
                      <RefreshCw />
                      {t("retry")}
                    </button>
                  </div>
                ) : (
                  <div className="response">
                    {item.status === "empty_library" && (
                      <strong>{t("emptyLibrary")}</strong>
                    )}
                    {item.status === "insufficient_evidence" && (
                      <strong>{t("insufficient")}</strong>
                    )}
                    <CitedAnswer
                      entry={item}
                      selection={selection}
                      show={show}
                    />
                  </div>
                )}
              </article>
            ))}
            {pending && (
              <div className="turn">
                <div className="question">{pending.question}</div>
                <div className="byline" role="status">
                  <Logo />
                  {t(pending.stage)}…
                </div>
              </div>
            )}
          </div>
        )}
        <form
          className="composer"
          onSubmit={(e) => {
            e.preventDefault();
            send(draft);
          }}
        >
          <div>
            <textarea
              aria-label={t("ask")}
              value={draft}
              disabled={busy || unavailable}
              rows={2}
              maxLength={800}
              placeholder={t("questionHint")}
              ref={input}
              onChange={(e) => setDraft(e.target.value)}
              onKeyDown={(e) => {
                if (
                  e.key === "Enter" &&
                  !e.shiftKey &&
                  !e.nativeEvent.isComposing &&
                  e.keyCode !== 229
                ) {
                  e.preventDefault();
                  if (!e.repeat) send(draft);
                }
              }}
            />
            {pending ? (
              <button
                key="stop"
                type="button"
                className="primary icon"
                aria-label={t("stop")}
                title={t("stop")}
                onClick={() => {
                  task.current?.abort();
                  input.current?.focus();
                }}
              >
                <Square fill="currentColor" />
              </button>
            ) : (
              <button
                key="send"
                className="primary icon"
                disabled={!draft.trim() || busy || unavailable}
                aria-label={t("send")}
                title={t("send")}
              >
                <ArrowUp />
              </button>
            )}
          </div>
          <small>
            {t("scope")}
            <span>{t("shortcuts")}</span>
          </small>
        </form>
      </main>
      <Reader
        selection={selection}
        show={show}
        inert={drawer}
        removed={removed}
      />
    </>
  );
}
