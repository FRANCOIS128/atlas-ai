import type { Key } from "../lib/i18n";
import { ValidatedForm } from "./validated-form";
import { useLanguage } from "./language";
import {
  useEffect,
  useRef,
  useState,
  type FormEvent,
  type ReactNode,
} from "react";
import { Building2, ChevronDown, LogOut, Plus, Users, X } from "lucide-react";
import { ApiError, json, post, selectScope } from "../lib/api";
import { Logo } from "./art";
import "./team.css";

const labels = {
  owner: "teamOwner",
  editor: "teamEditor",
  viewer: "teamViewer",
} as const;
type Role = keyof typeof labels;
type User = { id: number; username: string };
type Workspace = { id: number; name: string; role: Role; revision: number };
type Member = { user_id: number; username: string; role: Role };
type Session = { user: User; teams: Workspace[]; team?: Workspace };
export type Active = Session & { team: Workspace };

function refresh() {
  window.dispatchEvent(new Event("atlas:refresh"));
}
function changedAccount() {
  window.dispatchEvent(new Event("atlas:account"));
}

function Login() {
  const { t } = useLanguage();
  const [busy, wait] = useState(false);
  const [error, fail] = useState<Key | "">("");
  async function login(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    if (busy) return;
    wait(true);
    fail("");
    const form = e.currentTarget;
    const data = new FormData(form);
    try {
      await post("/auth/login", {
        username: String(data.get("username")).trim(),
        password: data.get("password"),
      });
      form.reset();
      changedAccount();
    } catch (error) {
      fail(
        error instanceof ApiError && error.code === 429
          ? "tooMany"
          : error instanceof ApiError && [401, 422].includes(error.code)
            ? "invalidLogin"
            : "loginOffline",
      );
    } finally {
      wait(false);
    }
  }
  return (
    <main className="sign-in">
      <section>
        <div className="product">
          <Logo />
          Atlas AI
        </div>
        <h1>{t("loginHeading")}</h1>
        <p>{t("loginHint")}</p>
        <ValidatedForm onSubmit={login}>
          <label>
            {t("username")}
            <input
              name="username"
              autoComplete="username"
              autoCapitalize="none"
              spellCheck={false}
              required
              maxLength={48}
            />
          </label>
          <label>
            {t("password")}
            <input
              name="password"
              type="password"
              autoComplete="current-password"
              required
            />
          </label>
          {error && <p role="alert">{t(error)}</p>}
          <button className="primary" disabled={busy}>
            {t(busy ? "signingIn" : "login")}
          </button>
        </ValidatedForm>
      </section>
    </main>
  );
}

function accountKey(id: number) {
  return "atlas." + id + ".workspace";
}

function Members({ team }: { team: Workspace }) {
  const { t } = useLanguage();
  const ref = useRef<HTMLDialogElement>(null);
  const confirmation = useRef<HTMLDialogElement>(null);
  const [pendingRemoval, confirmRemoval] = useState<Member>();
  useEffect(() => {
    if (pendingRemoval) confirmation.current?.showModal();
  }, [pendingRemoval]);
  const [rows, setRows] = useState<Member[]>([]);
  const [name, setName] = useState("");
  const [role, setRole] = useState<Role>("viewer");
  const [busy, setBusy] = useState(false);
  const [error, fail] = useState<Key | "">("");
  const path = "/workspaces/" + team.id + "/members";
  async function open() {
    setBusy(true);
    fail("");
    setName("");
    setRole("viewer");
    setRows([]);
    ref.current?.showModal();
    try {
      setRows(await json<Member[]>(path));
    } catch {
      fail("teamLoadFailure");
    } finally {
      setBusy(false);
    }
  }
  async function save(remove?: Member) {
    if (busy) return;
    fail("");
    setBusy(true);
    try {
      if (remove) await json(path + "/" + remove.user_id, { method: "DELETE" });
      else await post(path, { username: name.trim(), role });
      ref.current?.close();
      refresh();
    } catch (e) {
      fail(
        e instanceof ApiError && e.code === 409
          ? "teamLastOwner"
          : e instanceof ApiError && [404, 422].includes(e.code)
            ? "teamAccountMissing"
            : "teamChangeFailure",
      );
    } finally {
      setBusy(false);
    }
  }
  return (
    <>
      <button
        aria-label={t("teamManage")}
        title={t("teamManage")}
        className="icon"
        onClick={open}
      >
        <Users />
      </button>
      <dialog ref={ref} aria-labelledby="members-title" className="members">
        <div className="dialog-title">
          <h2 id="members-title">{t("teamManage")}</h2>
          <button
            className="icon"
            aria-label={t("teamClose")}
            onClick={() => ref.current?.close()}
          >
            <X />
          </button>
        </div>
        <p>{t("teamHint")}</p>
        <ul>
          {rows.map((m) => (
            <li key={m.user_id}>
              <button
                disabled={busy}
                onClick={() => {
                  setName(m.username);
                  setRole(m.role);
                }}
              >
                <span>{m.username}</span>
                <small>{t(labels[m.role])}</small>
              </button>
              <button
                className="remove-member"
                disabled={busy}
                aria-label={t("teamRemoveMember", { name: m.username })}
                onClick={() => confirmRemoval(m)}
              >
                {t("teamRemove")}
              </button>
            </li>
          ))}
        </ul>
        <ValidatedForm
          onSubmit={(e) => {
            e.preventDefault();
            void save();
          }}
        >
          <label>
            {t("teamUsername")}
            <input
              value={name}
              required
              onChange={(e) => setName(e.target.value)}
              maxLength={48}
              autoComplete="off"
            />
          </label>
          <label>
            {t("teamRole")}
            <select
              aria-label={t("teamRole")}
              value={role}
              onChange={(e) => setRole(e.target.value as Role)}
            >
              {Object.entries(labels).map(([id, text]) => (
                <option key={id} value={id}>
                  {t(text)}
                </option>
              ))}
            </select>
          </label>
          {error && <p role="alert">{t(error)}</p>}
          <button className="primary" disabled={busy || !rows.length}>
            {t("teamSaveMember")}
          </button>
        </ValidatedForm>
      </dialog>
      <dialog
        ref={confirmation}
        aria-labelledby="remove-title"
        onClose={() => confirmRemoval(undefined)}
      >
        <h2 id="remove-title">
          {t("teamRemoveConfirm", { name: pendingRemoval?.username ?? "" })}
        </h2>
        <div className="actions">
          <button onClick={() => confirmation.current?.close()}>
            {t("cancel")}
          </button>
          <button
            className="danger"
            disabled={!pendingRemoval}
            onClick={() => {
              confirmation.current?.close();
              if (pendingRemoval) void save(pendingRemoval);
            }}
          >
            {t("teamRemove")}
          </button>
        </div>
      </dialog>
    </>
  );
}

