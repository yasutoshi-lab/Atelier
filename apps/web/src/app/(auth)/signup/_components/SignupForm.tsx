"use client";

import { useRouter } from "next/navigation";
import { useRef, useState } from "react";
import useSWR from "swr";
import {
  Avatar,
  Badge,
  Button,
  ButtonLink,
  Checkbox,
  describedBy,
  Field,
  Notice,
  Radio,
  Spinner,
  TextInput,
} from "@/components/ui";
import { ApiError, api } from "@/lib/api";
import { describeError, errorMessage } from "@/lib/errors";
import { safeNext } from "@/lib/routes";
import type { AuthResult, SignupInfo } from "@/lib/types";
import { AuthHead, authStyles as s } from "../../_components/AuthUi";
import { validateDisplayName } from "../../_lib/auth";
import styles from "./SignupForm.module.css";

export const LICENSE_URL = "https://huggingface.co/Qwen/Qwen-Image-2.1-Turbo/blob/main/LICENSE";

const ALLOWED_BY: Record<string, string> = {
  allowlist: "許可一覧に登録済み",
  invite: "招待リンクから",
  org: "Organization のメンバー",
  admin: "最初の管理者",
};

export type SignupErrors = { displayName?: string; agree?: string };

/** 送信の時点の検証（ui-requirements 4.4）。 */
export function validateSignup(v: { displayName: string; agreeLicense: boolean; agreeResponsibility: boolean }): SignupErrors {
  const errors: SignupErrors = {};
  const name = validateDisplayName(v.displayName);
  if (name) errors.displayName = name;
  if (!v.agreeLicense || !v.agreeResponsibility) errors.agree = "登録するには、2 つの条件に同意してください。";
  return errors;
}

export function SignupForm({ next }: { next: string }) {
  const { data: info, error, isLoading } = useSWR<SignupInfo>("/api/auth/signup", { revalidateOnFocus: false });

  if (isLoading) {
    return (
      <div className={`${s.column} ${s.wide}`}>
        <AuthHead eyebrow="初回登録" title="Atelier へようこそ" logo={false} align="left" />
        <div className={s.loading}>
          <Spinner label="GitHub の情報を読み込み中" showLabel />
        </div>
      </div>
    );
  }

  if (error || !info) {
    const expired = error instanceof ApiError && [401, 403, 404, 410].includes(error.status);
    return (
      <div className={`${s.column} ${s.wide}`}>
        <AuthHead eyebrow="初回登録" title="Atelier へようこそ" logo={false} align="left" />
        <Notice tone="err">{expired ? errorMessage("signup_expired") : describeError(error)}</Notice>
        <ButtonLink href="/login" size="lg" block>
          ログインに戻る
        </ButtonLink>
      </div>
    );
  }

  return <SignupFields info={info} next={next} />;
}

