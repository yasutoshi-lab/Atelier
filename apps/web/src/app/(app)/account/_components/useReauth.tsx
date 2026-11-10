"use client";

// 本人確認のやり直し（app-architecture 5.4）。影響の大きい操作が 403 reauth_required を返したら:
// - パスワードを設定している人: ダイアログでパスワードを聞き、POST /api/auth/reauth のあと同じ操作をやり直す
// - GitHub だけの人: GitHub の認可をもう一度通す（/api/auth/github/start?reauth=1）
//   （画面ごと移るので、戻った /account?result=reauthed でもう一度押してもらう）

import { useCallback, useRef, useState } from "react";
import { Button, describedBy, Dialog, Field } from "@/components/ui";
import { ApiError, api } from "@/lib/api";
import { describeError, errorMessage } from "@/lib/errors";
import type { Me } from "@/lib/types";
import { PasswordInput } from "@/app/(auth)/_components/AuthUi";
import { githubStartUrl, navigation } from "@/app/(auth)/_lib/auth";

export function isReauthRequired(err: unknown): boolean {
  return err instanceof ApiError && err.status === 403 && err.kind === "reauth_required";
}

type Pending = { resolve: (ok: boolean) => void };

export function useReauth(me: Me | undefined) {
  const [open, setOpen] = useState(false);
  const pending = useRef<Pending | null>(null);

  const hasPassword = !!me?.user.has_password;
  const hasGithub = !!me?.user.github;

  const startGithub = useCallback(() => {
    navigation.assign(githubStartUrl({ reauth: true, next: "/account" }));
  }, []);

  /** action を実行し、reauth_required なら本人確認のあとにもう一度だけ実行する。 */
  const run = useCallback(
    async <T,>(action: () => Promise<T>): Promise<T | undefined> => {
      try {
        return await action();
      } catch (err) {
        if (!isReauthRequired(err)) throw err;
        if (!hasPassword && hasGithub) {
          startGithub();
          return undefined;
        }
        const ok = await new Promise<boolean>((resolve) => {
          pending.current = { resolve };
          setOpen(true);
        });
        if (!ok) return undefined;
        return await action();
      }
    },
    [hasPassword, hasGithub, startGithub],
  );

  function finish(ok: boolean) {
    setOpen(false);
    pending.current?.resolve(ok);
    pending.current = null;
  }

  const dialog = (
    <ReauthDialog open={open} canUseGithub={hasGithub} onGithub={startGithub} onDone={finish} />
  );

  return { run, dialog };
}

function ReauthDialog({
  open,
  canUseGithub,
  onGithub,
  onDone,
}: {
  open: boolean;
  canUseGithub: boolean;
  onGithub: () => void;
  onDone: (ok: boolean) => void;
}) {
  const [password, setPassword] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  function close(ok: boolean) {
    setPassword("");
    setError(null);
    onDone(ok);
  }

  async function onSubmit(e: React.FormEvent) {
    e.preventDefault();
    if (!password) {
      setError("パスワードを入れてください。");
      return;
    }
    setBusy(true);
    try {
      await api("/api/auth/reauth", { method: "POST", json: { password } });
      close(true);
    } catch (err) {
      setError(
        err instanceof ApiError && (err.status === 401 || err.status === 403)
          ? errorMessage("invalid_credentials", "reauth")
          : describeError(err),
      );
    } finally {
      setBusy(false);
    }
  }

  return (
    <Dialog open={open} onClose={() => close(false)} title="もう一度本人確認をします">
      <form onSubmit={onSubmit} noValidate style={{ display: "contents" }}>
        <p style={{ margin: 0 }}>影響の大きい操作の前に、今のパスワードを入れてください。</p>
        <Field id="reauth-password" label="今のパスワード" error={error}>
          <PasswordInput
            id="reauth-password"
            autoComplete="current-password"
            autoFocus
            value={password}
            onChange={(e) => setPassword(e.target.value)}
            invalid={!!error}
            aria-describedby={describedBy("reauth-password", { error })}
          />
        </Field>
        <div style={{ display: "flex", flexWrap: "wrap", gap: 8, justifyContent: "flex-end" }}>
          <Button onClick={() => close(false)}>キャンセル</Button>
          {canUseGithub ? <Button onClick={onGithub}>GitHub で確認する</Button> : null}
          <Button type="submit" variant="primary" disabled={busy}>
            確認する
          </Button>
        </div>
      </form>
    </Dialog>
  );
}
