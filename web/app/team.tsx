import type { Key } from "../lib/i18n";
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

const labels = { owner: "所有者", editor: "编辑者", viewer: "只读成员" };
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
        <form onSubmit={login}>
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
        </form>
      </section>
    </main>
  );
}

function accountKey(id: number) {
  return "atlas." + id + ".workspace";
}

function Members({ team }: { team: Workspace }) {
  const ref = useRef<HTMLDialogElement>(null);
  const [rows, setRows] = useState<Member[]>([]);
  const [name, setName] = useState("");
  const [role, setRole] = useState<Role>("viewer");
  const [busy, setBusy] = useState(false);
  const [error, fail] = useState("");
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
      fail("无法读取成员列表，请重新打开。");
    } finally {
      setBusy(false);
    }
  }
  async function save(remove?: Member) {
    if (
      busy ||
      (remove &&
        !window.confirm("移除 " + remove.username + " 对此工作区的访问权限？"))
    )
      return;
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
          ? "请先指定另一位所有者。"
          : e instanceof ApiError && [404, 422].includes(e.code)
            ? "找不到本地账号，请核对用户名。"
            : "暂时无法更改成员，请检查权限或连接。",
      );
    } finally {
      setBusy(false);
    }
  }
  return (
    <>
      <button
        aria-label="成员管理"
        title="成员管理"
        className="icon"
        onClick={open}
      >
        <Users />
      </button>
      <dialog ref={ref} aria-labelledby="members-title" className="members">
        <div className="dialog-title">
          <h2 id="members-title">成员管理</h2>
          <button
            className="icon"
            aria-label="关闭成员管理"
            onClick={() => ref.current?.close()}
          >
            <X />
          </button>
        </div>
        <p>选择成员修改角色，或输入已有的本地用户名。</p>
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
                <small>{labels[m.role]}</small>
              </button>
              <button
                className="remove-member"
                disabled={busy}
                aria-label={"移除 " + m.username}
                onClick={() => save(m)}
              >
                移除
              </button>
            </li>
          ))}
        </ul>
        <form
          onSubmit={(e) => {
            e.preventDefault();
            void save();
          }}
        >
          <label>
            成员用户名
            <input
              value={name}
              required
              onChange={(e) => setName(e.target.value)}
              maxLength={48}
              autoComplete="off"
            />
          </label>
          <label>
            角色
            <select
              aria-label="角色"
              value={role}
              onChange={(e) => setRole(e.target.value as Role)}
            >
              {Object.entries(labels).map(([id, text]) => (
                <option key={id} value={id}>
                  {text}
                </option>
              ))}
            </select>
          </label>
          {error && <p role="alert">{error}</p>}
          <button className="primary" disabled={busy || !rows.length}>
            保存成员
          </button>
        </form>
      </dialog>
    </>
  );
}

function CreateTeam({ user }: { user: User }) {
  const modal = useRef<HTMLDialogElement>(null);
  const [error, fail] = useState("");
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
      fail("创建失败，请检查工作区名称和本机服务。");
    } finally {
      setBusy(false);
    }
  }
  return (
    <>
      <button
        className="icon"
        aria-label="新建工作区"
        title="新建工作区"
        onClick={() => {
          fail("");
          modal.current?.showModal();
        }}
      >
        <Plus />
      </button>
      <dialog ref={modal} aria-labelledby="workspace-title">
        <form onSubmit={submit}>
          <h2 id="workspace-title">新建工作区</h2>
          <label>
            工作区名称
            <input name="name" maxLength={80} required />
          </label>
          {error && <p role="alert">{error}</p>}
          <div className="actions">
            <button type="button" onClick={() => modal.current?.close()}>
              取消
            </button>
            <button className="primary" disabled={busy}>
              创建工作区
            </button>
          </div>
        </form>
      </dialog>
    </>
  );
}

export function TeamPicker({ session }: { session: Active }) {
  const { user, team, teams } = session;
  return (
    <div className="team-switch">
      <div className="select">
        <Building2 />
        <select
          aria-label="工作区"
          value={team.id}
          onChange={(e) => {
            sessionStorage.setItem(accountKey(user.id), e.target.value);
            window.dispatchEvent(new Event("atlas:switch"));
          }}
        >
          {teams.map((t) => (
            <option key={t.id} value={t.id}>
              {t.name}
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
  const { user, team } = session;
  return (
    <footer className="team-account">
      <div>
        <strong>{user.username}</strong>
        <small>{team ? labels[team.role] : "本地账号"}</small>
      </div>
      {team?.role === "owner" && <Members team={team} />}
      <button
        aria-label="退出登录"
        className="icon"
        title="退出登录"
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
          {view === "offline" ? "暂时无法连接资料库" : "退出登录尚未确认"}
        </h1>
        <p>请检查本机 API 和数据库是否已启动。</p>
        {view === "offline" ? (
          <button className="primary" onClick={refresh}>
            重新连接
          </button>
        ) : (
          <button
            className="primary"
            onClick={() => window.dispatchEvent(new Event("atlas:logout"))}
          >
            重试退出
          </button>
        )}
      </main>
    );
  if (!view.team)
    return (
      <main className="empty full">
        <Logo />
        <h1>无可用工作区</h1>
        <p>请联系本机所有者添加成员，或新建工作区。</p>
        <CreateTeam user={view.user} />
        <Account session={view} />
      </main>
    );
  return children({ ...view, team: view.team });
}
