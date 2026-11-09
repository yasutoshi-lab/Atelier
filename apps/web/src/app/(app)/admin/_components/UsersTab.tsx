"use client";

// 利用者の一覧と操作（ui-requirements 4.8）。行を選ぶと下に操作欄（メールアドレス・作成日・
// 役割の変更・パスワードの再設定・無効化）。一時パスワードは発行した直後に 1 度だけ出す。

import { useMemo, useState } from "react";
import useSWR, { useSWRConfig } from "swr";
import { Avatar, Badge, Button, Dialog, Notice, Spinner, TextInput, type NoticeTone } from "@/components/ui";
import { api } from "@/lib/api";
import { describeError } from "@/lib/errors";
import type { AdminUser, PasswordResetOut } from "@/lib/types";
import { formatDate, formatRecent } from "@/app/(app)/account/_lib/datetime";
import { listFrom } from "./list";
import styles from "./Admin.module.css";

export const USERS_KEY = "/api/admin/users";

/** 名前・GitHub のユーザー名・メールアドレスの部分一致（大文字小文字を区別しない）。 */
export function filterUsers(users: AdminUser[], q: string): AdminUser[] {
  const needle = q.trim().toLowerCase();
  if (!needle) return users;
  return users.filter((u) =>
    [u.display_name, u.github?.login, u.email].some((v) => v?.toLowerCase().includes(needle)),
  );
}

type Confirm = { kind: "role" | "disable" | "enable" | "password"; user: AdminUser } | null;

