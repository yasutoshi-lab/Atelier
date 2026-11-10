"use client";

// ログインの期限が近いときの帯（画面の最上部。mocks/pc/08・mobile/07、ui-requirements 4.5）。
// /api/me の session.expires_at が 5 分以内なら出し、「続ける」で POST /api/auth/extend → mutate(ME_KEY)。
// 期限を過ぎたら /api/me を取り直す（401 になり、src/lib/api.ts がログインへ送る）。
// 延長で 401（access_revoked など）が返ったら、ここでログインへ送る。

import { useEffect, useState } from "react";
import { useSWRConfig } from "swr";
import { Button, Notice } from "@/components/ui";
import { ApiError, api, redirectToLogin } from "@/lib/api";
import { describeError } from "@/lib/errors";
import { ME_KEY, useMe } from "@/lib/me";

/** 帯を出し始める残り時間（ミリ秒） */
export const SESSION_WARN_MS = 5 * 60_000;

/** 残りのミリ秒。expires_at が無ければ null。 */
export function msLeft(expiresAt: string | undefined, now: number): number | null {
  if (!expiresAt) return null;
  const t = Date.parse(expiresAt);
  return Number.isNaN(t) ? null : t - now;
}

export function sessionNoticeText(ms: number, mobile = false): string {
  const minutes = Math.max(1, Math.ceil(ms / 60_000));
  return mobile
    ? `ログインはあと ${minutes} 分で切れます`
    : `ログインはあと ${minutes} 分で切れます。入力中の内容はこのブラウザに残ります。`;
}

export function SessionNotice() {
  const { mutate } = useSWRConfig();
  const { data: me } = useMe();
  const [now, setNow] = useState(() => Date.now());
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const left = msLeft(me?.session.expires_at, now);

  // 15 秒ごとに時刻を進める（帯の出し始めと「あと N 分」の更新）。期限が変わったとき（取得・延長のあと）は
  // すぐに 1 回進める。表示した時点の時刻のままだと、残りを長く見積もる
  const expiresAt = me?.session.expires_at;
  useEffect(() => {
    if (!expiresAt) return;
    const first = window.setTimeout(() => setNow(Date.now()), 0);
    const id = window.setInterval(() => setNow(Date.now()), 15_000);
    return () => {
      window.clearTimeout(first);
      window.clearInterval(id);
    };
  }, [expiresAt]);

  // 期限を過ぎたら取り直す（401 → ログインへ）
  useEffect(() => {
    if (left != null && left <= 0) void mutate(ME_KEY);
  }, [left, mutate]);

  if (left == null || left > SESSION_WARN_MS || left <= 0) return null;

  async function extend() {
    setBusy(true);
    setError(null);
    try {
      await api("/api/auth/extend", { method: "POST" });
      await mutate(ME_KEY);
      setNow(Date.now());
    } catch (err) {
      // 期限切れ・許可が外れた（401 access_revoked）ならログインへ（/api/auth/* は api() が送らないため）
      if (err instanceof ApiError && err.status === 401) {
        redirectToLogin();
        return;
      }
      setError(describeError(err));
    } finally {
      setBusy(false);
    }
  }

  return (
    <Notice
      variant="banner"
      tone={error ? "err" : "warn"}
      action={
        <Button variant="primary" size="sm" onClick={extend} disabled={busy}>
          続ける
        </Button>
      }
    >
      {error ?? sessionNoticeText(left)}
    </Notice>
  );
}
