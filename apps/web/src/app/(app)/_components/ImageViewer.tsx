"use client";

// 結果の拡大（ui-requirements 5.1 節「結果の表示」）。<dialog> で開き、Esc・背景・「閉じる」で閉じる。
// 同じ一覧（ジョブの結果・この画面の結果）の前後の画像へは、画像の左右の「‹ ›」・←→ キー・左右のスワイプで移る。
// 「全画面」（画像のダブルクリックでも）「編集」「同じ条件でもう 1 枚」「シードを固定してもう 1 枚」「ダウンロード」「ライブラリで開く」「削除」（#70）。

import { useEffect, useId, useRef, useState } from "react";
import { ConfirmDelete } from "@/components/media/ConfirmDelete";
import { Fullscreen } from "@/components/media/Fullscreen";
import { StepCount, StepSides, stepKeys, useSwipe } from "@/components/media/StepNav";
import { Button, ButtonLink, Notice } from "@/components/ui";
import { describeError } from "@/lib/errors";
import { fileUrl } from "@/lib/jobs";
import styles from "./generate.module.css";

export type ViewerImage = {
  id: string;
  seed: number | null;
  width: number | null;
  height: number | null;
  prompt: string;
  /** 「01」など、結果の中の番号 */
  label?: string;
};

export type ImageViewerProps = {
  /** 開いている画像が入っている一覧（前後へ移る範囲） */
  images: ViewerImage[];
  /** 開いている画像の位置。null なら閉じる */
  index: number | null;
  onIndex: (index: number) => void;
  onClose: () => void;
  /** seed が null なら「同じ条件でもう 1 枚」（シードはランダム） */
  onAgain: (seed: number | null) => void;
  /** 「削除」。実体のファイルも消す。失敗したら例外を投げる（拡大表示に出す） */
  onDelete?: (image: ViewerImage) => Promise<void>;
  busy?: boolean;
};

export function ImageViewer({ images, index, onIndex, onClose, onAgain, onDelete, busy }: ImageViewerProps) {
  const ref = useRef<HTMLDialogElement>(null);
  const titleId = useId();
  const [copied, setCopied] = useState(false);
  // 全画面で見ているか。前後へ移るのは拡大と同じ index（閉じると、最後に見た画像の拡大に戻る）
  const [full, setFull] = useState(false);
  const [confirm, setConfirm] = useState(false);
  const [removing, setRemoving] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function remove() {
    if (!image || !onDelete) return;
    setRemoving(true);
    setError(null);
    try {
      await onDelete(image);
    } catch (e) {
      setError(describeError(e));
    } finally {
      setRemoving(false);
      setConfirm(false);
    }
  }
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

  async function copySeed(seed: number) {
    try {
      await navigator.clipboard.writeText(String(seed));
      setCopied(true);
      setTimeout(() => setCopied(false), 2000);
    } catch {
      // クリップボードが使えない（http の IP 指定など）。シードは画面に出ているので黙る
    }
  }

  return (
    <dialog
      ref={ref}
      className={styles.viewer}
      aria-labelledby={titleId}
      onClose={onClose}
      onKeyDown={stepKeys(step)}
      onClick={(e) => {
        if (e.target === e.currentTarget) onClose();
      }}
    >
      {image ? (
        <div className={styles.viewerBody}>
          <div className={styles.viewerHead}>
            <h2 id={titleId} className={styles.viewerTitle}>
              結果{image.label ? ` ${image.label}` : ""}
            </h2>
            {image.seed != null ? (
              <span className={styles.viewerSeed}>
                <span className="muted">seed</span>
                <span className="mono">{image.seed}</span>
                <Button variant="ghost" size="sm" onClick={() => copySeed(image.seed!)}>
                  {copied ? "コピーしました" : "コピー"}
                </Button>
              </span>
            ) : null}
            <span className={styles.viewerClose}>
              <StepCount index={index ?? 0} total={images.length} />
            </span>
            <Button variant="ghost" size="sm" onClick={onClose}>
              閉じる
            </Button>
          </div>
          <StepSides index={index ?? 0} total={images.length} onStep={step}>
            {/* eslint-disable-next-line @next/next/no-img-element -- Backend が配る画像（Next の最適化は使わない） */}
            <img
              src={fileUrl(image.id)}
              alt={image.prompt || "生成した画像"}
              width={image.width ?? undefined}
              height={image.height ?? undefined}
              className={styles.viewerImg}
              draggable={false}
              onDoubleClick={() => setFull(true)}
              {...swipe}
            />
          </StepSides>
          <div className={styles.viewerActions}>
            <Button size="sm" variant="ghost" onClick={() => setFull(true)}>
              全画面
            </Button>
            <ButtonLink href={`/edit?image=${encodeURIComponent(image.id)}`} size="sm">
              編集
            </ButtonLink>
            <Button size="sm" disabled={busy} onClick={() => onAgain(null)}>
              同じ条件でもう 1 枚
            </Button>
            {image.seed != null ? (
              <Button size="sm" disabled={busy} onClick={() => onAgain(image.seed)}>
                シードを固定してもう 1 枚
              </Button>
            ) : null}
            <a className={styles.viewerLink} href={`${fileUrl(image.id)}?download=1`} download>
              ダウンロード
            </a>
            <ButtonLink href={`/library?image=${encodeURIComponent(image.id)}`} size="sm" variant="ghost">
              ライブラリで開く
            </ButtonLink>
            {onDelete ? (
              <Button size="sm" variant="danger" disabled={removing} onClick={() => setConfirm(true)}>
                削除
              </Button>
            ) : null}
          </div>
          {error ? <Notice tone="err">{error}</Notice> : null}
          <ConfirmDelete
            open={confirm}
            title="この画像を削除しますか"
            busy={removing}
            onCancel={() => setConfirm(false)}
            onConfirm={() => void remove()}
          >
            <p>画像のファイルと説明文も消え、元に戻せません。同じリクエストのほかの画像は残ります。</p>
          </ConfirmDelete>
        </div>
      ) : null}
      <Fullscreen
        images={images.map((im) => ({
          src: fileUrl(im.id),
          alt: im.prompt || "生成した画像",
          label: `結果${im.label ? ` ${im.label}` : ""}`,
        }))}
        index={full && image ? index : null}
        onIndex={onIndex}
        onClose={() => setFull(false)}
      />
    </dialog>
  );
}