export function UsersTab({ currentUserId }: { currentUserId?: string }) {
  const { mutate } = useSWRConfig();
  const { data, error, isLoading } = useSWR<{ users: AdminUser[] }>(USERS_KEY);
  const users = listFrom<AdminUser>(data, "users");
  const [q, setQ] = useState("");
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [confirm, setConfirm] = useState<Confirm>(null);
  const [notice, setNotice] = useState<{ tone: NoticeTone; text: React.ReactNode } | null>(null);
  const [busy, setBusy] = useState(false);

  const shown = useMemo(() => filterUsers(users, q), [users, q]);
  const selected = users.find((u) => u.id === selectedId) ?? null;

  async function perform(c: NonNullable<Confirm>) {
    setBusy(true);
    try {
      const path = `${USERS_KEY}/${encodeURIComponent(c.user.id)}`;
      if (c.kind === "password") {
        const res = await api<PasswordResetOut>(`${path}/password-reset`, {
          method: "POST",
          json: { kind: "temp_password" },
        });
        setNotice({
          tone: "ok",
          text: (
            <>
              {c.user.display_name} の一時パスワード:{" "}
              <code className={`mono ${styles.secret}`}>{res.temp_password}</code>
              <br />
              この画面を離れると二度と表示されません。本人に伝えてください。次のログインで変更を求めます。
            </>
          ),
        });
      } else {
        const json =
          c.kind === "role"
            ? { role: c.user.role === "admin" ? "user" : "admin" }
            : { disabled: c.kind === "disable" };
        await api(path, { method: "PATCH", json });
        const text =
          c.kind === "role"
            ? `${c.user.display_name} の役割を${c.user.role === "admin" ? "利用者" : "管理者"}にしました。`
            : c.kind === "disable"
              ? `${c.user.display_name} を無効にしました。`
              : `${c.user.display_name} を有効に戻しました。`;
        setNotice({ tone: "ok", text });
      }
      await mutate(USERS_KEY);
    } catch (err) {
      setNotice({ tone: "err", text: describeError(err) });
    } finally {
      setBusy(false);
      setConfirm(null);
    }
  }

  if (isLoading) return <Spinner label="利用者を読み込み中" showLabel />;
  if (error) return <Notice tone="err">{describeError(error)}</Notice>;

  return (
    <div className={styles.stack}>
      <div className={styles.toolbar}>
        <span className={styles.count}>
          利用者 <span className="mono">{users.length}</span>
        </span>
        <label htmlFor="admin-user-search" className="visually-hidden">
          利用者を探す
        </label>
        <TextInput
          id="admin-user-search"
          type="search"
          className={styles.search}
          placeholder="名前・GitHub のユーザー名"
          value={q}
          onChange={(e) => setQ(e.target.value)}
        />
      </div>

      {notice ? (
        <Notice
          tone={notice.tone}
          action={
            <Button size="sm" variant="ghost" onClick={() => setNotice(null)}>
              閉じる
            </Button>
          }
        >
          {notice.text}
        </Notice>
      ) : null}

      <div className={styles.tableWrap}>
        <table className={styles.table}>
          <thead>
            <tr>
              <th scope="col">利用者</th>
              <th scope="col">GitHub</th>
              <th scope="col">役割</th>
              <th scope="col">状態</th>
              <th scope="col">最後のログイン</th>
              <th scope="col">今日</th>
              <th scope="col">
                <span className="visually-hidden">選ぶ</span>
              </th>
            </tr>
          </thead>
          <tbody>
            {shown.map((u) => (
              <tr key={u.id} aria-selected={u.id === selectedId} className={u.disabled ? styles.disabledRow : undefined}>
                <td>
                  <span className={styles.userCell}>
                    <Avatar name={u.display_name} src={u.github?.avatar_url} size={26} />
                    {u.display_name}
                  </span>
                </td>
                <td className={u.github ? "mono" : "muted"}>{u.github?.login ?? "パスワード"}</td>
                <td>{u.role === "admin" ? "管理者" : "利用者"}</td>
                <td>{u.disabled ? <Badge tone="muted">無効</Badge> : <Badge tone="ok">有効</Badge>}</td>
                <td>{formatRecent(u.last_login_at)}</td>
                <td className="mono">{u.disabled || u.usage_today == null ? "—" : u.usage_today}</td>
                <td className={styles.selectCell}>
                  <Button
                    size="sm"
                    variant="ghost"
                    aria-pressed={u.id === selectedId}
                    aria-label={`${u.display_name} の操作`}
                    onClick={() => setSelectedId(u.id === selectedId ? null : u.id)}
                  >
                    …
                  </Button>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
        {shown.length === 0 ? <p className={styles.emptyRow}>当てはまる利用者がいません。</p> : null}
      </div>

      {selected ? (
        <section className={styles.actions} aria-label={`${selected.display_name} の操作`}>
          <div className={styles.actionsRow}>
            <span className="muted">{selected.display_name}</span>
            <Button
              onClick={() => setConfirm({ kind: "role", user: selected })}
              disabled={busy || selected.id === currentUserId}
            >
              役割を変える
            </Button>
            <Button onClick={() => setConfirm({ kind: "password", user: selected })} disabled={busy}>
              パスワードを再設定
            </Button>
            {selected.disabled ? (
              <Button onClick={() => setConfirm({ kind: "enable", user: selected })} disabled={busy}>
                有効に戻す
              </Button>
            ) : (
              <Button
                variant="danger"
                onClick={() => setConfirm({ kind: "disable", user: selected })}
                disabled={busy || selected.id === currentUserId}
              >
                無効にする
              </Button>
            )}
          </div>
          <dl className={styles.details}>
            <div>
              <dt>メールアドレス</dt>
              <dd>{selected.email ?? "—"}</dd>
            </div>
            <div>
              <dt>作成日</dt>
              <dd className="mono">{formatDate(selected.created_at)}</dd>
            </div>
            <div>
              <dt>パスワード</dt>
              <dd>{selected.has_password ? "設定済み" : "設定なし"}</dd>
            </div>
          </dl>
          <p className={styles.note}>
            無効にすると、ライブラリを残したままログインを止め、セッションを切ります。
            {selected.id === currentUserId ? " 自分の役割と状態はここでは変えられません。" : null}
          </p>
        </section>
      ) : null}

      <Dialog
        open={confirm !== null}
        onClose={() => setConfirm(null)}
        title={confirm ? confirmTitle(confirm) : ""}
        actions={
          <>
            <Button onClick={() => setConfirm(null)}>キャンセル</Button>
            <Button
              variant={confirm?.kind === "disable" ? "danger" : "primary"}
              disabled={busy}
              onClick={() => confirm && perform(confirm)}
            >
              {confirm ? confirmAction(confirm) : ""}
            </Button>
          </>
        }
      >
        {confirm ? <p style={{ margin: 0 }}>{confirmBody(confirm)}</p> : null}
      </Dialog>
    </div>
  );
}

function confirmTitle(c: NonNullable<Confirm>): string {
  const n = c.user.display_name;
  if (c.kind === "role") return `${n} を${c.user.role === "admin" ? "利用者" : "管理者"}にしますか`;
  if (c.kind === "disable") return `${n} を無効にしますか`;
  if (c.kind === "enable") return `${n} を有効に戻しますか`;
  return `${n} の一時パスワードを発行しますか`;
}

function confirmBody(c: NonNullable<Confirm>): string {
  if (c.kind === "role")
    return c.user.role === "admin"
      ? "管理の画面に入れなくなります。"
      : "ログインできる人の設定・利用者の無効化など、管理の操作ができるようになります。";
  if (c.kind === "disable") return "ライブラリは残したまま、ログインを止め、今のセッションを切ります。";
  if (c.kind === "enable") return "もう一度ログインできるようになります。";
  return "今のパスワードは使えなくなります。一時パスワードは 1 度だけ表示します。";
}

function confirmAction(c: NonNullable<Confirm>): string {
  if (c.kind === "role") return "役割を変える";
  if (c.kind === "disable") return "無効にする";
  if (c.kind === "enable") return "有効に戻す";
  return "発行する";
}
