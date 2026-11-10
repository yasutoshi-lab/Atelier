"use client";

import { useEffect, useId, useRef } from "react";
import { cx } from "./cx";
import styles from "./Dialog.module.css";

export type DialogProps = {
  open: boolean;
  /** Esc・「キャンセル」で閉じる */
  onClose: () => void;
  title: React.ReactNode;
  /** 下端のボタン（3 つまで。取り消しは「キャンセル」） */
  actions?: React.ReactNode;
  className?: string;
  children?: React.ReactNode;
};

/**
 * 画面を止めるダイアログ（ui-requirements 6.2「操作が必要なことは、画面を止めるダイアログで」）。
 * ネイティブの <dialog> の showModal を使う（フォーカスの閉じ込めと Esc はブラウザが行う）。
 * mocks には無いので、パネルの見た目に合わせた最小の形。
 */
export function Dialog({ open, onClose, title, actions, className, children }: DialogProps) {
  const ref = useRef<HTMLDialogElement>(null);
  const titleId = useId();

  useEffect(() => {
    const el = ref.current;
    if (!el) return;
    if (open && !el.open) {
      if (typeof el.showModal === "function") el.showModal();
      else el.setAttribute("open", "");
    } else if (!open && el.open) {
      if (typeof el.close === "function") el.close();
      else el.removeAttribute("open");
    }
  }, [open]);

  return (
    <dialog
      ref={ref}
      className={cx(styles.dialog, className)}
      aria-labelledby={titleId}
      onCancel={(e) => {
        e.preventDefault();
        e.stopPropagation();
        onClose();
      }}
      // React は入れ子の <dialog> の close・cancel を外側の <dialog> にも伝える。拡大表示・モバイルの詳細の中で
      // 確認を出したときに、確認を閉じただけで外側まで閉じないよう止める
      onClose={(e) => e.stopPropagation()}
      onKeyDown={(e) => e.stopPropagation()}
    >
      <h2 id={titleId} className={styles.title}>
        {title}
      </h2>
      {children ? <div className={styles.body}>{children}</div> : null}
      {actions ? <div className={styles.actions}>{actions}</div> : null}
    </dialog>
  );
}
