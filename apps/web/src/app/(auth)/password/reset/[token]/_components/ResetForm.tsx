"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useRef, useState } from "react";
import useSWR from "swr";
import { Button, ButtonLink, Checkbox, describedBy, Field, Notice } from "@/components/ui";
import { ApiError, api } from "@/lib/api";
import { describeError } from "@/lib/errors";
import type { ResetInfo } from "@/lib/types";
import { AccessNote, AuthHead, authStyles as s, PasswordInput } from "../../../../_components/AuthUi";
import { PASSWORD_RULE, validateConfirm, validateNewPassword } from "../../../../_lib/auth";

/** 使えないリンク（期限切れ・使用済み・存在しない）の応答か。 */
export function isInvalidTokenError(err: unknown): boolean {
  if (!(err instanceof ApiError)) return false;
  return err.kind === "token_invalid" || err.status === 404 || err.status === 410;
}

export function ResetForm({ token }: { token: string }) {
  const router = useRouter();
  // 宛先の表示と、開いた時点でリンクが使えるかの確認（使えなければ 400 token_invalid）
  const { data: info, error: infoError } = useSWR<ResetInfo>(
    `/api/auth/password/reset/${encodeURIComponent(token)}`,
    { revalidateOnFocus: false },
  );
  const [password, setPassword] = useState("");
  const [confirm, setConfirm] = useState("");
  const [revokeOthers, setRevokeOthers] = useState(true);
  const [errors, setErrors] = useState<{ password?: string; confirm?: string }>({});
  const [rejected, setRejected] = useState(false);
  const invalid = rejected || isInvalidTokenError(infoError);
  const [failure, setFailure] = useState<string | null>(null);
  const [pending, setPending] = useState(false);
  const pwRef = useRef<HTMLInputElement>(null);
  const confirmRef = useRef<HTMLInputElement>(null);

  async function onSubmit(e: React.FormEvent) {
    e.preventDefault();
    const found = {
      password: validateNewPassword(password) ?? undefined,
      confirm: validateConfirm(password, confirm) ?? undefined,
    };
    setErrors(found);
    setFailure(null);
    if (found.password) return pwRef.current?.focus();
    if (found.confirm) return confirmRef.current?.focus();
    setPending(true);
    try {
      await api("/api/auth/password/reset", {
        method: "POST",
        json: { token, password, revoke_other_sessions: revokeOthers },
      });
      router.replace("/login?result=password_reset");
    } catch (err) {
      if (isInvalidTokenError(err)) setRejected(true);
      else if (err instanceof ApiError && err.kind === "invalid" && err.fields.some((f) => f.loc.includes("password")))
        setErrors({ password: "12 文字以上にしてください。" });
      else setFailure(describeError(err));
      setPending(false);
    }
  }

  if (invalid) {
    return (
      <div className={s.column}>
        <AuthHead title="新しいパスワード" />
        <Notice tone="err" title="このリンクは使えません">
          期限が切れたか、すでに使われています。もう一度手続きしてください。
        </Notice>
        <ButtonLink href="/password/forgot" variant="primary" size="lg" block>
          再設定をやり直す
        </ButtonLink>
        <Link href="/login" className={s.textLink}>
          ログインに戻る
        </Link>
        <AccessNote />
      </div>
    );
  }

  return (
    <div className={s.column}>
      <AuthHead
        title="新しいパスワード"
        lead={info?.email ? <><span className="mono">{info.email}</span> のアカウント</> : undefined}
      />
      <form className={s.form} onSubmit={onSubmit} noValidate aria-label="新しいパスワードを決める">
        <p id="reset-rule" className={s.rule}>
          {PASSWORD_RULE}
        </p>
        {failure ? <Notice tone="err">{failure}</Notice> : null}
        <Field id="reset-password" label="新しいパスワード" error={errors.password}>
          <PasswordInput
            ref={pwRef}
            id="reset-password"
            size="lg"
            autoComplete="new-password"
            value={password}
            onChange={(e) => setPassword(e.target.value)}
            invalid={!!errors.password}
            aria-describedby={["reset-rule", describedBy("reset-password", { error: errors.password })]
              .filter(Boolean)
              .join(" ")}
          />
        </Field>
        <Field id="reset-confirm" label="もう一度" error={errors.confirm}>
          <PasswordInput
            ref={confirmRef}
            id="reset-confirm"
            size="lg"
            autoComplete="new-password"
            value={confirm}
            onChange={(e) => setConfirm(e.target.value)}
            invalid={!!errors.confirm}
            aria-describedby={describedBy("reset-confirm", { error: errors.confirm })}
          />
        </Field>
        <div className={s.check}>
          <Checkbox checked={revokeOthers} onChange={(e) => setRevokeOthers(e.target.checked)} aria-describedby="reset-revoke-hint">
            ほかの端末のセッションをすべて切る
          </Checkbox>
          <p id="reset-revoke-hint" className={s.checkHint}>
            この端末でのログインは、そのまま続きます
          </p>
        </div>
        <Button type="submit" variant="primary" size="lg" block disabled={pending}>
          {pending ? "変えています…" : "パスワードを変える"}
        </Button>
        <p className={`${s.note} ${s.noteCenter}`}>変えたあとは、ログイン画面に戻ります</p>
      </form>
      <Link href="/login" className={s.textLink}>
        ログインに戻る
      </Link>
      <AccessNote />
    </div>
  );
}
