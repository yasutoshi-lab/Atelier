"use client";

// ログインできる人（ui-requirements 4.3・4.8）: 許可一覧の追加・削除、招待リンクの発行・失効、
// Organization の案内（いまは環境変数 GITHUB_ORG。Backend に読み書きの口ができたら表示・変更する）。

import { useState } from "react";
import useSWR, { useSWRConfig } from "swr";
import {
  Badge,
  Button,
  describedBy,
  Field,
  Notice,
  Panel,
  PanelTitle,
  Select,
  Spinner,
  TagChip,
  TextInput,
  type NoticeTone,
} from "@/components/ui";
import { ApiError, api } from "@/lib/api";
import { describeError } from "@/lib/errors";
import type { AdminInvite, AllowlistEntry } from "@/lib/types";
import { formatDate } from "@/app/(app)/account/_lib/datetime";
import { isGithubLogin } from "@/app/(auth)/_lib/auth";
import { listFrom } from "./list";
import styles from "./Admin.module.css";

const ALLOW_KEY = "/api/admin/allowlist";
const INVITES_KEY = "/api/admin/invites";

type Flash = { tone: NoticeTone; text: React.ReactNode } | null;

const STATUS_LABEL: Record<AdminInvite["status"], string> = {
  active: "有効",
  expired: "期限切れ",
  revoked: "失効済み",
  used_up: "使い切り",
};

/** 一覧に出す短い形（/invite/7f3k…q2）。 */
export function shortInvitePath(code: string): string {
  return code.length > 10 ? `/invite/${code.slice(0, 4)}…${code.slice(-2)}` : `/invite/${code}`;
}

export function AccessTab() {
  const [flash, setFlash] = useState<Flash>(null);
  return (
    <div className={styles.stack}>
      {flash ? (
        <Notice
          tone={flash.tone}
          action={
            <Button size="sm" variant="ghost" onClick={() => setFlash(null)}>
              閉じる
            </Button>
          }
        >
          {flash.text}
        </Notice>
      ) : null}
      <div className={styles.accessGrid}>
        <Allowlist onFlash={setFlash} />
        <Invites onFlash={setFlash} />
        <Organization />
      </div>
    </div>
  );
}

