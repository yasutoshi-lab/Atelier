// 編集の指示と送るプロンプト（qwen_image_core.build_prompt・mark_hint と同じ決まり）と、
// POST /api/jobs/edit の本文（設計 7 節: source_image_id・method・instruction・instruction_ja・mark）。

import type { EditMethod, ModelCapabilities } from "@/lib/types";

/** 印のときに指示の後ろへ足す定型文（qwen_image_core.MARK_SUFFIX） */
export const MARK_SUFFIX = "Remove the red circle. Keep everything else unchanged.";

export const EDIT_METHODS: readonly EditMethod[] = ["whole", "mark"];

/** MiniMax-H3-Image の編集で指示の前に置く文（API の app/service/edit.py の H3_EDIT_PREFIX。#92） */
export const H3_EDIT_PREFIX = "Edit <Picture 1>. ";

export function buildEditPrompt(
  method: EditMethod,
  instruction: string,
  modelType: ModelCapabilities["model_type"] = "qwen",
): string {
  const text = instruction.trim();
  const prompt = method === "mark" ? `${text} ${MARK_SUFFIX}`.trim() : text;
  return modelType === "minimax" && prompt ? H3_EDIT_PREFIX + prompt : prompt;
}

/** 英語で円を指す語（qwen_image_core.MARK_WORDS）と、日本語で印を指す語 */
const MARK_WORDS = /circle/i;
const MARK_WORDS_JA = /印|囲|丸で|円で|赤い円|赤丸/;

/**
 * 印で指定しているのに、指示が印の場所を指していないか（「the circled umbrella」「印で囲んだ傘」）。
 * 円で指さないと、ほかの目立つ物が変わることがある（doc/usage.md・2026-11-09 の検証）。
 */
export function needsMarkHint(method: EditMethod, instruction: string): boolean {
  const text = instruction.trim();
  if (method !== "mark" || !text) return false;
  return !MARK_WORDS.test(text) && !MARK_WORDS_JA.test(text);
}

export type EditErrors = Partial<Record<"instruction" | "mark" | "source", string>>;

export function validateEdit(input: { sourceId: string | null; method: EditMethod; instruction: string; marked: boolean }): EditErrors {
  const errors: EditErrors = {};
  if (!input.sourceId) errors.source = "元画像を選んでください。";
  if (!input.instruction.trim()) errors.instruction = "編集の指示を入れてください。";
  if (input.method === "mark" && !input.marked) errors.mark = "編集したい場所を、画像の上に赤い印で囲んでください。";
  return errors;
}

export function buildEditBody(input: {
  sourceId: string;
  method: EditMethod;
  instruction: string;
  /** 翻訳で置き換える前の日本語 */
  instructionJa?: string | null;
  mark?: Blob | null;
  seed?: number | null;
}): FormData {
  const fd = new FormData();
  fd.set("source_image_id", input.sourceId);
  fd.set("method", input.method);
  fd.set("instruction", input.instruction.trim());
  if (input.instructionJa) fd.set("instruction_ja", input.instructionJa);
  if (input.method === "mark" && input.mark) fd.set("mark", input.mark, "mark.png");
  if (input.seed != null) fd.set("seed", String(input.seed));
  return fd;
}

// ── 入力の保持（指示と方法。元画像とジョブは URL の ?image=・?job=） ──

export const EDIT_STORAGE_KEY = "atelier:edit:v1";

export type EditFormState = {
  method: EditMethod;
  instruction: string;
  /** 翻訳で置き換える前の文（「戻す」） */
  undoInstruction: string | null;
  /** 日本語 → 英語で置き換えたときの元の日本語 */
  instructionJa: string | null;
};

export const DEFAULT_EDIT_FORM: EditFormState = { method: "mark", instruction: "", undoInstruction: null, instructionJa: null };

function storage(): Storage | null {
  try {
    return typeof window === "undefined" ? null : window.localStorage;
  } catch {
    return null;
  }
}

export function loadEditForm(store: Storage | null = storage()): EditFormState {
  try {
    const raw = JSON.parse(store?.getItem(EDIT_STORAGE_KEY) ?? "null");
    if (!raw || typeof raw !== "object") return { ...DEFAULT_EDIT_FORM };
    return {
      method: raw.method === "whole" ? "whole" : "mark",
      instruction: typeof raw.instruction === "string" ? raw.instruction : "",
      undoInstruction: typeof raw.undoInstruction === "string" ? raw.undoInstruction : null,
      instructionJa: typeof raw.instructionJa === "string" ? raw.instructionJa : null,
    };
  } catch {
    return { ...DEFAULT_EDIT_FORM };
  }
}

export function saveEditForm(form: EditFormState, store: Storage | null = storage()): void {
  try {
    store?.setItem(EDIT_STORAGE_KEY, JSON.stringify(form));
  } catch {
    // 黙る
  }
}
