"use client";

// 生成の条件（縦横比・枚数・シード・詳細）。PC は左の列にそのまま、モバイルは条件のシートの中に出す
// （mocks/pc/01・mobile/02）。同じ画面に 2 つ出るので、欄の id は useId で分ける。

import { useId } from "react";
import { cx, describedBy, Field, Segmented, TextInput } from "@/components/ui";
import { useModel } from "@/lib/model";
import type { Aspect, GenerateFormState } from "@/lib/persist";
import { COUNT_CHOICES, COUNT_MAX, effectiveCount, hasCustomSize, SIDE_MAX, SIDE_STEP, type FormErrors } from "./form";
import styles from "./generate.module.css";

const ASPECT_OPTIONS: Array<{ value: Aspect; label: string; full: string; w: number; h: number }> = [
  { value: "ref", label: "参考", full: "参考に合わせる", w: 13, h: 17 },
  { value: "1:1", label: "1:1", full: "1:1", w: 16, h: 16 },
  { value: "4:3", label: "4:3", full: "4:3", w: 19, h: 14 },
  { value: "3:4", label: "3:4", full: "3:4", w: 14, h: 19 },
  { value: "16:9", label: "16:9", full: "16:9", w: 22, h: 12 },
  { value: "9:16", label: "9:16", full: "9:16", w: 12, h: 22 },
];

const COUNT_OPTIONS = [1, 2, 3, 4].map((n) => ({ value: n, label: String(n) }));

export type OptionsProps = {
  form: GenerateFormState;
  onChange: (patch: Partial<GenerateFormState>) => void;
  errors: FormErrors;
  /** 送るサイズ（「896 × 1184」。参考画像の画素が読めなければ null） */
  dims: [number, number] | null;
  defaults: { steps: number; cfg_scale: number };
  /** sheet はモバイルのシート（縦横比を 3 列・ラベルを長く） */
  variant: "panel" | "sheet";
  disabled?: boolean;
};

