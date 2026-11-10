"use client";

// モバイルの下から出るシート（mocks/mobile/02 と同じ見た目）。説明の「条件」などに使う。
// Esc・背景のタップ・「決定」で閉じる。

import { useEffect, useId, useRef } from "react";
import { Button } from "@/components/ui";
import styles from "./media.module.css";

export function Sheet({
  open,
  onClose,
  title,
  children,
}: {
  open: boolean;
  onClose: () => void;
  title: string;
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
      className={styles.sheet}
      aria-labelledby={titleId}
      onClose={onClose}
      onClick={(e) => {
        if (e.target === e.currentTarget) onClose();
      }}
    >
      {open ? (
        <div className={styles.sheetBody}>
          <div className={styles.sheetHandle} aria-hidden="true" />
          <h2 id={titleId} className={styles.sheetTitle}>
            {title}
          </h2>
          {children}
          <Button variant="primary" size="lg" block onClick={onClose}>
            決定
          </Button>
        </div>
      ) : null}
    </dialog>
  );
}
