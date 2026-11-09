"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useState } from "react";
import { useSWRConfig } from "swr";
import { Avatar, Badge, Button, describedBy, Notice, Spinner, TextInput, type NoticeTone } from "@/components/ui";
import { AdminIcon, SettingsIcon } from "@/components/shell/icons";
import { ApiError, api } from "@/lib/api";
import { describeError, errorMessage } from "@/lib/errors";
import { ME_KEY, useMe } from "@/lib/me";
import type { AuthorizeUrl, Me } from "@/lib/types";
import { navigation, validateDisplayName } from "@/app/(auth)/_lib/auth";
import { PasswordForm } from "./PasswordForm";
import { SessionsSection } from "./SessionsSection";
import { useReauth } from "./useReauth";
import styles from "./Account.module.css";

export type AccountFlash = {
  passwordRequired: boolean;
  /** GitHub の認可から戻ったときの result */
  result: string | null;
};

export type Flash = { tone: NoticeTone; text: string } | null;

/** 戻ってきたときの知らせ（1 ページに 1 つ）。 */
const RESULT_OK: Record<string, string> = {
  reauthed: "本人確認が済みました。5 分のあいだに、もう一度操作してください。",
  linked: "GitHub を連携しました。",
  refreshed: "GitHub の情報（アバター・名前）を取り直しました。",
};

export function initialFlash(f: AccountFlash, mustChange = false): Flash {
  if (f.result) {
    const ok = RESULT_OK[f.result];
    return ok ? { tone: "ok", text: ok } : { tone: "err", text: errorMessage(f.result) };
  }
  if (f.passwordRequired || mustChange)
    return { tone: "warn", text: "一時パスワードでログインしました。新しいパスワードに変えてください。" };
  return null;
}

export function Section({
  id,
  title,
  description,
  children,
}: {
  id: string;
  title: string;
  description?: React.ReactNode;
  children: React.ReactNode;
}) {
  return (
    <section className={styles.section} aria-labelledby={`${id}-title`}>
      <div className={styles.sectionHead}>
        <h2 id={`${id}-title`} className={styles.sectionTitle}>
          {title}
        </h2>
        {description ? <p className={styles.sectionDescription}>{description}</p> : null}
      </div>
      <div className={styles.sectionBody}>{children}</div>
    </section>
  );
}

export function AccountView({ flash }: { flash: AccountFlash }) {
  const { data: me, error, isLoading } = useMe();
  const [notice, setNotice] = useState<Flash | undefined>(undefined);
  const reauth = useReauth(me);
  const mustChange = !!me?.user.must_change_password;
  // 最初の知らせは me を読んでから決める（一時パスワードのときも出す）
  const shown = notice === undefined ? (me ? initialFlash(flash, mustChange) : null) : notice;

  if (isLoading) {
    return (
      <div className={styles.page}>
        <Spinner label="アカウントを読み込み中" showLabel />
      </div>
    );
  }
  if (error || !me) {
    return (
      <div className={styles.page}>
        <Notice tone="err">{describeError(error)}</Notice>
      </div>
    );
  }

  return (
    <div className={styles.page}>
      {shown ? (
        <div className={styles.notice}>
          <Notice
            tone={shown.tone}
            action={
              <Button size="sm" variant="ghost" onClick={() => setNotice(null)}>
                閉じる
              </Button>
            }
          >
            {shown.text}
          </Notice>
        </div>
      ) : null}

      <Section id="profile" title="プロフィール" description="ほかの利用者と管理者に表示される名前">
        <Profile me={me} onNotice={setNotice} />
      </Section>

      <Section id="methods" title="ログイン方法" description="GitHub を主に、パスワードも設定できます">
        <LoginMethods me={me} onNotice={setNotice} run={reauth.run} openPassword={flash.passwordRequired || mustChange} />
      </Section>

      <Section
        id="sessions"
        title="セッション"
        description={
          me.user.github
            ? "まとめて切るときは、GitHub でもう一度本人確認をします"
            : "まとめて切るときは、パスワードでもう一度本人確認をします"
        }
      >
        <SessionsSection onNotice={setNotice} run={reauth.run} />
      </Section>

      {me.usage ? (
        <Section id="usage" title="使用量" description="上限は管理者が決めます">
          <Usage usage={me.usage} />
        </Section>
      ) : null}

      {/* モバイルは設定・管理をここから開く（mocks/mobile/07）。PC はアイコン列にある */}
      <nav className={styles.mobileLinks} aria-label="ほかの画面">
        <Link href="/settings" className={styles.linkRow}>
          <SettingsIcon size={16} />
          <span className={styles.linkLabel}>設定</span>
          <span className={styles.linkSub}>テーマ · 既定値 · 通知</span>
          <span aria-hidden="true">›</span>
        </Link>
        {me.user.role === "admin" ? (
          <Link href="/admin" className={styles.linkRow}>
            <AdminIcon size={16} />
            <span className={styles.linkLabel}>管理</span>
            <span className={styles.linkSub}>管理者だけ</span>
            <span aria-hidden="true">›</span>
          </Link>
        ) : null}
      </nav>

      <Section id="logout" title="ログアウト" description="GitHub からはログアウトしません">
        <Logout onNotice={setNotice} />
      </Section>

      {reauth.dialog}
    </div>
  );
}

