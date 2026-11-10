"use client";

import { useState } from "react";
import { cx } from "./cx";
import styles from "./Avatar.module.css";

export type AvatarProps = {
  /** 表示名（頭文字を出す） */
  name: string;
  /** GitHub のアバターの URL。あれば画像を出す */
  src?: string | null;
  size?: number;
  className?: string;
};

/** 頭文字か画像の丸。読み上げは呼び出し側（ボタンの aria-label など）で付ける。 */
export function Avatar({ name, src, size = 32, className }: AvatarProps) {
  // 画像が読めない（github.com に届かない LAN など）ときは頭文字に戻す
  const [failedSrc, setFailedSrc] = useState<string | null>(null);
  const initial = Array.from(name.trim())[0]?.toUpperCase() ?? "?";
  const style = { width: size, height: size, fontSize: Math.round(size * 0.38) };
  if (src && src !== failedSrc) {
    // Backend・GitHub の画像をそのまま出す（Next.js の Image Optimization は使わない。設計 4.2）
    return (
      // eslint-disable-next-line @next/next/no-img-element
      <img
        src={src}
        alt=""
        width={size}
        height={size}
        className={cx(styles.avatar, className)}
        style={style}
        onError={() => setFailedSrc(src)}
      />
    );
  }
  return (
    <span className={cx(styles.avatar, className)} style={style} aria-hidden="true">
      {initial}
    </span>
  );
}
