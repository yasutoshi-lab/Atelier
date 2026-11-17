"use client";

// 参考画像（最大 4 枚。mocks/pc/01 の「参考画像」、mobile/01 の 1 行）。
// - 追加: ファイル選択（モバイルはカメラと写真）・ドラッグ＆ドロップ・貼り付け（貼り付けは画面全体で受ける）
// - 並べ替え: 押したまま動かす（マウスは押してすぐ、タッチは長押し 0.35 秒）。キーボードは ← →
// - 番号と、プロンプトでの呼び方（Qwen-Image-2.1 は the first image、MiniMax-H3-Image は <Picture 1>。#92）を添える。
//   最後の 1 枚が縦横比を決める

import { useId, useRef, useState } from "react";
import { Fullscreen, FullscreenButton } from "@/components/media/Fullscreen";
import { cx } from "@/components/ui";
import { refName, useModel } from "@/lib/model";
import { MAX_REF_IMAGES, ratioLabel } from "./form";
import styles from "./generate.module.css";
import type { RefImage } from "./useRefImages";

const LONG_PRESS_MS = 350;

export type RefImagesProps = {
  items: RefImage[];
  onAdd: (files: File[]) => void;
  onRemove: (id: string) => void;
  onMove: (from: number, to: number) => void;
  /** compact はモバイルの 1 行（40px の四角） */
  compact?: boolean;
  disabled?: boolean;
  /** 見出しの id（compact のとき、行のラベルに使う） */
  labelledBy?: string;
};