function Profile({ me, onNotice }: { me: Me; onNotice: (f: Flash) => void }) {
  const { mutate } = useSWRConfig();
  const [name, setName] = useState(me.user.display_name);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState<"save" | "refresh" | null>(null);

  async function save(e: React.FormEvent) {
    e.preventDefault();
    const v = validateDisplayName(name);
    setError(v);
    if (v) return;
    setBusy("save");
    try {
      await api("/api/me", { method: "PATCH", json: { display_name: name.trim() } });
      await mutate(ME_KEY);
      onNotice({ tone: "ok", text: "表示名を保存しました。" });
    } catch (err) {
      if (err instanceof ApiError && err.kind === "invalid") setError(errorMessage("invalid", "display_name"));
      else onNotice({ tone: "err", text: describeError(err) });
    } finally {
      setBusy(null);
    }
  }

  async function refresh() {
    setBusy("refresh");
    try {
      // GitHub の認可を通して取り直す。戻ると /account?result=refreshed
      const res = await api<AuthorizeUrl>("/api/me/github/refresh", { method: "POST", json: { next: "/account" } });
      navigation.assign(res.authorize_url);
    } catch (err) {
      onNotice({ tone: "err", text: describeError(err) });
      setBusy(null);
    }
  }

  return (
    <div className={styles.stack}>
      <form className={styles.profileRow} onSubmit={save} noValidate aria-label="表示名の変更">
        <Avatar name={me.user.display_name} src={me.user.github?.avatar_url} size={52} />
        <div className={styles.profileField}>
          <label htmlFor="account-name" className="visually-hidden">
            表示名
          </label>
          <TextInput
            id="account-name"
            value={name}
            autoComplete="nickname"
            onChange={(e) => setName(e.target.value)}
            invalid={!!error}
            aria-describedby={describedBy("account-name", { error })}
          />
          {error ? (
            <p id="account-name-error" className={styles.fieldError}>
              {error}
            </p>
          ) : null}
        </div>
        <Button type="submit" disabled={busy !== null || name.trim() === me.user.display_name}>
          保存
        </Button>
      </form>
      <p className={`mono muted ${styles.profileSub}`}>
        {[me.user.github?.login, me.user.role === "admin" ? "管理者" : null].filter(Boolean).join(" · ")}
      </p>
      {me.user.github ? (
        <div>
          <Button variant="ghost" size="sm" onClick={refresh} disabled={busy !== null}>
            GitHub の情報（アバター・名前）を取り直す
          </Button>
        </div>
      ) : null}
    </div>
  );
}

