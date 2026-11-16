// 生成の条件の検証と、POST /api/jobs/generate の本文の組み立て（設計 7 節）。
// 画面の部品から切り離して、単体テストで確かめる。

import { QWEN_CAPABILITIES } from "@/lib/model";
import type { ModelCapabilities } from "@/lib/types";
import type { Aspect, GenerateFormState } from "@/lib/persist";

export const MAX_REF_IMAGES = 4;
export const SEED_MAX = 2 ** 31 - 1;
export const STEPS_MAX = 100;
export const CFG_MIN = 1;
export const CFG_MAX = 20;
/** 参考画像に合わせるときの面積（qwen_image_core.AUTO_AREA） */
export const AUTO_AREA = 1024 * 1024;
export const DEFAULT_SIZE: [number, number] = [1024, 1024];
/** 幅・高さの直接入力（Backend の MAX_SIDE と、32 の倍数） */
export const SIDE_STEP = 32;
export const SIDE_MIN = 32;
export const SIDE_MAX = 4096;
/** 1 回の枚数（Backend の MAX_IMAGES_PER_JOB）。1〜4 は選択、5 以上は詳細の数値入力 */
export const COUNT_MAX = 100;
export const COUNT_CHOICES = 4;

/** 縦横比のプリセット */
export const ASPECT_SIZES: Record<Exclude<Aspect, "ref">, [number, number]> = {
  "1:1": [1024, 1024],
  "4:3": [1152, 896],
  "3:4": [896, 1152],
  "16:9": [1344, 768],
  "9:16": [768, 1344],
};

const INT = /^\d+$/;
const NUM = /^\d+(\.\d+)?$/;

export type RefDims = { width: number | null; height: number | null };

/** 最後の参考画像の縦横比で面積を約 1024×1024 にし、32 の倍数に丸める（qwen_image_core.auto_size）。 */
export function autoSize(last: RefDims | undefined): [number, number] | null {
  if (!last?.width || !last?.height) return null;
  const ratio = last.width / last.height;
  const width = Math.sqrt(AUTO_AREA * ratio);
  return [Math.max(32, Math.round(width / 32) * 32), Math.max(32, Math.round(width / ratio / 32) * 32)];
}

type SizeFields = Pick<GenerateFormState, "width" | "height">;
type CountFields = Pick<GenerateFormState, "n" | "count">;

/** 幅・高さを直接入れているか（どちらかが空でない）。入れていればプリセットより優先する */
export function hasCustomSize(form: SizeFields): boolean {
  return !!(form.width.trim() || form.height.trim());
}

function sideError(value: string): string | null {
  const v = value.trim();
  if (!v) return "幅と高さの両方を入れてください。";
  if (!INT.test(v)) return "整数を入れてください。";
  const n = Number(v);
  if (n < SIDE_MIN || n > SIDE_MAX) return `${SIDE_MIN}〜${SIDE_MAX} にしてください。`;
  if (n % SIDE_STEP) return `${SIDE_STEP} の倍数にしてください（例: ${Math.max(SIDE_MIN, Math.round(n / SIDE_STEP) * SIDE_STEP)}）。`;
  return null;
}

/** 直接入れた幅・高さ。両方が正しければ [幅, 高さ]、入れていないか誤りがあれば null */
export function customSize(form: SizeFields): [number, number] | null {
  if (!hasCustomSize(form) || sideError(form.width) || sideError(form.height)) return null;
  return [Number(form.width.trim()), Number(form.height.trim())];
}

/** 送る枚数。詳細の数値入力（count）が正しければそれ、空か誤りなら 1〜4 の選択（n） */
export function effectiveCount(form: CountFields): number {
  const c = form.count.trim();
  if (c && INT.test(c) && Number(c) >= 1 && Number(c) <= COUNT_MAX) return Number(c);
  return form.n;
}

/**
 * ジョブの条件（params.size・n）を欄の値にする（?from= で条件を読み込むとき）。
 * プリセットと同じ大きさならそのプリセット、ほかの WxH は直接入力、auto は参考に合わせる。
 */
export function fieldsFromParams(size: unknown, n: unknown): Pick<GenerateFormState, "aspect" | "width" | "height" | "n" | "count"> {
  const count = Math.max(1, Math.min(COUNT_MAX, Number(n) || 1));
  const out = {
    aspect: "ref" as Aspect,
    width: "",
    height: "",
    n: count <= COUNT_CHOICES ? count : 1,
    count: count > COUNT_CHOICES ? String(count) : "",
  };
  const m = typeof size === "string" ? /^(\d+)x(\d+)$/.exec(size) : null;
  if (!m) return out;
  const preset = (Object.entries(ASPECT_SIZES) as Array<[Exclude<Aspect, "ref">, [number, number]]>).find(
    ([, [w, h]]) => w === Number(m[1]) && h === Number(m[2]),
  );
  return preset ? { ...out, aspect: preset[0] } : { ...out, width: m[1], height: m[2] };
}

/**
 * 送るサイズ。幅・高さを直接入れていればその値。参考に合わせるとき: 参考画像があり画素が読めれば計算した値、読めなければ "auto"
 * （Backend が resolve_size で決める）、参考画像が無ければ 1024x1024。
 */