export function RefImages({ items, onAdd, onRemove, onMove, compact, disabled, labelledBy }: RefImagesProps) {
  const inputId = useId();
  const rootRef = useRef<HTMLDivElement>(null);
  const [dragging, setDragging] = useState<number | null>(null);
  // 全画面で見ている参考画像（ダブルクリック・Enter・右下のボタンで開く。#72）
  const [viewing, setViewing] = useState<number | null>(null);
  const [over, setOver] = useState<number | null>(null);
  const [dropActive, setDropActive] = useState(false);
  const press = useRef<{ index: number; timer: ReturnType<typeof setTimeout> | null; active: boolean; pointerId: number } | null>(null);
  const [live, setLive] = useState("");
  const { caps } = useModel();

  function indexAt(x: number, y: number): number | null {
    const el = document.elementFromPoint(x, y)?.closest<HTMLElement>("[data-ref-index]");
    return el && rootRef.current?.contains(el) ? Number(el.dataset.refIndex) : null;
  }

  function onPointerDown(e: React.PointerEvent<HTMLElement>, index: number) {
    if (disabled || (e.pointerType === "mouse" && e.button !== 0)) return;
    if ((e.target as HTMLElement).closest("button[data-remove], button[data-fullscreen]")) return;
    const state = { index, timer: null as ReturnType<typeof setTimeout> | null, active: false, pointerId: e.pointerId };
    const activate = () => {
      state.active = true;
      setDragging(index);
      setOver(index);
    };
    if (e.pointerType === "mouse") activate();
    else state.timer = setTimeout(activate, LONG_PRESS_MS);
    press.current = state;
    e.currentTarget.setPointerCapture?.(e.pointerId);
  }

  function onPointerMove(e: React.PointerEvent<HTMLElement>) {
    const p = press.current;
    if (!p || p.pointerId !== e.pointerId) return;
    if (!p.active) return;
    e.preventDefault();
    const i = indexAt(e.clientX, e.clientY);
    if (i != null) setOver(i);
  }

  // 指で軽く触れて離した（長押しの並べ替えにならなかった）ら、全画面で見る（#72。モバイルの小さな四角にはボタンを置けない）。
  // 開くのは続く click のとき。pointerup で開くと、その click が開いたばかりの全画面の背景に当たって閉じてしまう
  const tapped = useRef<number | null>(null);
  function onPointerUp(e: React.PointerEvent<HTMLElement>) {
    const p = press.current;
    tapped.current = p && p.pointerId === e.pointerId && !p.active && e.pointerType !== "mouse" ? p.index : null;
    endPress(e);
  }

  function onClick(index: number) {
    if (tapped.current !== index) return;
    tapped.current = null;
    setViewing(index);
  }

  function endPress(e: React.PointerEvent<HTMLElement>) {
    const p = press.current;
    if (!p || p.pointerId !== e.pointerId) return;
    if (p.timer) clearTimeout(p.timer);
    if (p.active) {
      const to = indexAt(e.clientX, e.clientY) ?? over;
      if (to != null && to !== p.index) {
        onMove(p.index, to);
        setLive(`${p.index + 1} 番目の画像を ${to + 1} 番目へ移しました`);
      }
    }
    press.current = null;
    setDragging(null);
    setOver(null);
  }

  function onKeyDown(e: React.KeyboardEvent<HTMLElement>, index: number) {
    if (e.key === "Enter") {
      // 全画面で見る（#72）
      e.preventDefault();
      setViewing(index);
      return;
    }
    if (disabled) return;
    let to: number | null = null;
    if (e.key === "ArrowLeft") to = index - 1;
    if (e.key === "ArrowRight") to = index + 1;
    if (e.key === "Delete" || e.key === "Backspace") {
      e.preventDefault();
      onRemove(items[index].id);
      setLive(`${index + 1} 番目の画像を外しました`);
      return;
    }
    if (to == null || to < 0 || to >= items.length) return;
    e.preventDefault();
    onMove(index, to);
    setLive(`${index + 1} 番目の画像を ${to + 1} 番目へ移しました`);
    // 動かした画像にフォーカスを付けたままにする
    requestAnimationFrame(() => {
      rootRef.current?.querySelector<HTMLElement>(`[data-ref-index="${to}"]`)?.focus();
    });
  }

  function onFiles(list: FileList | null) {
    if (!list || list.length === 0) return;
    onAdd(Array.from(list));
  }

  const full = items.length >= MAX_REF_IMAGES;
  const slots = compact ? 0 : Math.max(0, MAX_REF_IMAGES - items.length - 1);

  return (
    <div
      ref={rootRef}
      className={cx(compact ? styles.refRow : styles.refGrid, dropActive && styles.refDrop)}
      role="group"
      aria-labelledby={labelledBy}
      onDragOver={(e) => {
        if (disabled || !e.dataTransfer.types.includes("Files")) return;
        e.preventDefault();
        setDropActive(true);
      }}
      onDragLeave={() => setDropActive(false)}
      onDrop={(e) => {
        if (disabled) return;
        e.preventDefault();
        setDropActive(false);
        onFiles(e.dataTransfer.files);
      }}
    >
      {items.map((item, i) => {
        const last = i === items.length - 1;
        const ratio = last ? ratioLabel(item.width, item.height) : null;
        return (
          <div
            key={item.id}
            data-ref-index={i}
            tabIndex={0}
            role="img"
            aria-label={`参考画像 ${i + 1}（プロンプトでは ${refName(i, caps.ref_style)}）${last ? "、縦横比を決める" : ""}`}
            aria-roledescription="並べ替えできる画像"
            aria-describedby={`${inputId}-howto`}
            className={cx(
              styles.refItem,
              compact && styles.refItemCompact,
              last && styles.refItemLast,
              dragging === i && styles.refDragging,
              dragging != null && over === i && dragging !== i && styles.refOver,
            )}
            onPointerDown={(e) => onPointerDown(e, i)}
            onPointerMove={onPointerMove}
            onPointerUp={onPointerUp}
            onPointerCancel={endPress}
            onKeyDown={(e) => onKeyDown(e, i)}
            onClick={() => onClick(i)}
            onDoubleClick={() => setViewing(i)}
            onContextMenu={(e) => e.preventDefault()}
          >
            {/* eslint-disable-next-line @next/next/no-img-element -- object URL（Next の画像最適化は使わない） */}
            <img src={item.url} alt="" draggable={false} className={styles.refImg} />
            {compact ? null : (
              <>
                <span className={cx("mono", styles.refNum)} title={refName(i, caps.ref_style)}>
                  {String(i + 1).padStart(2, "0")}
                </span>
                {ratio ? <span className={cx("mono", styles.refRatio)}>{ratio}</span> : null}
              </>
            )}
            {compact ? null : <FullscreenButton onClick={() => setViewing(i)} label={`参考画像 ${i + 1} を全画面で見る`} className={styles.refFull} />}
            <button
              type="button"
              data-remove
              className={styles.refRemove}
              aria-label={`参考画像 ${i + 1} を外す`}
              onClick={() => onRemove(item.id)}
              disabled={disabled}
            >
              <svg width="10" height="10" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.5" aria-hidden="true">
                <path d="M6 6l12 12M18 6L6 18" />
              </svg>
            </button>
          </div>
        );
      })}
      {full ? null : (
        <>
          <label
            htmlFor={inputId}
            className={cx(styles.refAdd, compact && styles.refItemCompact, disabled && styles.refAddDisabled)}
          >
            <svg width={compact ? 16 : 18} height={compact ? 16 : 18} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.5" aria-hidden="true">
              <path d="M12 5v14M5 12h14" />
            </svg>
            <span className="visually-hidden">参考画像を追加（カメラ・写真・ファイル）</span>
          </label>
          <input
            id={inputId}
            type="file"
            accept="image/*,.heic,.heif"
            multiple
            disabled={disabled}
            className="visually-hidden"
            onChange={(e) => {
              onFiles(e.currentTarget.files);
              e.currentTarget.value = "";
            }}
          />
        </>
      )}
      {Array.from({ length: slots }, (_, i) => (
        <div key={`slot-${i}`} className={styles.refSlot} aria-hidden="true" />
      ))}
      <span id={`${inputId}-howto`} className="visually-hidden">
        ← → で順番を変え、Delete で外し、Enter で全画面で見ます。押したまま動かしても並べ替えられます。
      </span>
      <span className="visually-hidden" role="status">
        {live}
      </span>
      <Fullscreen
        images={items.map((item, i) => ({ src: item.url, alt: `参考画像 ${i + 1}` }))}
        index={viewing != null && viewing < items.length ? viewing : null}
        onIndex={setViewing}
        onClose={() => setViewing(null)}
      />
    </div>
  );
}