function LoginMethods({
  me,
  onNotice,
  run,
  openPassword,
}: {
  me: Me;
  onNotice: (f: Flash) => void;
  run: <T>(action: () => Promise<T>) => Promise<T | undefined>;
  openPassword: boolean;
}) {
  const { mutate } = useSWRConfig();
  const [editing, setEditing] = useState(openPassword);
  const [busy, setBusy] = useState(false);
  const hasPassword = me.user.has_password;
  const canUnlink = hasPassword && !!me.user.email;
  const github = me.user.github?.login;

  async function unlink() {
    setBusy(true);
    try {
      const done = await run(async () => {
        await api("/api/me/github", { method: "DELETE" });
        return true;
      });
      if (done) {
        await mutate(ME_KEY);
        onNotice({ tone: "ok", text: "GitHub の連携を外しました。これからはパスワードでログインします。" });
      }
    } catch (err) {
      onNotice({ tone: "err", text: describeError(err) });
    } finally {
      setBusy(false);
    }
  }

  async function link() {
    setBusy(true);
    try {
      // 連携は GitHub の認可を通す。戻ると /account?result=linked
      const res = await api<AuthorizeUrl>("/api/me/github/link", { method: "POST", json: { next: "/account" } });
      navigation.assign(res.authorize_url);
    } catch (err) {
      onNotice({ tone: "err", text: describeError(err) });
      setBusy(false);
    }
  }

  return (
    <div className={styles.stack}>
      <div className={styles.methods}>
        <div className={styles.methodRow}>
          <span className={styles.methodName}>GitHub</span>
          <span className={styles.methodValue}>
            {github ? (
              <>
                <span className="mono">{github}</span>
                <Badge tone="ok">連携済み</Badge>
              </>
            ) : (
              <span className="muted">連携なし</span>
            )}
          </span>
          <span className={styles.methodAction}>
            {github ? (
              <Button
                onClick={unlink}
                disabled={!canUnlink || busy}
                aria-describedby="methods-hint"
              >
                連携を外す
              </Button>
            ) : (
              <Button onClick={link} disabled={busy}>
                連携する
              </Button>
            )}
          </span>
        </div>
        <div className={styles.methodRow}>
          <span className={styles.methodName}>パスワード</span>
          <span className={styles.methodValue}>
            {hasPassword ? <Badge tone="ok">設定済み</Badge> : <span className="muted">設定なし</span>}
          </span>
          <span className={styles.methodAction}>
            <Button onClick={() => setEditing((v) => !v)} aria-expanded={editing} aria-controls="password-form">
              {editing ? "閉じる" : hasPassword ? "変更する" : "設定する"}
            </Button>
          </span>
        </div>
      </div>
      {editing ? (
        <PasswordForm
          id="password-form"
          hasPassword={hasPassword}
          run={run}
          onDone={async (text) => {
            setEditing(false);
            await mutate(ME_KEY);
            onNotice({ tone: "ok", text });
          }}
          onError={(text) => onNotice({ tone: "err", text })}
        />
      ) : null}
      <p id="methods-hint" className={styles.hint}>
        連携を外せるのは、パスワードを設定しているときだけです。パスワードは 12 文字以上。
      </p>
    </div>
  );
}

function Usage({ usage }: { usage: NonNullable<Me["usage"]> }) {
  const items = [
    { label: "今日", value: usage.today, limit: usage.daily_limit },
    { label: "今週", value: usage.week, limit: usage.weekly_limit },
  ];
  return (
    <dl className={styles.usage}>
      {items.map((i) => (
        <div key={i.label} className={styles.usageItem}>
          <dt className={styles.usageLabel}>{i.label}</dt>
          <dd className={styles.usageValue}>
            <span className={`mono ${styles.usageNumber}`}>{i.value}</span>
            <span className="muted"> / {i.limit == null ? "上限なし" : `${i.limit} 枚`}</span>
          </dd>
        </div>
      ))}
    </dl>
  );
}

function Logout({ onNotice }: { onNotice: (f: Flash) => void }) {
  const { mutate } = useSWRConfig();
  const router = useRouter();
  const [busy, setBusy] = useState(false);
  async function logout() {
    setBusy(true);
    try {
      await api("/api/auth/logout", { method: "POST" });
    } catch (err) {
      // 期限切れ（401）ならもうログアウトしている
      if (!(err instanceof ApiError && err.status === 401)) {
        onNotice({ tone: "err", text: describeError(err) });
        setBusy(false);
        return;
      }
    }
    await mutate(() => true, undefined, { revalidate: false });
    router.replace("/login?result=logged_out");
    router.refresh();
  }
  return (
    <div>
      <Button onClick={logout} disabled={busy}>
        ログアウト
      </Button>
    </div>
  );
}
