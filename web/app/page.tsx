"use client";
import { useEffect, useRef, useState, type FormEvent } from "react";
import {
  BookOpen,
  ChevronDown,
  Folder,
  PanelLeft,
  Plus,
  RefreshCw,
  X,
} from "lucide-react";
import { ApiError, library, type Collection } from "../lib/api";
import Documents from "./documents";
import Chat from "./chat";
import { Account, TeamBoundary, TeamPicker, type Active } from "./team";
import { Logo } from "./art";

function NewCollection({ created }: { created: (row: Collection) => void }) {
  const modal = useRef<HTMLDialogElement>(null);
  const input = useRef<HTMLInputElement>(null);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  async function submit(e: FormEvent) {
    e.preventDefault();
    const name = input.current!.value.trim();
    if (busy || !name) return;
    setBusy(true);
    try {
      const item = await library.create(name);
      modal.current?.close();
      created(item);
    } catch (e) {
      setError(
        e instanceof ApiError && e.code === 409
          ? "已有同名集合，请换一个名称。"
          : "创建失败，请检查本机服务后重试。",
      );
    } finally {
      setBusy(false);
    }
  }
  return (
    <>
      <button
        type="button"
        className="icon new"
        aria-label="新建集合"
        title="新建集合"
        onClick={() => {
          setError("");
          input.current!.value = "";
          modal.current?.showModal();
          input.current?.focus();
        }}
      >
        <Plus />
      </button>
      <dialog
        ref={modal}
        aria-labelledby="new-title"
        onCancel={(e) => {
          if (busy) e.preventDefault();
        }}
      >
        <form onSubmit={submit}>
          <h2 id="new-title">新建集合</h2>
          <label>
            集合名称
            <input
              required
              ref={input}
              maxLength={80}
              pattern=".*\S.*"
              placeholder="例如，录音设备"
            />
          </label>
          {error && <p role="alert">{error}</p>}
          <div className="actions">
            <button
              type="button"
              disabled={busy}
              onClick={() => modal.current?.close()}
            >
              取消
            </button>
            <button className="primary" disabled={busy}>
              创建集合
            </button>
          </div>
        </form>
      </dialog>
    </>
  );
}

export default function Page() {
  return (
    <TeamBoundary>
      {(session) => (
        <Library
          key={[
            session.user.id,
            session.team.id,
            session.team.revision,
            session.team.role,
          ].join(".")}
          session={session}
        />
      )}
    </TeamBoundary>
  );
}

function Library({ session }: { session: Active }) {
  const prefix = "atlas." + session.user.id + "." + session.team.id + ".";
  const [collections, setCollections] = useState<Collection[]>([]);
  const [selected, select] = useState(0);
  const [offline, setOffline] = useState(false);
  const [attempt, retry] = useState(0);
  const [removed, setRemoved] = useState(0);
  const [drawer, setDrawer] = useState(false);
  const panel = useRef<HTMLElement>(null);
  const opener = useRef<HTMLButtonElement>(null);
  function choose(id: number) {
    localStorage.setItem(prefix + "collection", String(id));
    select(id);
  }
  useEffect(() => {
    const controller = new AbortController();
    library
      .collections(controller.signal)
      .then((items) => {
        const saved = Number(localStorage.getItem(prefix + "collection"));
        setCollections(items);
        choose(items.find((item) => item.id === saved)?.id ?? items[0].id);
        setOffline(false);
      })
      .catch(() => {
        if (!controller.signal.aborted) setOffline(true);
      });
    return () => controller.abort();
  }, [attempt]);
  function close() {
    setDrawer(false);
    requestAnimationFrame(() => opener.current?.focus());
  }
  useEffect(() => {
    if (!drawer) return;
    const media = matchMedia("(min-width: 901px)");
    const reset = () => setDrawer(false);
    media.addEventListener("change", reset);
    panel.current?.querySelector("button")?.focus();
    return () => media.removeEventListener("change", reset);
  }, [drawer]);
  const collection = collections.find((item) => item.id === selected);
  if (offline)
    return (
      <main className="empty full" role="alert">
        <Logo />
        <h1>暂时无法连接资料库</h1>
        <p>请检查本机 API 和数据库是否已启动。</p>
        <button className="primary" onClick={() => retry((i) => i + 1)}>
          <RefreshCw />
          重新连接
        </button>
      </main>
    );
  if (!collection)
    return (
      <main className="empty full" role="status">
        正在连接本机资料库…
      </main>
    );
  return (
    <div className="workspace">
      {drawer && <div className="scrim" onClick={close} />}
      <aside
        aria-label="资料库"
        ref={panel}
        className={"shelf" + (drawer ? " open" : "")}
        onKeyDown={(e) => {
          if (
            e.key === "Escape" &&
            !panel.current?.querySelector("dialog[open]")
          )
            close();
        }}
      >
        <header className="brand">
          <Logo />
          Atlas AI
          <button
            className="icon mobile"
            aria-label="关闭资料库"
            onClick={close}
          >
            <X />
          </button>
        </header>
        <TeamPicker session={session} />
        <div className="collection-line">
          <div className="select">
            <Folder />
            <select
              aria-label="资料集合"
              value={selected}
              onChange={(e) => choose(Number(e.target.value))}
            >
              {collections.map((item) => (
                <option key={item.id} value={item.id}>
                  {item.name}
                </option>
              ))}
            </select>
            <ChevronDown />
          </div>
          {session.team.role !== "viewer" && (
            <NewCollection
              created={(item) => {
                setCollections((items) => [...items, item]);
                choose(item.id);
              }}
            />
          )}
        </div>
        <Documents
          key={selected}
          role={session.team.role}
          workspaceId={session.team.id}
          id={selected}
          removed={setRemoved}
        />
        <Account session={session} />
      </aside>
      <Chat
        prefix={prefix}
        key={selected}
        id={selected}
        drawer={drawer}
        removed={removed}
      >
        <button
          ref={opener}
          className="mobile icon"
          aria-label="打开资料库"
          onClick={() => setDrawer(true)}
        >
          <PanelLeft />
        </button>
        <BookOpen className="wide" />
        阅读对话<span className="context">{collection.name}</span>
      </Chat>
    </div>
  );
}
