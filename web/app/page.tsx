"use client";
import { ValidatedForm } from "./validated-form";
import { useLanguage } from "./language";
import type { Key } from "../lib/i18n";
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
  const { t } = useLanguage();
  const modal = useRef<HTMLDialogElement>(null);
  const input = useRef<HTMLInputElement>(null);
  const [error, setError] = useState<Key | "">("");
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
          ? "duplicateCollection"
          : "collectionFailed",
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
        aria-label={t("newCollection")}
        title={t("newCollection")}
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
        <ValidatedForm onSubmit={submit}>
          <h2 id="new-title">{t("newCollection")}</h2>
          <label>
            {t("collectionName")}
            <input
              required
              ref={input}
              maxLength={80}
              pattern=".*\S.*"
              placeholder={t("collectionHint")}
            />
          </label>
          {error && <p role="alert">{t(error)}</p>}
          <div className="actions">
            <button
              type="button"
              disabled={busy}
              onClick={() => modal.current?.close()}
            >
              {t("cancel")}
            </button>
            <button className="primary" disabled={busy}>
              {t("createCollection")}
            </button>
          </div>
        </ValidatedForm>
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
  const { t } = useLanguage();
  const prefix = "atlas." + session.user.id + "." + session.team.id + ".";
  const [collections, setCollections] = useState<Collection[]>([]);
  const libraryName = t("library");
  const defaultLabel = collections.some(
    (item) => item.name !== "Library" && item.name === libraryName,
  )
    ? t("defaultName", { name: libraryName })
    : libraryName;
  const collectionLabel = (item: Collection) =>
    item.name === "Library" ? defaultLabel : item.name;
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
        <h1>{t("libraryOffline")}</h1>
        <p>{t("checkService")}</p>
        <button className="primary" onClick={() => retry((i) => i + 1)}>
          <RefreshCw />
          {t("reconnect")}
        </button>
      </main>
    );
  if (!collection)
    return (
      <main className="empty full" role="status">
        {t("connecting")}
      </main>
    );
  return (
    <div className="workspace">
      {drawer && <div className="scrim" onClick={close} />}
      <aside
        aria-label={t("library")}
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
            aria-label={t("closeLibrary")}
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
              aria-label={t("collections")}
              value={selected}
              onChange={(e) => choose(Number(e.target.value))}
            >
              {collections.map((item) => (
                <option key={item.id} value={item.id}>
                  {collectionLabel(item)}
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
          aria-label={t("openLibrary")}
          onClick={() => setDrawer(true)}
        >
          <PanelLeft />
        </button>
        <BookOpen className="wide" />
        <span className="chat-name">{t("chat")}</span>
        <span className="context" title={collectionLabel(collection)}>
          {collectionLabel(collection)}
        </span>
      </Chat>
    </div>
  );
}