export function resolveSize(
  aspect: Aspect,
  refs: readonly RefDims[],
  custom: [number, number] | null = null,
): { size: string; dims: [number, number] | null } {
  if (custom) return { size: `${custom[0]}x${custom[1]}`, dims: custom };
  if (aspect !== "ref") {
    const [w, h] = ASPECT_SIZES[aspect];
    return { size: `${w}x${h}`, dims: [w, h] };
  }
  if (refs.length === 0) return { size: `${DEFAULT_SIZE[0]}x${DEFAULT_SIZE[1]}`, dims: DEFAULT_SIZE };
  const dims = autoSize(refs[refs.length - 1]);
  return dims ? { size: `${dims[0]}x${dims[1]}`, dims } : { size: "auto", dims: null };
}

/** 縦横比の短い表記（「3:4」）。きれいに割れなければ小数 1 桁 */
export function ratioLabel(width: number | null, height: number | null): string | null {
  if (!width || !height) return null;
  const known: Array<[string, number]> = [
    ["1:1", 1],
    ["4:3", 4 / 3],
    ["3:4", 3 / 4],
    ["16:9", 16 / 9],
    ["9:16", 9 / 16],
    ["3:2", 3 / 2],
    ["2:3", 2 / 3],
  ];
  const r = width / height;
  const hit = known.find(([, v]) => Math.abs(v - r) / v < 0.02);
  return hit ? hit[0] : r >= 1 ? `${r.toFixed(1)}:1` : `1:${(1 / r).toFixed(1)}`;
}

/** VRAM の目安（CFG 1.0 で 3 枚、それより大きい CFG で 2 枚。ui-requirements 5.1 節） */
export function refLimitHint(cfg: number): number {
  return cfg > 1 ? 2 : 3;
}

export type FormErrors = Partial<Record<"prompt" | "seed" | "steps" | "cfg" | "refs" | "width" | "height" | "count", string>>;


/** 送る前にまとめて調べる（ui-requirements 6.2 節。値は消さない）。ステップ数・CFG を変えられないモデルでは見ない（#92） */
export function validateForm(
  form: GenerateFormState,
  refCount: number,
  caps: Pick<ModelCapabilities, "adjustable_sampling"> = QWEN_CAPABILITIES,
): FormErrors {
  const errors: FormErrors = {};
  if (!form.prompt.trim()) errors.prompt = "プロンプトを入れてください。";
  const seed = form.seed.trim();
  if (seed && (!INT.test(seed) || Number(seed) > SEED_MAX)) {
    errors.seed = `0〜${SEED_MAX} の整数を入れてください（空ならランダム）。`;
  }
  const steps = caps.adjustable_sampling ? form.steps.trim() : "";
  if (steps && (!INT.test(steps) || Number(steps) < 1 || Number(steps) > STEPS_MAX)) {
    errors.steps = `1〜${STEPS_MAX} の整数を入れてください。`;
  }
  const cfg = caps.adjustable_sampling ? form.cfg.trim() : "";
  if (cfg && (!NUM.test(cfg) || Number(cfg) < CFG_MIN || Number(cfg) > CFG_MAX)) {
    errors.cfg = `${CFG_MIN.toFixed(1)}〜${CFG_MAX.toFixed(1)} の数を入れてください。`;
  }
  if (hasCustomSize(form)) {
    const w = sideError(form.width);
    const h = sideError(form.height);
    if (w) errors.width = w;
    if (h) errors.height = h;
  }
  const count = form.count.trim();
  if (count && (!INT.test(count) || Number(count) < 1 || Number(count) > COUNT_MAX)) {
    errors.count = `1〜${COUNT_MAX} の整数を入れてください（4 枚までは上の選択でも選べます）。`;
  }
  if (refCount > MAX_REF_IMAGES) errors.refs = `参考画像は ${MAX_REF_IMAGES} 枚までです。`;
  return errors;
}

export type RefFile = { blob: Blob; name: string };

/**
 * multipart の本文（prompt・prompt_ja・size・n・steps・cfg_scale・negative_prompt・seed・ref_images[]）。
 * ステップ数・CFG とネガティブプロンプトは、動いているモデルが使えるときだけ送る（MiniMax-H3-Image は送らない。#92）
 */
export function buildGenerateBody(
  form: GenerateFormState,
  size: string,
  refs: readonly RefFile[],
  caps: Pick<ModelCapabilities, "adjustable_sampling" | "negative_prompt"> = QWEN_CAPABILITIES,
): FormData {
  const fd = new FormData();
  fd.set("prompt", form.prompt.trim());
  if (form.promptJa) fd.set("prompt_ja", form.promptJa);
  fd.set("size", size);
  fd.set("n", String(effectiveCount(form)));
  if (caps.adjustable_sampling && form.steps.trim()) fd.set("steps", form.steps.trim());
  if (caps.adjustable_sampling && form.cfg.trim()) fd.set("cfg_scale", form.cfg.trim());
  if (caps.negative_prompt && form.negative.trim()) fd.set("negative_prompt", form.negative.trim());
  if (form.seed.trim()) fd.set("seed", form.seed.trim());
  for (const r of refs) fd.append("ref_images[]", r.blob, r.name);
  return fd;
}

/** 文字に日本語（ひらがな・カタカナ・漢字）を含むか（qwen_image_core.has_japanese） */
export function hasJapanese(text: string): boolean {
  return /[぀-ヿ㐀-䶿一-鿿]/.test(text);
}
