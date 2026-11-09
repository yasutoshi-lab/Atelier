"use client";

// セッションの一覧と取り消し（ui-requirements 4.5）。一括の取り消しは本人確認のやり直しの対象。

import { useRouter } from "next/navigation";
import { useState } from "react";
import useSWR, { useSWRConfig } from "swr";
import { Button, Notice, Spinner } from "@/components/ui";
import { api } from "@/lib/api";
import { describeError } from "@/lib/errors";
import type { Revoked, SessionItem } from "@/lib/types";
import { formatRecent } from "../_lib/datetime";
import { describeDevice } from "../_lib/device";
import type { Flash } from "./AccountView";
import styles from "./Account.module.css";

export const SESSIONS_KEY = "/api/me/sessions";

/** 今のセッションを先頭に、あとは最後に使った順。 */
export function normalizeSessions(data: { sessions: SessionItem[] } | undefined): SessionItem[] {
  const list = data?.sessions ?? [];
  return [...list].sort((a, b) => Number(b.current) - Number(a.current) || b.last_used_at.localeCompare(a.last_used_at));
}

export function SessionsSection({
  onNotice,
  run,
}: {
  onNotice: (f: Flash) => void;
  run: <T>(action: () => Promise<T>) => Promise<T | undefined>;
}) {
  const { mutate } = useSWRConfig();
  const router = useRouter();
  const { data, error, isLoading } = useSWR<{ sessions: SessionItem[] }>(SESSIONS_KEY);
  const [busy, setBusy] = useState<string | null>(null);
  const sessions = normalizeSessions(data);

  async function act(key: string, action: () => Promise<Revoked | undefined>, done: string) {
    setBusy(key);
    try {
      const ok = await run(async () => (await action()) ?? { revoked: 0, signed_out: false });
      if (ok) {
        if (ok.signed_out) {
          await mutate(() => true, undefined, { revalidate: false });
          router.replace("/login?result=logged_out");
          return;
        }
        await mutate(SESSIONS_KEY);
        onNotice({ tone: "ok", text: done });
      }
    } catch (err) {
      onNotice({ tone: "err", text: describeError(err) });
    } finally {
      setBusy(null);
    }
  }

  if (isLoading) return <Spinner label="セッションを読み込み中" showLabel />;
  if (error) return <Notice tone="err">{describeError(error)}</Notice>;

  return (
    <div className={styles.stack}>
      <table className={styles.sessions}>
        <thead>
          <tr>
            <th scope="col">端末</th>
            <th scope="col">IP アドレス</th>
            <th scope="col">最後に使った</th>
            <th scope="col">保持</th>
            <th scope="col">
              <span className="visually-hidden">操作</span>
            </th>
          </tr>
        </thead>
        <tbody>
          {sessions.map((sess) => {
            const device = describeDevice(sess.device, sess.user_agent);
            return (
              <tr key={sess.id} aria-current={sess.current ? "true" : undefined}>
                <td className={styles.device}>
                  {device}
                  {sess.current ? <span className={styles.current}>このセッション</span> : null}
                </td>
                <td className={`mono ${styles.meta}`}>{sess.ip ?? "—"}</td>
                <td className={styles.meta}>{sess.current ? "いま" : formatRecent(sess.last_used_at)}</td>
                <td className={styles.meta}>{sess.remember ? "30 日" : "12 時間"}</td>
                <td className={styles.rowAction}>
                  {sess.current ? null : (
                    <Button
                      onClick={() =>
                        act(
                          sess.id,
                          () => api<Revoked>(`/api/me/sessions/${encodeURIComponent(sess.id)}`, { method: "DELETE" }),
                          `${device} のセッションを切りました。`,
                        )
                      }
                      disabled={busy !== null}
                      aria-label={`${device}（${sess.ip ?? "IP 不明"}）のセッションを切る`}
                    >
                      切る
                    </Button>
                  )}
                </td>
              </tr>
            );
          })}
        </tbody>
      </table>
      <div className={styles.buttons}>
        <Button
          onClick={() =>
            act("others", () => api<Revoked>("/api/me/sessions/revoke-others", { method: "POST" }), "このセッション以外を切りました。")
          }
          disabled={busy !== null || sessions.length < 2}
        >
          このセッション以外を切る
        </Button>
        <Button
          variant="danger"
          onClick={() => act("all", () => api<Revoked>("/api/me/sessions/revoke-all", { method: "POST" }), "")}
          disabled={busy !== null}
        >
          すべて切る
        </Button>
      </div>
    </div>
  );
}
