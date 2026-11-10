// 生成の条件の検証と、POST /api/jobs/generate の本文の組み立て（設計 7 節）。
// 画面の部品から切り離して、単体テストで確かめる。

import type { Aspect, GenerateFormState } from "@/lib/persist";

export const MAX_REF_IMAGES = 4;
export const SEED_MAX = 2 ** 31 - 1;
export const STEPS_MAX = 100;
export const CFG_MIN = 1;
export const CFG_MAX = 20;
/** 参考画像に合わせるときの面積（qwen_image_core.AUTO_AREA） */
export const AUTO_AREA = 1024 * 1024;
export const DEFAULT_SIZE: [number, number] = [1024, 1024];

/** 縦横比のプリセット（scripts/webui.py の SIZE_PRESETS と同じ値） */
export const ASPECT_SIZES: Record<Exclude<Aspect, "ref">, [number, number]> = {
  "1:1": [1024, 1024],
  "4:3": [1152, 896],
  "3:4": [896, 1152],
  "16:9": [1344, 768],
  "9:16": [768, 1344],
};

export type RefDims = { width: number | null; height: number | null };

/** 最後の参考画像の縦横比で面積を約 1024×1024 にし、32 の倍数に丸める（qwen_image_core.auto_size）。 */
export function autoSize(last: RefDims | undefined): [number, number] | null {
  if (!last?.width || !last?.height) return null;
  const ratio = last.width / last.height;
  const width = Math.sqrt(AUTO_AREA * ratio);
  return [Math.max(32, Math.round(width / 32) * 32), Math.max(32, Math.round(width / ratio / 32) * 32)];
}

/**
 * 送るサイズ。参考に合わせるとき: 参考画像があり画素が読めれば計算した値、読めなければ "auto"
 * （Backend が resolve_size で決める）、参考画像が無ければ 1024x1024。
 */
export function resolveSize(aspect: Aspect, refs: readonly RefDims[]): { size: string; dims: [number, number] | null } {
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

export type FormErrors = Partial<Record<"prompt" | "seed" | "steps" | "cfg" | "refs", string>>;

const INT = /^\d+$/;
const NUM = /^\d+(\.\d+)?$/;

/** 送る前にまとめて調べる（ui-requirements 6.2 節。値は消さない）。 */
export function validateForm(form: GenerateFormState, refCount: number): FormErrors {
  const errors: FormErrors = {};
  if (!form.prompt.trim()) errors.prompt = "プロンプトを入れてください。";
  const seed = form.seed.trim();
  if (seed && (!INT.test(seed) || Number(seed) > SEED_MAX)) {
    errors.seed = `0〜${SEED_MAX} の整数を入れてください（空ならランダム）。`;
  }
  const steps = form.steps.trim();
  if (steps && (!INT.test(steps) || Number(steps) < 1 || Number(steps) > STEPS_MAX)) {
    errors.steps = `1〜${STEPS_MAX} の整数を入れてください。`;
  }
  const cfg = form.cfg.trim();
  if (cfg && (!NUM.test(cfg) || Number(cfg) < CFG_MIN || Number(cfg) > CFG_MAX)) {
    errors.cfg = `${CFG_MIN.toFixed(1)}〜${CFG_MAX.toFixed(1)} の数を入れてください。`;
  }
  if (refCount > MAX_REF_IMAGES) errors.refs = `参考画像は ${MAX_REF_IMAGES} 枚までです。`;
  return errors;
}

export type RefFile = { blob: Blob; name: string };

/** multipart の本文（prompt・prompt_ja・size・n・steps・cfg_scale・negative_prompt・seed・ref_images[]）。 */
export function buildGenerateBody(form: GenerateFormState, size: string, refs: readonly RefFile[]): FormData {
  const fd = new FormData();
  fd.set("prompt", form.prompt.trim());
  if (form.promptJa) fd.set("prompt_ja", form.promptJa);
  fd.set("size", size);
  fd.set("n", String(form.n));
  if (form.steps.trim()) fd.set("steps", form.steps.trim());
  if (form.cfg.trim()) fd.set("cfg_scale", form.cfg.trim());
  if (form.negative.trim()) fd.set("negative_prompt", form.negative.trim());
  if (form.seed.trim()) fd.set("seed", form.seed.trim());
  for (const r of refs) fd.append("ref_images[]", r.blob, r.name);
  return fd;
}

/** 文字に日本語（ひらがな・カタカナ・漢字）を含むか（qwen_image_core.has_japanese） */
export function hasJapanese(text: string): boolean {
  return /[぀-ヿ㐀-䶿一-鿿]/.test(text);
}
