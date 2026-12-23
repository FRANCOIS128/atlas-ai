import { useEffect, useRef, useState, type FormEvent } from "react";
import { json, post, type DocumentInfo } from "../lib/api";

type Member = {
  user_id: number;
  username: string;
  role: "owner" | "editor" | "viewer";
};
type Access = "read" | "write";
type Policy = {
  restricted: boolean;
  grants: { user_id: number; access: Access }[];
};

export default function Permissions({
  doc,
  workspaceId,
  close,
}: {
  doc: DocumentInfo;
  workspaceId: number;
  close: () => void;
}) {
  const modal = useRef<HTMLDialogElement>(null);
  const [policy, setPolicy] = useState<Policy>();
  const [members, setMembers] = useState<Member[]>([]);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const path = "/documents/" + doc.id + "/permissions";

  useEffect(() => {
    const controller = new AbortController();
    const { signal } = controller;
    modal.current?.showModal();
    Promise.all([
      json<Policy>(path, { signal }),
      json<Member[]>("/workspaces/" + workspaceId + "/members", { signal }),
    ])
      .then(([current, team]) => {
        if (signal.aborted) return;
        setMembers(team.filter((m) => m.role !== "owner"));
        setPolicy(current);
      })
      .catch(() => {
        if (!signal.aborted) setError("无法读取权限，请关闭后重试。");
      });
    return () => controller.abort();
  }, [path, workspaceId]);

  async function save(event: FormEvent) {
    event.preventDefault();
    if (busy || !policy) return;
    setBusy(true);
    setError("");
    try {
      await post(
        path,
        policy.restricted ? policy : { restricted: false, grants: [] },
      );
      modal.current?.close();
      window.dispatchEvent(new Event("atlas:refresh"));
    } catch {
      setError("保存失败，请重新打开并检查成员权限。");
      setBusy(false);
    }
  }

  return (
    <dialog
      className="permission-dialog"
      ref={modal}
      aria-labelledby="permission-title"
      onClose={close}
      onCancel={(event) => {
        if (busy) event.preventDefault();
      }}
    >
      <form onSubmit={save}>
        <div>
          <h2 id="permission-title">文档权限</h2>
          <p>{doc.filename}</p>
        </div>
        {policy ? (
          <>
            <label className="restriction">
              <input
                type="checkbox"
                checked={policy.restricted}
                disabled={busy}
                onChange={(event) =>
                  setPolicy({ ...policy, restricted: event.target.checked })
                }
              />
              限制访问
            </label>
            <p>
              {policy.restricted
                ? "所有者始终可以访问。其他成员需要单独授权，权限以工作区角色为上限。"
                : "所有成员按工作区角色访问。保存时会清除单独授权。"}
            </p>
            {policy.restricted && (
              <div className="grant-list">
                {members.length === 0 && <p>暂无其他成员。</p>}
                {members.map(({ user_id, username, role }) => {
                  const access = policy.grants.find(
                    (g) => g.user_id === user_id,
                  )?.access;
                  return (
                    <label key={user_id}>
                      <span>{username}</span>
                      <select
                        aria-label={username + " 的文档权限"}
                        value={access ?? "none"}
                        disabled={busy}
                        onChange={(event) => {
                          const next = event.target.value;
                          const grants = policy.grants.filter(
                            (g) => g.user_id !== user_id,
                          );
                          if (next === "read" || next === "write")
                            grants.push({ user_id, access: next });
                          setPolicy({ ...policy, grants });
                        }}
                      >
                        <option value="none">无权访问</option>
                        <option value="read">只读</option>
                        {role === "editor" && (
                          <option value="write">可编辑</option>
                        )}
                        {role === "viewer" && access === "write" && (
                          <option value="write" disabled>
                            仅可读取
                          </option>
                        )}
                      </select>
                    </label>
                  );
                })}
              </div>
            )}
          </>
        ) : (
          !error && <p role="status">正在读取权限…</p>
        )}
        {error && <p role="alert">{error}</p>}
        <div className="actions">
          <button
            type="button"
            disabled={busy}
            onClick={() => modal.current?.close()}
          >
            取消
          </button>
          <button className="primary" disabled={!policy || busy}>
            保存权限
          </button>
        </div>
      </form>
    </dialog>
  );
}
