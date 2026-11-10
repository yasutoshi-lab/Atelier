"use client";

// 画像を画面いっぱいに出す（#72）。生成の結果・参考画像・編集の元画像と結果・ライブラリで使う。
// 端末の Fullscreen API は使わず、画面いっぱいの <dialog> を重ねる（iOS の Safari は要素の全画面に対応しないため）。
// 前後の画像へは、画像の左右の「‹ ›」（StepSides）・←→ キー・左右のスワイプで移る。
// 閉じるのは Esc・「閉じる」・画像の外のタップ。閉じるとフォーカスは開く前の場所へ戻る（<dialog> の働き）。

import { useEffect, useRef } from "react";
import { StepCount, StepSides, stepKeys, useSwipe } from "./StepNav";
import styles from "./media.module.css";

export type FullscreenImage = {
  src: string;
  alt: string;
  /** 上に出す名前（「結果 01」「参考画像 2」など）。無ければ alt */
  label?: string;
};

export function Fullscreen({
  images,
  index,
  onIndex,
  onClose,
}: {
  /** 前後へ移る範囲 */
  images: FullscreenImage[];
  /** 開いている画像の位置。null なら閉じる */
  index: number | null;
  onIndex: (index: number) => void;
  onClose: () => void;
}) {
  const ref = useRef<HTMLDialogElement>(null);
  const image = index != null ? (images[index] ?? null) : null;
  const step = (delta: -1 | 1) => {
    if (index == null) return;
    const next = index + delta;
    if (next >= 0 && next < images.length) onIndex(next);
  };
  const swipe = useSwipe(step);

  useEffect(() => {
    const el = ref.current;
    if (!el) return;
    if (image && !el.open) el.showModal?.();
    if (!image && el.open) el.close?.();
  }, [image]);

  return (
    <dialog
      ref={ref}
      className={styles.fullscreen}
      aria-label={image ? `${image.label ?? image.alt}（全画面）` : "全画面"}
      data-testid="fullscreen"
      onCancel={(e) => {
        e.preventDefault();
        e.stopPropagation();
        onClose();
      }}
      // React は入れ子の <dialog> の close・cancel を外側の <dialog> にも伝えるので止める
      // （止めないと、拡大表示の中から開いた全画面を閉じたときに拡大表示まで閉じる）
      onClose={(e) => e.stopPropagation()}
      onKeyDown={(e) => {
        // 拡大表示（<dialog>）の中から開いたときに、外側の ←→ まで動かさない
        e.stopPropagation();
        stepKeys(step)(e);
      }}
      onClick={(e) => {
        e.stopPropagation();
        // 画像とボタンの外（背景・余白）を押したら閉じる
        const t = e.target as HTMLElement;
        if (!t.closest("img, button")) onClose();
      }}
    >
      {image ? (
        <div className={styles.fullscreenBody}>
          <div className={styles.fullscreenHead}>
            <span className={styles.fullscreenTitle}>{image.label ?? image.alt}</span>
            <StepCount index={index ?? 0} total={images.length} />
            <button type="button" className={styles.fullscreenClose} onClick={onClose}>
              閉じる
            </button>
          </div>
          <StepSides index={index ?? 0} total={images.length} onStep={step} className={styles.fullscreenStage}>
            {/* eslint-disable-next-line @next/next/no-img-element -- Backend が配る画像・object URL */}
            <img src={image.src} alt={image.alt} className={styles.fullscreenImg} draggable={false} {...swipe} />
          </StepSides>
        </div>
      ) : null}
    </dialog>
  );
}

/** 「全画面で見る」の小さなボタン（画像の右下などに重ねる）。 */
export function FullscreenButton({
  onClick,
  label = "全画面で見る",
  className,
}: {
  onClick: () => void;
  label?: string;
  className?: string;
}) {
  return (
    <button
      type="button"
      className={className ?? styles.fullscreenButton}
      aria-label={label}
      title={label}
      data-fullscreen
      onClick={(e) => {
        e.stopPropagation();
        onClick();
      }}
    >
      <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" aria-hidden="true">
        <path d="M4 9V4h5M20 9V4h-5M4 15v5h5M20 15v5h-5" />
      </svg>
    </button>
  );
}
