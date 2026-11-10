// 画像の説明（ui-requirements 5.4 節）の入力の検証・本文・保持・結果の読み方。

import type { Job } from "@/lib/types";

export const MAX_IMAGES = 4;
export const DEFAULT_PROMPT = "この画像を詳しく説明してください。";
export const DEFAULT_MAX_TOKENS = 2048;
/** 前の既定値。ブラウザに残った値がこれなら、新しい既定値に読み替える */
const OLD_DEFAULT_MAX_TOKENS = "512";
export const MAX_TOKENS_LIMIT = 4096;
export const MAX_TEMPERATURE = 2;

/** よく使う指示 */
export const PRESETS: Array<{ label: string; prompt: string }> = [
  { label: "詳しく説明する", prompt: DEFAULT_PROMPT },
  {
    label: "画像生成のプロンプト（英語）にする",
    prompt:
      "Describe this image as a detailed English prompt for an image generation model. Output only the prompt, in one paragraph.",
  },
  { label: "一文で要約する", prompt: "この画像を一文で要約してください。" },
];

export type DescribeFormState = {
  imageIds: string[];
  prompt: string;
  maxTokens: string;
  temperature: string;
  currentJobId: string | null;
};

export const DEFAULT_DESCRIBE_FORM: DescribeFormState = {
  imageIds: [],
  prompt: DEFAULT_PROMPT,
  maxTokens: String(DEFAULT_MAX_TOKENS),
  temperature: "0",
  currentJobId: null,
};

export type DescribeErrors = Partial<Record<"images" | "prompt" | "maxTokens" | "temperature", string>>;

export function validateDescribe(f: DescribeFormState): DescribeErrors {
  const e: DescribeErrors = {};
  if (f.imageIds.length === 0) e.images = "画像を 1 枚以上選んでください。";
  if (f.imageIds.length > MAX_IMAGES) e.images = `画像は ${MAX_IMAGES} 枚までです。`;
  const mt = f.maxTokens.trim();
  if (!/^\d+$/.test(mt) || Number(mt) < 1 || Number(mt) > MAX_TOKENS_LIMIT) {
    e.maxTokens = `1〜${MAX_TOKENS_LIMIT} の整数を入れてください。`;
  }
  const t = f.temperature.trim();
  if (!/^\d+(\.\d+)?$/.test(t) || Number(t) > MAX_TEMPERATURE) e.temperature = `0〜${MAX_TEMPERATURE} の数を入れてください。`;
  return e;
}

/** POST /api/jobs/describe の本文（image_ids[]・prompt・max_tokens・temperature） */
export function buildDescribeBody(f: DescribeFormState): FormData {
  const fd = new FormData();
  for (const id of f.imageIds.slice(0, MAX_IMAGES)) fd.append("image_ids[]", id);
  fd.set("prompt", f.prompt.trim() || DEFAULT_PROMPT);
  fd.set("max_tokens", f.maxTokens.trim());
  fd.set("temperature", f.temperature.trim());
  return fd;
}

/** 結果（job.result の text・truncated・usage）。truncated が無ければ使ったトークン数で決める */
export function describeResult(job: Pick<Job, "result" | "params"> | null | undefined): {
  text: string;
  truncated: boolean;
  completion: number | null;
  maxTokens: number | null;
  /** 利用者が直した文か（result.edited_at がある） */
  edited: boolean;
} | null {
  const r = job?.result;
  if (!r || typeof r.text !== "string") return null;
  const usage = (r.usage ?? null) as { completion_tokens?: number } | null;
  const completion = typeof usage?.completion_tokens === "number" ? usage.completion_tokens : null;
  const maxTokens = typeof job?.params?.max_tokens === "number" ? (job.params.max_tokens as number) : null;
  const truncated = typeof r.truncated === "boolean" ? r.truncated : completion != null && maxTokens != null && completion >= maxTokens;
  return { text: r.text, truncated, completion, maxTokens, edited: typeof r.edited_at === "string" };
}

export const DESCRIBE_STORAGE_KEY = "atelier:describe:v1";

function storage(): Storage | null {
  try {
    return typeof window === "undefined" ? null : window.localStorage;
  } catch {
    return null;
  }
}

export function loadDescribeForm(store: Storage | null = storage()): DescribeFormState {
  try {
    const r = JSON.parse(store?.getItem(DESCRIBE_STORAGE_KEY) ?? "null");
    if (!r || typeof r !== "object") return { ...DEFAULT_DESCRIBE_FORM };
    const str = (v: unknown, d: string) => (typeof v === "string" ? v : d);
    return {
      imageIds: Array.isArray(r.imageIds) ? r.imageIds.filter((v: unknown): v is string => typeof v === "string").slice(0, MAX_IMAGES) : [],
      prompt: str(r.prompt, DEFAULT_PROMPT),
      // 前の既定の 512 は「詳しく説明する」で文が途中で切れやすかったので、残っていても新しい既定にする
      maxTokens: r.maxTokens === OLD_DEFAULT_MAX_TOKENS ? DEFAULT_DESCRIBE_FORM.maxTokens : str(r.maxTokens, DEFAULT_DESCRIBE_FORM.maxTokens),
      temperature: str(r.temperature, DEFAULT_DESCRIBE_FORM.temperature),
      currentJobId: typeof r.currentJobId === "string" ? r.currentJobId : null,
    };
  } catch {
    return { ...DEFAULT_DESCRIBE_FORM };
  }
}

export function saveDescribeForm(f: DescribeFormState, store: Storage | null = storage()): void {
  try {
    store?.setItem(DESCRIBE_STORAGE_KEY, JSON.stringify(f));
  } catch {
    // 黙る
  }
}
