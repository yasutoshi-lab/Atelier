"use client";

// 結果の拡大（ui-requirements 5.1 節「結果の表示」）。<dialog> で開き、Esc・背景・「閉じる」で閉じる。
// 「編集」「同じ条件でもう 1 枚」「シードを固定してもう 1 枚」「ダウンロード」「ライブラリで開く」。

import { useEffect, useId, useRef, useState } from "react";
import { Button, ButtonLink } from "@/components/ui";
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
  image: ViewerImage | null;
  onClose: () => void;
  /** seed が null なら「同じ条件でもう 1 枚」（シードはランダム） */
  onAgain: (seed: number | null) => void;
  busy?: boolean;
};

export function ImageViewer({ image, onClose, onAgain, busy }: ImageViewerProps) {
  const ref = useRef<HTMLDialogElement>(null);
  const titleId = useId();
  const [copied, setCopied] = useState(false);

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
            <Button variant="ghost" size="sm" className={styles.viewerClose} onClick={onClose}>
              閉じる
            </Button>
          </div>
          {/* eslint-disable-next-line @next/next/no-img-element -- Backend が配る画像（Next の最適化は使わない） */}
          <img
            src={fileUrl(image.id)}
            alt={image.prompt || "生成した画像"}
            width={image.width ?? undefined}
            height={image.height ?? undefined}
            className={styles.viewerImg}
          />
          <div className={styles.viewerActions}>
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
          </div>
        </div>
      ) : null}
    </dialog>
  );
}