function CreateTeam({ user }: { user: User }) {
  const { t } = useLanguage();
  const modal = useRef<HTMLDialogElement>(null);
  const [error, fail] = useState<Key | "">("");
  const [busy, setBusy] = useState(false);
  async function submit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    if (busy) return;
    setBusy(true);
    fail("");
    try {
      const team = await post<Workspace>("/workspaces", {
        name: String(new FormData(e.currentTarget).get("name")).trim(),
      });
      sessionStorage.setItem(accountKey(user.id), String(team.id));
      modal.current?.close();
      refresh();
    } catch {
      fail("teamCreateFailure");
    } finally {
      setBusy(false);
    }
  }
  return (
    <>
      <button
        className="icon"
        aria-label={t("teamNew")}
        title={t("teamNew")}
        onClick={() => {
          fail("");
          modal.current?.showModal();
        }}
      >
        <Plus />
      </button>
      <dialog ref={modal} aria-labelledby="workspace-title">
        <ValidatedForm onSubmit={submit}>
          <h2 id="workspace-title">{t("teamNew")}</h2>
          <label>
            {t("teamName")}
            <input name="name" maxLength={80} required />
          </label>
          {error && <p role="alert">{t(error)}</p>}
          <div className="actions">
            <button type="button" onClick={() => modal.current?.close()}>
              {t("cancel")}
            </button>
            <button className="primary" disabled={busy}>
              {t("teamCreate")}
            </button>
          </div>
        </ValidatedForm>
      </dialog>
    </>
  );
}

export function TeamPicker({ session }: { session: Active }) {
  const { t } = useLanguage();
  const { user, team, teams } = session;
  const personal = t("teamPersonal");
  const label = teams.some((item) => item.id !== 1 && item.name === personal)
    ? t("defaultName", { name: personal })
    : personal;
  return (
    <div className="team-switch">
      <div className="select">
        <Building2 />
        <select
          aria-label={t("teamWorkspace")}
          value={team.id}
          onChange={(e) => {
            sessionStorage.setItem(accountKey(user.id), e.target.value);
            window.dispatchEvent(new Event("atlas:switch"));
          }}
        >
          {teams.map((item) => (
            <option key={item.id} value={item.id}>
              {item.id === 1 && item.name === "Personal" ? label : item.name}
            </option>
          ))}
        </select>
        <ChevronDown />
      </div>
      <CreateTeam user={user} />
    </div>
  );
}
export function Account({ session }: { session: Session }) {
  const { t } = useLanguage();
  const { user, team } = session;
  return (
    <footer className="team-account">
      <div>
        <strong>{user.username}</strong>
        <small>{t(team ? labels[team.role] : "teamLocal")}</small>
      </div>
      {team?.role === "owner" && <Members team={team} />}
      <button
        aria-label={t("teamLogout")}
        className="icon"
        title={t("teamLogout")}
        onClick={() => window.dispatchEvent(new Event("atlas:logout"))}
      >
        <LogOut />
      </button>
    </footer>
  );
}

