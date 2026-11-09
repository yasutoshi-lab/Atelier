"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useRef, useState } from "react";
import { Button, Checkbox, describedBy, Field, Notice, TextInput } from "@/components/ui";
import { ApiError, api } from "@/lib/api";
import { describeError, errorMessage } from "@/lib/errors";
import { safeNext } from "@/lib/routes";
import type { AuthResult } from "@/lib/types";
import { AccessNote, AuthHead, authStyles as s, GitHubButton, PasswordInput } from "../../_components/AuthUi";
import { githubStartUrl, loginResultNotice, navigation, validateEmail, type LoginResult } from "../../_lib/auth";

export type LoginFormProps = {
  next: string;
  result: LoginResult | null;
  githubLogin?: string | null;
};

export function LoginForm({ next, result, githubLogin }: LoginFormProps) {
  const router = useRouter();
  const [remember, setRemember] = useState(false);
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [errors, setErrors] = useState<{ email?: string; password?: string }>({});
  const [failure, setFailure] = useState<string | null>(null);
  const [pending, setPending] = useState(false);
  const [leaving, setLeaving] = useState(false);
  const emailRef = useRef<HTMLInputElement>(null);
  const passwordRef = useRef<HTMLInputElement>(null);

  const notice = failure ? null : result ? loginResultNotice(result, githubLogin) : null;

  function startGitHub() {
    setLeaving(true);
    navigation.assign(githubStartUrl({ next, remember }));
  }

  async function onSubmit(e: React.FormEvent) {
    e.preventDefault();
    const next_errors = {
      email: validateEmail(email) ?? undefined,
      password: password ? undefined : "パスワードを入れてください。",
    };
    setErrors(next_errors);
    setFailure(null);
    if (next_errors.email) return emailRef.current?.focus();
    if (next_errors.password) return passwordRef.current?.focus();

    setPending(true);
    try {
      const res = await api<AuthResult>("/api/auth/login", {
        method: "POST",
        json: { email: email.trim(), password, remember },
      });
      if (res?.user?.must_change_password) {
        router.replace("/account?password=required");
      } else {
        // 戻り先は画面の next（Backend は既定の / を返す）
        router.replace(next === "/" ? safeNext(res?.next) : next);
      }
      router.refresh();
    } catch (err) {
      // 失敗は 1 種類の文（どちらが違うかは言わない）。止まっていることも返らない（設計 5.4）
      if (err instanceof ApiError && (err.status === 401 || err.kind === "invalid_credentials")) {
        setFailure("メールアドレスかパスワードが違います。");
      } else if (err instanceof ApiError && err.kind === "disabled") {
        setFailure(errorMessage("disabled"));
      } else if (err instanceof ApiError && err.kind === "not_registered") {
        setFailure("このアカウントは、このサーバーの利用者として登録されていません。管理者に連絡してください。");
      } else {
        setFailure(describeError(err));
      }
      setPending(false);
    }
  }

  return (
    <div className={s.column}>
      <AuthHead title="Atelier にログイン" lead="画像の生成・編集・説明" />

      {failure ? (
        <Notice tone="err">{failure}</Notice>
      ) : notice ? (
        <Notice tone={notice.tone}>
          {notice.login ? (
            <>
              この GitHub アカウント（<span className="mono">{notice.login}</span>）は、
            </>
          ) : result === "not_registered" ? (
            "この GitHub アカウントは、"
          ) : null}
          {notice.text}
        </Notice>
      ) : null}

      <GitHubButton onClick={startGitHub} disabled={leaving} />
      <div className={s.center}>
        <Checkbox checked={remember} onChange={(e) => setRemember(e.target.checked)}>
          このブラウザで保つ（30 日）
        </Checkbox>
      </div>

      <div className={s.divider}>またはメールアドレスで</div>

      <form className={s.form} onSubmit={onSubmit} noValidate aria-label="メールアドレスでログイン">
        <Field id="login-email" label="メールアドレス" error={errors.email}>
          <TextInput
            ref={emailRef}
            id="login-email"
            size="lg"
            type="email"
            name="email"
            autoComplete="username"
            inputMode="email"
            value={email}
            onChange={(e) => setEmail(e.target.value)}
            invalid={!!errors.email}
            aria-describedby={describedBy("login-email", { error: errors.email })}
          />
        </Field>
        <Field
          id="login-password"
          label="パスワード"
          aside={
            <Link href="/password/forgot" className={s.asideLink}>
              忘れた場合
            </Link>
          }
          error={errors.password}
        >
          <PasswordInput
            ref={passwordRef}
            id="login-password"
            size="lg"
            name="password"
            autoComplete="current-password"
            value={password}
            onChange={(e) => setPassword(e.target.value)}
            invalid={!!errors.password}
            aria-describedby={describedBy("login-password", { error: errors.password })}
          />
        </Field>
        <Button type="submit" size="lg" block disabled={pending}>
          {pending ? "確認中…" : "ログイン"}
        </Button>
      </form>

      <AccessNote logoutNote />
    </div>
  );
}