export function Options({ form, onChange, errors, dims, defaults, variant, disabled }: OptionsProps) {
  const id = useId();
  const sheet = variant === "sheet";
  const cfgValue = form.cfg.trim() ? Number(form.cfg) : defaults.cfg_scale;
  const negativeIneffective = Number.isFinite(cfgValue) && cfgValue <= 1;
  // ステップ数・CFG を変えられないモデル（MiniMax-H3-Image）では、欄を出さずに固定の値だけ見せる（#92）
  const { caps } = useModel();
  const summary = (
    caps.adjustable_sampling
      ? [
          `steps ${form.steps.trim() || defaults.steps}`,
          `cfg ${form.cfg.trim() || defaults.cfg_scale.toFixed(1)}`,
          sheet || !caps.negative_prompt ? null : `negative ${form.negative.trim() ? "あり" : "なし"}`,
        ]
      : [`steps ${defaults.steps}（固定）`]
  )
    .filter(Boolean)
    .join(" · ");
  const custom = hasCustomSize(form);
  const counting = !!form.count.trim();
  const detailsOpen = !!(errors.steps || errors.cfg || errors.width || errors.height || errors.count || custom || counting);

  return (
    <fieldset className={styles.options} disabled={disabled}>
      <legend className="visually-hidden">生成の条件</legend>
      <div>
        <div className={styles.labelRow}>
          <span id={`${id}-ar`}>縦横比</span>
          <span className="muted mono">
            {dims ? `${dims[0]} × ${dims[1]}` : "参考画像から決めます"}
            {custom ? " · 直接入力" : ""}
          </span>
        </div>
        <div role="group" aria-labelledby={`${id}-ar`} className={cx(styles.aspects, sheet && styles.aspectsSheet)}>
          {ASPECT_OPTIONS.map((o) => (
            <button
              key={o.value}
              type="button"
              className={styles.aspect}
              aria-pressed={!custom && form.aspect === o.value}
              // 見えている文字を名前に含める（WCAG 2.5.3）。シートは「参考に合わせる」と書いてあるのでそのまま
              aria-label={sheet ? undefined : o.value === "ref" ? "参考画像に合わせる" : o.full}
              // プリセットを選んだら、直接入れた幅・高さは外す
              onClick={() => onChange({ aspect: o.value, width: "", height: "" })}
            >
              <span
                className={cx(styles.frame, o.value === "ref" && styles.frameDashed)}
                style={{ width: o.w, height: o.h }}
                aria-hidden="true"
              />
              {sheet ? o.full : o.label}
            </button>
          ))}
        </div>
      </div>

      <div className={cx(!sheet && styles.twoCols, sheet && styles.stack)}>
        <div>
          <div className={styles.labelRow}>
            <span id={`${id}-n`}>枚数</span>
          </div>
          {/* 5 枚以上を詳細で入れているときは、どれも選んでいない形にする */}
          <Segmented
            labelledBy={`${id}-n`}
            options={COUNT_OPTIONS}
            value={counting ? 0 : form.n}
            onChange={(n) => onChange({ n, count: "" })}
          />
        </div>
        <Field id={`${id}-seed`} label="シード" error={errors.seed}>
          <TextInput
            id={`${id}-seed`}
            mono
            inputMode="numeric"
            placeholder="ランダム"
            autoComplete="off"
            value={form.seed}
            invalid={!!errors.seed}
            aria-describedby={describedBy(`${id}-seed`, { error: errors.seed })}
            onChange={(e) => onChange({ seed: e.currentTarget.value })}
          />
        </Field>
      </div>

      <details className={styles.details} open={detailsOpen || undefined}>
        <summary className={styles.summary}>
          詳細<span className="muted mono">{summary}</span>
        </summary>
        <div className={styles.detailsBody}>
          <div className={styles.twoCols}>
            <Field id={`${id}-width`} label="幅" hint={`${SIDE_STEP} の倍数 · ${SIDE_MAX} まで`} error={errors.width}>
              <TextInput
                id={`${id}-width`}
                mono
                inputMode="numeric"
                autoComplete="off"
                placeholder={dims ? String(dims[0]) : "自動"}
                value={form.width}
                invalid={!!errors.width}
                aria-describedby={describedBy(`${id}-width`, { hint: true, error: errors.width })}
                onChange={(e) => onChange({ width: e.currentTarget.value })}
              />
            </Field>
            <Field id={`${id}-height`} label="高さ" hint="入れると縦横比の選択より優先" error={errors.height}>
              <TextInput
                id={`${id}-height`}
                mono
                inputMode="numeric"
                autoComplete="off"
                placeholder={dims ? String(dims[1]) : "自動"}
                value={form.height}
                invalid={!!errors.height}
                aria-describedby={describedBy(`${id}-height`, { hint: true, error: errors.height })}
                onChange={(e) => onChange({ height: e.currentTarget.value })}
              />
            </Field>
          </div>
          <Field
            id={`${id}-count`}
            label="枚数（5 枚以上）"
            hint={`${COUNT_CHOICES + 1}〜${COUNT_MAX}。入れると上の枚数の選択より優先`}
            error={errors.count}
          >
            <TextInput
              id={`${id}-count`}
              mono
              inputMode="numeric"
              autoComplete="off"
              placeholder={String(effectiveCount(form))}
              value={form.count}
              invalid={!!errors.count}
              aria-describedby={describedBy(`${id}-count`, { hint: true, error: errors.count })}
              onChange={(e) => onChange({ count: e.currentTarget.value })}
            />
          </Field>
          {caps.adjustable_sampling ? (
          <div className={styles.twoCols}>
            <Field id={`${id}-steps`} label="ステップ数" error={errors.steps}>
              <TextInput
                id={`${id}-steps`}
                mono
                inputMode="numeric"
                placeholder={String(defaults.steps)}
                value={form.steps}
                invalid={!!errors.steps}
                aria-describedby={describedBy(`${id}-steps`, { error: errors.steps })}
                onChange={(e) => onChange({ steps: e.currentTarget.value })}
              />
            </Field>
            <Field id={`${id}-cfg`} label="CFG" error={errors.cfg}>
              <TextInput
                id={`${id}-cfg`}
                mono
                inputMode="decimal"
                placeholder={defaults.cfg_scale.toFixed(1)}
                value={form.cfg}
                invalid={!!errors.cfg}
                aria-describedby={describedBy(`${id}-cfg`, { error: errors.cfg })}
                onChange={(e) => onChange({ cfg: e.currentTarget.value })}
              />
            </Field>
          </div>
          ) : (
            <p className={cx("muted", styles.hint)}>
              {caps.name} は {defaults.steps} ステップ・CFG なしで固定です（ステップ数・CFG・ネガティブプロンプトは使えません）
            </p>
          )}
          {caps.negative_prompt ? (
          <Field
            id={`${id}-neg`}
            label="ネガティブプロンプト"
            aside={negativeIneffective ? <span className={styles.warnText}>CFG 1.0 では効きません</span> : null}
          >
            <TextInput
              id={`${id}-neg`}
              placeholder="任意"
              value={form.negative}
              onChange={(e) => onChange({ negative: e.currentTarget.value })}
            />
          </Field>
          ) : null}
        </div>
      </details>
    </fieldset>
  );
}

/** モバイルの「条件」の行に出す要約（「3:4 · 2 枚 · seed ランダム」） */
export function optionsSummary(form: GenerateFormState): string {
  const ar = hasCustomSize(form) ? `${form.width.trim() || "?"}×${form.height.trim() || "?"}` : form.aspect === "ref" ? "参考" : form.aspect;
  return `${ar} · ${effectiveCount(form)} 枚 · seed ${form.seed.trim() || "ランダム"}`;
}