function Allowlist({ onFlash }: { onFlash: (f: Flash) => void }) {
  const { mutate } = useSWRConfig();
  const { data, error, isLoading } = useSWR<{ entries: AllowlistEntry[] }>(ALLOW_KEY);
  const entries = listFrom<AllowlistEntry>(data, "entries");
  const [login, setLogin] = useState("");
  const [fieldError, setFieldError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  async function add(e: React.FormEvent) {
    e.preventDefault();
    const v = login.trim().replace(/^@/, "");
    if (!isGithubLogin(v)) {
      setFieldError("GitHub のユーザー名（英数字とハイフン、39 文字まで）を入れてください。");
      return;
    }
    if (entries.some((x) => x.github_login.toLowerCase() === v.toLowerCase())) {
      setFieldError(`${v} はもう許可一覧にあります。`);
      return;
    }
    setFieldError(null);
    setBusy(true);
    try {
      await api(ALLOW_KEY, { method: "POST", json: { github_login: v } });
      setLogin("");
      await mutate(ALLOW_KEY);
      onFlash({ tone: "ok", text: `${v} を許可一覧に足しました。` });
    } catch (err) {
      if (err instanceof ApiError && err.status === 409)
        setFieldError(`${v} はもう許可一覧にあります。`);
      else onFlash({ tone: "err", text: describeError(err) });
    } finally {
      setBusy(false);
    }
  }

  async function remove(l: string) {
    try {
      await api(`${ALLOW_KEY}/${encodeURIComponent(l)}`, { method: "DELETE" });
      await mutate(ALLOW_KEY);
      onFlash({ tone: "ok", text: `${l} を許可一覧から外しました。すでにある利用者のアカウントは残ります。` });
    } catch (err) {
      onFlash({ tone: "err", text: describeError(err) });
    }
  }

  return (
    <Panel surface aria-labelledby="allow-title">
      <PanelTitle id="allow-title">許可一覧（GitHub のユーザー名）</PanelTitle>
      {isLoading ? (
        <Spinner />
      ) : error ? (
        <Notice tone="err">{describeError(error)}</Notice>
      ) : entries.length ? (
        <ul className={styles.chips} aria-label="許可一覧">
          {entries.map((x) => (
            <li key={x.github_login}>
              <TagChip removeLabel={`${x.github_login} を許可一覧から外す`} onRemove={() => remove(x.github_login)}>
                <span className="mono">{x.github_login}</span>
              </TagChip>
            </li>
          ))}
        </ul>
      ) : (
        <p className={styles.note}>まだ誰もいません。空のときは、最初の管理者（ADMIN_GITHUB_LOGIN）だけがログインできます。</p>
      )}
      <form className={styles.inline} onSubmit={add} noValidate aria-label="許可一覧に足す">
        <Field id="allow-login" label={<span className="visually-hidden">GitHub のユーザー名</span>} error={fieldError}>
          <TextInput
            id="allow-login"
            mono
            placeholder="ユーザー名"
            autoCapitalize="off"
            spellCheck={false}
            value={login}
            onChange={(e) => setLogin(e.target.value)}
            invalid={!!fieldError}
            aria-describedby={describedBy("allow-login", { error: fieldError })}
          />
        </Field>
        <Button type="submit" variant="primary" disabled={busy}>
          追加
        </Button>
      </form>
    </Panel>
  );
}

function Invites({ onFlash }: { onFlash: (f: Flash) => void }) {
  const { mutate } = useSWRConfig();
  const { data, error, isLoading } = useSWR<{ invites: AdminInvite[] }>(INVITES_KEY);
  const invites = listFrom<AdminInvite>(data, "invites");
  const [days, setDays] = useState("7");
  const [uses, setUses] = useState("5");
  const [busy, setBusy] = useState(false);

  async function create() {
    setBusy(true);
    try {
      const res = await api<AdminInvite>(INVITES_KEY, {
        method: "POST",
        json: { expires_in_days: Number(days), max_uses: Number(uses) },
      });
      await mutate(INVITES_KEY);
      onFlash({
        tone: "ok",
        text: (
          <>
            招待リンクを発行しました。相手に送ってください。
            <br />
            <code className={`mono ${styles.secret}`}>{res.url}</code> <CopyButton text={res.url} />
          </>
        ),
      });
    } catch (err) {
      onFlash({ tone: "err", text: describeError(err) });
    } finally {
      setBusy(false);
    }
  }

  async function revoke(inv: AdminInvite) {
    try {
      await api(`${INVITES_KEY}/${encodeURIComponent(inv.id)}`, { method: "DELETE" });
      await mutate(INVITES_KEY);
      onFlash({ tone: "ok", text: "招待リンクを失効させました。" });
    } catch (err) {
      onFlash({ tone: "err", text: describeError(err) });
    }
  }

  return (
    <Panel surface aria-labelledby="invite-title">
      <PanelTitle id="invite-title">招待リンク</PanelTitle>
      <div className={styles.inviteForm}>
        <label className={styles.smallField}>
          <span>期限</span>
          <Select value={days} onChange={(e) => setDays(e.target.value)}>
            <option value="1">1 日</option>
            <option value="7">7 日</option>
            <option value="30">30 日</option>
          </Select>
        </label>
        <label className={styles.smallField}>
          <span>回数</span>
          <Select value={uses} onChange={(e) => setUses(e.target.value)}>
            <option value="1">1 回</option>
            <option value="5">5 回</option>
            <option value="20">20 回</option>
          </Select>
        </label>
        <Button onClick={create} disabled={busy}>
          発行
        </Button>
      </div>
      {isLoading ? (
        <Spinner />
      ) : error ? (
        <Notice tone="err">{describeError(error)}</Notice>
      ) : invites.length ? (
        <ul className={styles.invites}>
          {invites.map((inv) => {
            const label = `招待リンク ${shortInvitePath(inv.code)}`;
            return (
              <li key={inv.id} className={styles.invite}>
                <span className="mono" title={inv.url}>
                  {shortInvitePath(inv.code)}
                </span>
                <span className={styles.inviteMeta}>
                  {formatDate(inv.expires_at)} まで · 残り {inv.remaining}
                </span>
                {inv.status === "active" ? (
                  <span className={styles.inviteActions}>
                    <CopyButton text={inv.url} label={`${label} をコピー`} />
                    <Button size="sm" variant="danger" onClick={() => revoke(inv)} aria-label={`${label} を失効させる`}>
                      失効
                    </Button>
                  </span>
                ) : (
                  <Badge tone="muted">{STATUS_LABEL[inv.status] ?? inv.status}</Badge>
                )}
              </li>
            );
          })}
        </ul>
      ) : (
        <p className={styles.note}>発行した招待リンクはありません。</p>
      )}
    </Panel>
  );
}

function CopyButton({ text, label }: { text: string; label?: string }) {
  const [done, setDone] = useState(false);
  return (
    <Button
      size="sm"
      aria-label={label}
      onClick={async () => {
        try {
          await navigator.clipboard.writeText(text);
          setDone(true);
        } catch {
          setDone(false);
        }
      }}
    >
      {done ? "コピーしました" : "コピー"}
    </Button>
  );
}

function Organization() {
  return (
    <Panel surface aria-labelledby="org-title">
      <PanelTitle id="org-title">Organization／Team（任意）</PanelTitle>
      <TextInput
        id="org-name"
        mono
        readOnly
        aria-labelledby="org-title"
        aria-describedby="org-hint"
        value=""
        placeholder="my-org または my-org/team"
      />
      <p id="org-hint" className={styles.note}>
        いまは環境変数 <span className="mono">GITHUB_ORG</span> で設定します（この画面からの変更は次の版で）。
        <span className="mono">read:org</span> と、Organization 側での OAuth App の許可が要ります。
      </p>
    </Panel>
  );
}
