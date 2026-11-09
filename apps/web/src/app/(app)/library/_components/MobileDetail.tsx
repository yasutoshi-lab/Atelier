"use client";

// モバイルの詳細（全画面の <dialog>）。「閉じる」・Esc・戻るで一覧へ。

import { useEffect, useRef } from "react";
import { Button } from "@/components/ui";
import styles from "./library.module.css";

export function MobileDetail({ open, onClose, children }: { open: boolean; onClose: () => void; children: React.ReactNode }) {
  const ref = useRef<HTMLDialogElement>(null);
  useEffect(() => {
    const el = ref.current;
    if (!el) return;
    if (open && !el.open) el.showModal?.();
    if (!open && el.open) el.close?.();
  }, [open]);
  return (
    <dialog
      ref={ref}
      className={styles.mobileDetail}
      aria-label="画像の詳細"
      onClose={onClose}
      onCancel={(e) => {
        e.preventDefault();
        onClose();
      }}
    >
      {open ? (
        <div className={styles.mobileDetailBody}>
          <div className={styles.mobileDetailHead}>
            <Button variant="ghost" size="sm" onClick={onClose}>
              ← 一覧へ
            </Button>
          </div>
          {children}
        </div>
      ) : null}
    </dialog>
  );
}
