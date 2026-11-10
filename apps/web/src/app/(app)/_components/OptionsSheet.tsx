"use client";

// モバイルの条件のシート（mocks/mobile/02）。下から出る <dialog>。Esc・背景のタップ・「決定」で閉じる。
// 値はその場でフォームに入る（「決定」は閉じるだけ）。

import { useEffect, useId, useRef } from "react";
import { Button } from "@/components/ui";
import type { GenerateFormState } from "@/lib/persist";
import type { FormErrors } from "./form";
import styles from "./generate.module.css";
import { Options } from "./Options";

export type OptionsSheetProps = {
  open: boolean;
  onClose: () => void;
  form: GenerateFormState;
  onChange: (patch: Partial<GenerateFormState>) => void;
  onReset: () => void;
  errors: FormErrors;
  dims: [number, number] | null;
  defaults: { steps: number; cfg_scale: number };
};

export function OptionsSheet({ open, onClose, form, onChange, onReset, errors, dims, defaults }: OptionsSheetProps) {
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
        // 背景（dialog 自身）のタップで閉じる
        if (e.target === e.currentTarget) onClose();
      }}
    >
      {open ? (
        <div className={styles.sheetBody}>
          <div className={styles.sheetHandle} aria-hidden="true" />
          <div className={styles.sheetHead}>
            <h2 id={titleId} className={styles.sheetTitle}>
              条件
            </h2>
            <Button variant="ghost" size="sm" onClick={onReset}>
              既定に戻す
            </Button>
          </div>
          <Options form={form} onChange={onChange} errors={errors} dims={dims} defaults={defaults} variant="sheet" />
          <Button variant="primary" size="lg" block onClick={onClose}>
            決定
          </Button>
        </div>
      ) : null}
    </dialog>
  );
}
