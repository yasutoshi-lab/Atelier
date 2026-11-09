"use client";

// ログイン系の画面の共通の部品（見出し・GitHub のボタン・パスワード欄・アクセスの案内）。

import { useId, useState, useSyncExternalStore } from "react";
import { Button, TextInput, cx } from "@/components/ui";
import type { TextInputProps } from "@/components/ui/TextInput";
import { LogoMark } from "@/components/shell/icons";
import styles from "./AuthUi.module.css";

export { styles as authStyles };

export function AuthHead({
  title,
  lead,
  eyebrow,
  logo = true,
  align = "center",
}: {
  title: React.ReactNode;
  lead?: React.ReactNode;
  eyebrow?: React.ReactNode;
  logo?: boolean;
  align?: "center" | "left";
}) {
  return (
    <header className={cx(styles.head, align === "left" && styles.headLeft)}>
      {logo ? (
        <span className={styles.logo}>
          <LogoMark size={40} strokeWidth={1.1} />
        </span>
      ) : null}
      {eyebrow ? <span className={styles.eyebrow}>{eyebrow}</span> : null}
      <h1 className={styles.title}>{title}</h1>
      {lead ? <p className={styles.lead}>{lead}</p> : null}
    </header>
  );
}

export function GitHubMark({ size = 22 }: { size?: number }) {
  return (
    <svg className={styles.ghMark} width={size} height={size} viewBox="0 0 24 24" aria-hidden="true">
      <circle cx="12" cy="12" r="10.5" fill="none" stroke="currentColor" strokeWidth="1.3" />
      <text x="12" y="15.2" textAnchor="middle" fontSize="8.5" fontWeight="600" fill="currentColor">
        GH
      </text>
    </svg>
  );
}

/** 「GitHub で続ける」（白い主ボタン）。押すと Backend の start へ画面ごと移る。 */
export function GitHubButton({ onClick, disabled }: { onClick: () => void; disabled?: boolean }) {
  return (
    <Button variant="primary" size="lg" block onClick={onClick} disabled={disabled}>
      <GitHubMark />
      GitHub で続ける
    </Button>
  );
}

/** パスワード欄（「表示」の切り替え付き）。貼り付けとパスワード管理ツールを妨げない。 */
export function PasswordInput(props: Omit<TextInputProps, "type">) {
  const [shown, setShown] = useState(false);
  const fallback = useId();
  const id = props.id ?? fallback;
  return (
    <div className={styles.passwordWrap}>
      <TextInput {...props} id={id} type={shown ? "text" : "password"} spellCheck={false} autoCapitalize="off" />
      <button
        type="button"
        className={styles.reveal}
        aria-pressed={shown}
        aria-controls={id}
        aria-label={shown ? "パスワードを隠す" : "パスワードを表示"}
        onClick={() => setShown((v) => !v)}
      >
        {shown ? "隠す" : "表示"}
      </button>
    </div>
  );
}

const noopSubscribe = () => () => {};

/** 今のオリジン（「アクセスは http://… から」）。サーバーでは空。 */
export function useOrigin(): string {
  return useSyncExternalStore(
    noopSubscribe,
    () => window.location.origin,
    () => "",
  );
}

/** 下端の案内（アクセスする URL と、GitHub からはログアウトしないこと）。 */
export function AccessNote({ logoutNote = false }: { logoutNote?: boolean }) {
  const origin = useOrigin();
  if (!origin && !logoutNote) return null;
  return (
    <p className={styles.access}>
      {origin ? (
        <>
          アクセスは <span className="mono">{origin}</span> から
        </>
      ) : null}
      {origin && logoutNote ? " · " : null}
      {logoutNote ? "ログアウトしても GitHub からはログアウトしません" : null}
    </p>
  );
}
