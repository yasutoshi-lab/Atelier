"use client";

// モバイルの条件のシート（mocks/mobile/02）。閉じ方は components/media/Sheet.tsx と同じ。
// 値はその場でフォームに入る（「決定」は閉じるだけ）。

import { Sheet } from "@/components/media/Sheet";
import { Button } from "@/components/ui";
import type { GenerateFormState } from "@/lib/persist";
import type { FormErrors } from "./form";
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
  return (
    <Sheet
      open={open}
      onClose={onClose}
      title="条件"
      action={
        <Button variant="ghost" size="sm" onClick={onReset}>
          既定に戻す
        </Button>
      }
    >
      <Options form={form} onChange={onChange} errors={errors} dims={dims} defaults={defaults} variant="sheet" />
    </Sheet>
  );
}
