import type { Key } from "../lib/i18n";
import { useLanguage } from "./language";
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
  const { t } = useLanguage();
  const modal = useRef<HTMLDialogElement>(null);
  const [policy, setPolicy] = useState<Policy>();
  const [members, setMembers] = useState<Member[]>([]);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<Key | "">("");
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
        if (!signal.aborted) setError("teamPermissionsFailure");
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
      setError("teamPermissionsSaveFailure");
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
          <h2 id="permission-title">{t("teamPermissions")}</h2>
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
              {t("teamRestrict")}
            </label>
            <p>
              {t(
                policy.restricted
                  ? "teamRestrictedHint"
                  : "teamUnrestrictedHint",
              )}
            </p>
            {policy.restricted && (
              <div className="grant-list">
                {members.length === 0 && <p>{t("teamNoMembers")}</p>}
                {members.map(({ user_id, username, role }) => {
                  const access = policy.grants.find(
                    (g) => g.user_id === user_id,
                  )?.access;
                  return (
                    <label key={user_id}>
                      <span>{username}</span>
                      <select
                        aria-label={t("teamMemberPermissions", {
                          name: username,
                        })}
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
                        <option value="none">{t("teamNoAccess")}</option>
                        <option value="read">{t("teamRead")}</option>
                        {role === "editor" && (
                          <option value="write">{t("teamWrite")}</option>
                        )}
                        {role === "viewer" && access === "write" && (
                          <option value="write" disabled>
                            {t("teamReadOnly")}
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
          !error && <p role="status">{t("teamLoadingPermissions")}</p>
        )}
        {error && <p role="alert">{t(error)}</p>}
        <div className="actions">
          <button
            type="button"
            disabled={busy}
            onClick={() => modal.current?.close()}
          >
            {t("cancel")}
          </button>
          <button className="primary" disabled={!policy || busy}>
            {t("teamSavePermissions")}
          </button>
        </div>
      </form>
    </dialog>
  );
}
