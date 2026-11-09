"use client";

import Link from "next/link";
import { useRef, useState } from "react";
import { Button, describedBy, Field, Notice, TextInput } from "@/components/ui";
import { api } from "@/lib/api";
import { describeError } from "@/lib/errors";
import type { ForgotResponse } from "@/lib/types";
import { AccessNote, AuthHead, authStyles as s, GitHubButton } from "../../../_components/AuthUi";
import { githubStartUrl, navigation, validateEmail } from "../../../_lib/auth";

export type ForgotMode = "form" | "sent" | "noMail";

/** 応答から画面の状態を決める。delivery: none（MAIL_PROVIDER=none）なら「管理者に連絡」。 */
export function forgotModeFrom(res: ForgotResponse | undefined): ForgotMode {
  return res?.delivery === "none" ? "noMail" : "sent";
}

export function ForgotForm() {
  const [mode, setMode] = useState<ForgotMode>("form");
  const [email, setEmail] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [failure, setFailure] = useState<string | null>(null);
  const [pending, setPending] = useState(false);
  const ref = useRef<HTMLInputElement>(null);

  async function send(e?: React.FormEvent) {
    e?.preventDefault();
    const v = validateEmail(email);
    setError(v);
    setFailure(null);
    if (v) return ref.current?.focus();
    setPending(true);
    try {
      const res = await api<ForgotResponse>("/api/auth/password/forgot", {
        method: "POST",
        json: { email: email.trim() },
      });
      setMode(forgotModeFrom(res));
    } catch (err) {
      setFailure(describeError(err));
    } finally {
      setPending(false);
    }
  }

  return (
    <div className={s.column}>
      <AuthHead title="パスワードを再設定" lead="登録したメールアドレスに、再設定のリンクを送ります" />

      {mode === "sent" ? (
        <>
          <Notice tone="ok" title="送りました">
            登録があれば、数分以内にメールが届きます。届かないときは迷惑メールを確認するか、管理者に連絡してください。
          </Notice>
          <Button size="lg" block onClick={() => send()} disabled={pending}>
            もう一度送る
          </Button>
        </>
      ) : mode === "noMail" ? (
        <>
          <Notice tone="warn" title="このサーバーはメールを送れません">
            管理者に連絡してください。管理者が一時パスワードか再設定のリンクを発行します。次のログインで、新しいパスワードに変えるよう求められます。
          </Notice>
          <GitHubButton onClick={() => navigation.assign(githubStartUrl({ next: "/" }))} />
          <p className={`${s.note} ${s.noteCenter}`}>GitHub を連携している人は、パスワードなしでログインできます</p>
        </>
      ) : (
        <form className={s.form} onSubmit={send} noValidate aria-label="再設定のリンクを送る">
          {failure ? <Notice tone="err">{failure}</Notice> : null}
          <Field id="forgot-email" label="メールアドレス" error={error}>
            <TextInput
              ref={ref}
              id="forgot-email"
              size="lg"
              type="email"
              autoComplete="email"
              inputMode="email"
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              invalid={!!error}
              aria-describedby={describedBy("forgot-email", { error })}
            />
          </Field>
          <Button type="submit" variant="primary" size="lg" block disabled={pending}>
            {pending ? "送っています…" : "再設定のリンクを送る"}
          </Button>
          <p className={s.note}>
            登録があれば数分以内に届きます。リンクは 1 時間のあいだ、1 回だけ使えます。GitHub
            だけで登録している人には、その旨をメールで伝えます。
          </p>
        </form>
      )}

      <Link href="/login" className={s.textLink}>
        ログインに戻る
      </Link>
      <AccessNote />
    </div>
  );
}