type View = Session | "loading" | "anonymous" | "offline" | "logout-failed";
export function TeamBoundary({
  children,
}: {
  children: (session: Active) => ReactNode;
}) {
  const { t } = useLanguage();
  const [view, show] = useState<View>("loading");
  useEffect(() => {
    let active = true,
      signingOut = false;
    let pending: AbortController | undefined;
    let current: Session | undefined;
    let logoutAccount: number | undefined;
    let queued = false;
    function clear(next: View) {
      pending?.abort();
      current = undefined;
      selectScope();
      show(next);
    }
    async function sync() {
      if (!active || signingOut || logoutAccount !== undefined) return;
      if (pending && !pending.signal.aborted) {
        queued = true;
        return;
      }
      queued = false;
      const task = new AbortController();
      pending = task;
      const signal = AbortSignal.any([task.signal, AbortSignal.timeout(8000)]);
      try {
        const { user } = await json<{ user: User | null }>("/auth/status", {
          signal,
        });
        if (task.signal.aborted) return;
        if (!user) {
          clear("anonymous");
          return;
        }
        const teams = await json<Workspace[]>("/workspaces", {
          signal,
          headers: { "X-Atlas-Account": String(user.id) },
        });
        if (task.signal.aborted) return;
        const key = accountKey(user.id);
        const team =
          teams.find((t) => t.id === Number(sessionStorage.getItem(key))) ??
          teams[0];
        if (team) sessionStorage.setItem(key, String(team.id));
        const next = { user, team, teams };
        if (JSON.stringify(next) === JSON.stringify(current)) return;
        if (
          current?.user.id !== user.id ||
          current.team?.id !== team?.id ||
          current.team?.revision !== team?.revision ||
          current.team?.role !== team?.role
        )
          selectScope(user.id, team?.id);
        current = next;
        show(next);
      } catch {
        if (!task.signal.aborted) clear("offline");
      } finally {
        if (pending === task) {
          pending = undefined;
          if (queued) void sync();
        }
      }
    }
    function reset() {
      if (signingOut || logoutAccount !== undefined) return;
      clear("loading");
      void sync();
    }
    async function logout() {
      if (signingOut) return;
      signingOut = true;
      logoutAccount ??= current?.user.id;
      const account = logoutAccount;
      clear("loading");
      try {
        await json("/auth/logout", {
          method: "POST",
          headers: account ? { "X-Atlas-Account": String(account) } : {},
          signal: AbortSignal.timeout(8000),
        });
      } catch (e) {
        if (!(e instanceof ApiError && e.code === 401)) {
          if (active) show("logout-failed");
          return;
        }
      } finally {
        signingOut = false;
      }
      logoutAccount = undefined;
      if (active) changedAccount();
    }
    const channel = new BroadcastChannel("atlas-session");
    channel.onmessage = reset;
    function notify() {
      // Use the listening channel so that only other tabs receive the broadcast.
      channel.postMessage("refresh");
      reset();
    }
    window.addEventListener("atlas:account", notify);
    const timer = window.setInterval(() => {
      if (current && !pending) void sync();
    }, 3000);
    window.addEventListener("atlas:logout", logout);
    window.addEventListener("atlas:switch", reset);
    window.addEventListener("atlas:refresh", sync);
    window.addEventListener("focus", sync);
    const restore = (e: PageTransitionEvent) => {
      if (e.persisted) reset();
    };
    window.addEventListener("pageshow", restore);
    void sync();
    return () => {
      active = false;
      pending?.abort();
      selectScope();
      window.removeEventListener("atlas:account", notify);
      channel.close();
      window.clearInterval(timer);
      window.removeEventListener("atlas:logout", logout);
      window.removeEventListener("atlas:switch", reset);
      window.removeEventListener("atlas:refresh", sync);
      window.removeEventListener("focus", sync);
      window.removeEventListener("pageshow", restore);
    };
  }, []);
  if (view === "loading")
    return (
      <main className="empty full" role="status">
        {t("connecting")}
      </main>
    );
  if (view === "anonymous") return <Login />;
  if (view === "offline" || view === "logout-failed")
    return (
      <main role="alert" className="empty full">
        <Logo />
        <h1>
          {t(view === "offline" ? "libraryOffline" : "teamLogoutFailure")}
        </h1>
        <p>{t("checkService")}</p>
        {view === "offline" ? (
          <button className="primary" onClick={refresh}>
            {t("reconnect")}
          </button>
        ) : (
          <button
            className="primary"
            onClick={() => window.dispatchEvent(new Event("atlas:logout"))}
          >
            {t("teamLogoutRetry")}
          </button>
        )}
      </main>
    );
  if (!view.team)
    return (
      <main className="empty full">
        <Logo />
        <h1>{t("teamNone")}</h1>
        <p>{t("teamRequest")}</p>
        <CreateTeam user={view.user} />
        <Account session={view} />
      </main>
    );
  return children({ ...view, team: view.team });
}
