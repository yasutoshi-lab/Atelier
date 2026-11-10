"use client";

// モバイルの詳細（全画面の <dialog>）。「閉じる」・Esc・戻るで一覧へ。
// 一覧の前後の画像へは、画像の左右の「‹ ›」（Detail の nav）と ←→ キーで移る。位置の「2 / 5」はヘッダーに出す。

import { useEffect, useRef } from "react";
import { StepCount, stepKeys, type Step } from "@/components/media/StepNav";
import { Button } from "@/components/ui";
import styles from "./library.module.css";

export function MobileDetail({
  open,
  onClose,
  index,
  total,
  onStep,
  children,
}: {
  open: boolean;
  onClose: () => void;
  /** 一覧の中の位置（一覧に無ければ -1） */
  index: number;
  total: number;
  onStep: Step;
  children: React.ReactNode;
}) {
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
      onKeyDown={index >= 0 ? stepKeys(onStep) : undefined}
    >
      {open ? (
        <div className={styles.mobileDetailBody}>
          <div className={styles.mobileDetailHead}>
            <Button variant="ghost" size="sm" onClick={onClose}>
              ← 一覧へ
            </Button>
            {index >= 0 ? <StepCount index={index} total={total} /> : null}
          </div>
          {children}
        </div>
      ) : null}
    </dialog>
  );
}
