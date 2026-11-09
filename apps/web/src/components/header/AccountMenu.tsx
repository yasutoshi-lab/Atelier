"use client";

// アカウントのメニュー（PC のアイコン列の下端の丸。ui-requirements 3.2 節）。
// ■ 担当: Phase 2。/api/me の表示名・GitHub のユーザー名・役割を出す最小の形まで作ってある。
//   ログアウトはアカウント画面の中に置く決まり（3.2 節）なので、ここには置かない。
//   モバイルはタブバーの「アカウント」から入るので、この部品は出さない。

import Link from "next/link";
import { useEffect, useId, useRef, useState } from "react";
import { Avatar } from "@/components/ui";
import { useMe } from "@/lib/me";
import styles from "./Header.module.css";

export function AccountMenu() {
  const { data: me } = useMe();
  const [open, setOpen] = useState(false);
  const rootRef = useRef<HTMLDivElement>(null);
  const buttonRef = useRef<HTMLButtonElement>(null);
  const menuId = useId();

  useEffect(() => {
    if (!open) return;
    function onPointerDown(e: PointerEvent) {
      if (!rootRef.current?.contains(e.target as Node)) setOpen(false);
    }
    function onKeyDown(e: KeyboardEvent) {
      if (e.key === "Escape") {
        setOpen(false);
        buttonRef.current?.focus();
      }
    }
    document.addEventListener("pointerdown", onPointerDown);
    document.addEventListener("keydown", onKeyDown);
    return () => {
      document.removeEventListener("pointerdown", onPointerDown);
      document.removeEventListener("keydown", onKeyDown);
    };
  }, [open]);

  const name = me?.user.display_name ?? "";
  const sub = me
    ? [me.user.github?.login, me.user.role === "admin" ? "管理者" : null].filter(Boolean).join(" · ")
    : "";

  return (
    <div ref={rootRef} className={styles.account}>
      <button
        ref={buttonRef}
        type="button"
        className={styles.accountButton}
        aria-label={name ? `アカウント（${name}）` : "アカウント"}
        aria-haspopup="true"
        aria-expanded={open}
        aria-controls={open ? menuId : undefined}
        onClick={() => setOpen((v) => !v)}
      >
        <Avatar name={name || "?"} src={me?.user.github?.avatar_url} size={30} />
      </button>
      {open ? (
        <div id={menuId} className={styles.menu}>
          <div className={styles.menuHead}>
            <div className={styles.menuName}>{name || "読み込み中"}</div>
            {sub ? <div className={`mono ${styles.menuSub}`}>{sub}</div> : null}
          </div>
          <Link className={styles.menuItem} href="/account" onClick={() => setOpen(false)}>
            アカウント
          </Link>
          <Link className={styles.menuItem} href="/settings" onClick={() => setOpen(false)}>
            設定
          </Link>
        </div>
      ) : null}
    </div>
  );
}
