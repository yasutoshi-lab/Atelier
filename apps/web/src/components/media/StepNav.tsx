"use client";

// 拡大表示・詳細で、前後の画像へ移る「‹ 2 / 5 ›」と、←→ キー・左右のスワイプ。
// 生成の結果の拡大（ImageViewer）と、モバイルのライブラリの詳細（MobileDetail）が使う。

import { useRef } from "react";
import styles from "./media.module.css";

/** -1 で前、+1 で次へ。 */
export type Step = (delta: -1 | 1) => void;

export function StepNav({ index, total, onStep }: { index: number; total: number; onStep: Step }) {
  if (total < 2) return null;
  return (
    <div className={styles.stepNav} role="group" aria-label="画像の切り替え">
      <button type="button" className={styles.stepButton} aria-label="前の画像" disabled={index <= 0} onClick={() => onStep(-1)}>
        <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" aria-hidden="true">
          <path d="M15 6l-6 6 6 6" />
        </svg>
      </button>
      <span className={styles.stepCount} aria-live="polite">
        {index + 1} / {total}
      </span>
      <button
        type="button"
        className={styles.stepButton}
        aria-label="次の画像"
        disabled={index >= total - 1}
        onClick={() => onStep(1)}
      >
        <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" aria-hidden="true">
          <path d="M9 6l6 6-6 6" />
        </svg>
      </button>
    </div>
  );
}

/** ←→ キー（入力欄の中は除く）。<dialog> の onKeyDown に渡す。 */
export function stepKeys(onStep: Step) {
  return (e: React.KeyboardEvent) => {
    if (e.key !== "ArrowLeft" && e.key !== "ArrowRight") return;
    const t = e.target as HTMLElement | null;
    if (t?.closest("input, textarea, select, [contenteditable]")) return;
    e.preventDefault();
    onStep(e.key === "ArrowRight" ? 1 : -1);
  };
}

/** 左右のスワイプ（横に 50 px 以上、縦より横に大きく動かしたとき）。画像の要素に広げて渡す。 */
export function useSwipe(onStep: Step) {
  const start = useRef<{ x: number; y: number } | null>(null);
  return {
    onPointerDown: (e: React.PointerEvent) => {
      if (e.pointerType === "mouse") return;
      start.current = { x: e.clientX, y: e.clientY };
    },
    onPointerUp: (e: React.PointerEvent) => {
      const s = start.current;
      start.current = null;
      if (!s) return;
      const dx = e.clientX - s.x;
      const dy = e.clientY - s.y;
      if (Math.abs(dx) < 50 || Math.abs(dx) < Math.abs(dy) * 1.5) return;
      onStep(dx < 0 ? 1 : -1);
    },
    onPointerCancel: () => {
      start.current = null;
    },
  };
}