function SignupFields({ info, next }: { info: SignupInfo; next: string }) {
  const router = useRouter();
  const [displayName, setDisplayName] = useState(info.display_name || info.github.name || info.github.login);
  const [email, setEmail] = useState<string>(info.emails[0] ?? "");
  const [agreeLicense, setAgreeLicense] = useState(false);
  const [agreeResponsibility, setAgreeResponsibility] = useState(false);
  const [errors, setErrors] = useState<SignupErrors>({});
  const [failure, setFailure] = useState<string | null>(null);
  const [pending, setPending] = useState(false);
  const nameRef = useRef<HTMLInputElement>(null);
  const agreeRef = useRef<HTMLInputElement>(null);

  async function onSubmit(e: React.FormEvent) {
    e.preventDefault();
    const found = validateSignup({ displayName, agreeLicense, agreeResponsibility });
    setErrors(found);
    setFailure(null);
    if (found.displayName) return nameRef.current?.focus();
    if (found.agree) return agreeRef.current?.focus();

    setPending(true);
    try {
      const res = await api<AuthResult>("/api/auth/signup", {
        method: "POST",
        json: {
          display_name: displayName.trim(),
          email: email || null,
          agree_license: agreeLicense,
          agree_responsibility: agreeResponsibility,
        },
      });
      router.replace(safeNext(res?.next ?? next));
      router.refresh();
    } catch (err) {
      if (err instanceof ApiError && err.kind === "invalid") {
        const nameErr = err.fields.find((f) => f.loc.includes("display_name"));
        if (nameErr) {
          setErrors({ displayName: "表示名を確かめてください。" });
          setPending(false);
          return;
        }
      }
      const expired = err instanceof ApiError && (err.status === 401 || err.kind === "signup_expired");
      setFailure(expired ? errorMessage("signup_expired") : describeError(err));
      setPending(false);
    }
  }

  const allowed = ALLOWED_BY[info.access] ?? null;

  return (
    <form className={`${s.column} ${s.wide}`} onSubmit={onSubmit} noValidate aria-label="初回登録">
      <AuthHead eyebrow="初回登録" title="Atelier へようこそ" logo={false} align="left" />

      <div className={s.card}>
        <Avatar name={info.github.name || info.github.login} src={info.github.avatar_url} size={40} />
        <div className={s.cardBody}>
          <span className={s.cardLabel}>GitHub アカウント</span>
          <span className={`mono ${s.cardValue}`}>{info.github.login}</span>
        </div>
        {allowed ? (
          <span className={s.cardEnd}>
            <Badge tone="ok">{allowed}</Badge>
          </span>
        ) : null}
      </div>

      {failure ? <Notice tone="err">{failure}</Notice> : null}

      <Field
        id="signup-name"
        label="表示名"
        hint="GitHub の名前から。あとで変えられます。"
        error={errors.displayName}
      >
        <TextInput
          ref={nameRef}
          id="signup-name"
          size="lg"
          autoComplete="nickname"
          value={displayName}
          onChange={(e) => setDisplayName(e.target.value)}
          invalid={!!errors.displayName}
          aria-describedby={describedBy("signup-name", {
            hint: true,
            error: errors.displayName,
          })}
        />
      </Field>

      {info.emails.length > 0 ? (
        <fieldset className={styles.fieldset}>
          <legend className={styles.legend}>メールアドレス（GitHub で確認済みのもの）</legend>
          <div className={styles.radios}>
            {info.emails.map((m) => (
              <Radio key={m} name="signup-email" value={m} checked={email === m} onChange={() => setEmail(m)}>
                {m}
              </Radio>
            ))}
          </div>
        </fieldset>
      ) : (
        <p className={s.note}>GitHub で確認済みのメールアドレスがありません。あとでアカウントの画面から設定できます。</p>
      )}

      <fieldset
        className={styles.terms}
        aria-describedby={errors.agree ? "signup-agree-error" : undefined}
      >
        <legend className={styles.termsLegend}>利用の条件</legend>
        <div className={styles.term}>
          <Checkbox
            ref={agreeRef}
            checked={agreeLicense}
            onChange={(e) => setAgreeLicense(e.target.checked)}
            aria-invalid={(!!errors.agree && !agreeLicense) || undefined}
          >
            モデルと生成物は{" "}
            <a href={LICENSE_URL} target="_blank" rel="noreferrer" className={s.inlineLink}>
              Qwen Research License
            </a>{" "}
            に従い、<strong>非商用</strong>に限ることに同意します。
          </Checkbox>
        </div>
        <div className={styles.term}>
          <Checkbox
            checked={agreeResponsibility}
            onChange={(e) => setAgreeResponsibility(e.target.checked)}
            aria-invalid={(!!errors.agree && !agreeResponsibility) || undefined}
          >
            生成物の内容と使い方の責任は、自分が負うことに同意します。このサーバーには内容を制限する仕組みがありません。
          </Checkbox>
        </div>
        {errors.agree ? (
          <p id="signup-agree-error" className={styles.error}>
            {errors.agree}
          </p>
        ) : null}
      </fieldset>

      <Button type="submit" variant="primary" size="lg" block disabled={pending}>
        {pending ? "登録中…" : "登録してはじめる"}
      </Button>
      <p className={`${s.note} ${s.noteCenter}`}>2 つに同意すると登録できます</p>
    </form>
  );
}
