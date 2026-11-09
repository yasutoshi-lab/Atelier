"use client";

// パスワードの設定・変更（ui-requirements 4.6・4.7）。変更は今のパスワードも入れ、本人確認のやり直しの対象。

import { useRef, useState } from "react";
import { Button, Checkbox, describedBy, Field } from "@/components/ui";
import { ApiError, api } from "@/lib/api";
import { describeError, errorMessage } from "@/lib/errors";
import { PasswordInput } from "@/app/(auth)/_components/AuthUi";
import { PASSWORD_RULE, validateConfirm, validateNewPassword } from "@/app/(auth)/_lib/auth";
import styles from "./Account.module.css";

type Errors = { current?: string; password?: string; confirm?: string };

export function PasswordForm({
  id,
  hasPassword,
  run,
  onDone,
  onError,
}: {
  id: string;
  hasPassword: boolean;
  run: <T>(action: () => Promise<T>) => Promise<T | undefined>;
  onDone: (text: string) => void;
  onError: (text: string) => void;
}) {
  const [current, setCurrent] = useState("");
  const [password, setPassword] = useState("");
  const [confirm, setConfirm] = useState("");
  const [revokeOthers, setRevokeOthers] = useState(true);
  const [errors, setErrors] = useState<Errors>({});
  const [busy, setBusy] = useState(false);
  const currentRef = useRef<HTMLInputElement>(null);
  const passwordRef = useRef<HTMLInputElement>(null);
  const confirmRef = useRef<HTMLInputElement>(null);

  async function onSubmit(e: React.FormEvent) {
    e.preventDefault();
    const found: Errors = {
      current: hasPassword && !current ? "今のパスワードを入れてください。" : undefined,
      password: validateNewPassword(password) ?? undefined,
      confirm: validateConfirm(password, confirm) ?? undefined,
    };
    setErrors(found);
    if (found.current) return currentRef.current?.focus();
    if (found.password) return passwordRef.current?.focus();
    if (found.confirm) return confirmRef.current?.focus();

    setBusy(true);
    try {
      const done = await run(async () => {
        await api("/api/me/password", {
          method: "POST",
          json: {
            current_password: hasPassword ? current : null,
            new_password: password,
            revoke_other_sessions: revokeOthers,
          },
        });
        return true;
      });
      if (done) onDone(hasPassword ? "パスワードを変えました。" : "パスワードを設定しました。");
    } catch (err) {
      if (err instanceof ApiError && (err.kind === "invalid_credentials" || err.status === 401)) {
        setErrors({ current: describeError(err, "current_password") });
        currentRef.current?.focus();
      } else if (err instanceof ApiError && err.kind === "invalid" && err.fields.some((f) => f.loc.includes("new_password"))) {
        setErrors({ password: errorMessage("invalid", "new_password") });
      } else {
        onError(describeError(err));
      }
    } finally {
      setBusy(false);
    }
  }

  return (
    <form id={id} className={styles.passwordForm} onSubmit={onSubmit} noValidate aria-label="パスワード">
      <p id={`${id}-rule`} className={styles.hint}>
        {PASSWORD_RULE}
      </p>
      {hasPassword ? (
        <Field id={`${id}-current`} label="今のパスワード" error={errors.current}>
          <PasswordInput
            ref={currentRef}
            id={`${id}-current`}
            autoComplete="current-password"
            value={current}
            onChange={(e) => setCurrent(e.target.value)}
            invalid={!!errors.current}
            aria-describedby={describedBy(`${id}-current`, { error: errors.current })}
          />
        </Field>
      ) : null}
      <Field id={`${id}-new`} label="新しいパスワード" error={errors.password}>
        <PasswordInput
          ref={passwordRef}
          id={`${id}-new`}
          autoComplete="new-password"
          value={password}
          onChange={(e) => setPassword(e.target.value)}
          invalid={!!errors.password}
          aria-describedby={[`${id}-rule`, describedBy(`${id}-new`, { error: errors.password })]
            .filter(Boolean)
            .join(" ")}
        />
      </Field>
      <Field id={`${id}-confirm`} label="もう一度" error={errors.confirm}>
        <PasswordInput
          ref={confirmRef}
          id={`${id}-confirm`}
          autoComplete="new-password"
          value={confirm}
          onChange={(e) => setConfirm(e.target.value)}
          invalid={!!errors.confirm}
          aria-describedby={describedBy(`${id}-confirm`, { error: errors.confirm })}
        />
      </Field>
      <Checkbox checked={revokeOthers} onChange={(e) => setRevokeOthers(e.target.checked)}>
        ほかの端末のセッションをすべて切る
      </Checkbox>
      <div>
        <Button type="submit" variant="primary" disabled={busy}>
          {hasPassword ? "パスワードを変える" : "パスワードを設定する"}
        </Button>
      </div>
    </form>
  );
}
