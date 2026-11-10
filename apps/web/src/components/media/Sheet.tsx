"use client";

// モバイルの下から出るシート（mocks/mobile/02 と同じ見た目）。生成と説明の「条件」に使う。
// 閉じ方は、上の暗い部分のタップ・右上の「閉じる」・下の「決定」・Esc（戻る）。
//
// 暗い部分は ::backdrop のタップに頼らず、<dialog> を画面いっぱいに広げて、その上半分に置いた要素で受ける。
// ::backdrop のタップがクリックとして届かないブラウザがあっても閉じられるようにするため。
// 「決定」はシートの下端に固定し、条件が長くてスクロールしても隠れないようにする。
// side を付けると、PC（768 px 以上）では右から出る欄になる（履歴など。モバイルは下から出るまま）。

import { useEffect, useId, useRef } from "react";
import { Button, cx } from "@/components/ui";
import styles from "./media.module.css";

export function Sheet({
  open,
  onClose,
  title,
  action,
  confirm = true,
  side = false,
  children,
}: {
  open: boolean;
  onClose: () => void;
  title: string;
  /** 見出しの右に置く操作（「既定に戻す」など） */
  action?: React.ReactNode;
  /** 下端の「決定」を出すか */
  confirm?: boolean;
  /** PC では右から出る欄にする */
  side?: boolean;
  children: React.ReactNode;
}) {
  const ref = useRef<HTMLDialogElement>(null);
  const titleId = useId();
  useEffect(() => {
    const el = ref.current;
    if (!el) return;
    if (open && !el.open) el.showModal?.();
    if (!open && el.open) el.close?.();
  }, [open]);
  return (
    <dialog
      ref={ref}
      className={cx(styles.sheet, side && styles.sheetSide)}
      aria-labelledby={titleId}
      onClose={onClose}
      onClick={(e) => {
        if (e.target === e.currentTarget) onClose();
      }}
    >
      {open ? (
        <>
          <div className={styles.sheetScrim} aria-hidden="true" data-testid="sheet-scrim" onClick={onClose} />
          <div className={styles.sheetPanel}>
            <div className={styles.sheetHandle} aria-hidden="true" />
            <div className={styles.sheetHead}>
              <h2 id={titleId} className={styles.sheetTitle}>
                {title}
              </h2>
              {action}
              <button type="button" className={styles.sheetClose} aria-label="閉じる" onClick={onClose}>
                <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" aria-hidden="true">
                  <path d="M6 6l12 12M18 6L6 18" />
                </svg>
              </button>
            </div>
            <div className={styles.sheetScroll}>{children}</div>
            {confirm ? (
              <div className={styles.sheetFoot}>
                <Button variant="primary" size="lg" block onClick={onClose}>
                  決定
                </Button>
              </div>
            ) : null}
          </div>
        </>
      ) : null}
    </dialog>
  );
}
