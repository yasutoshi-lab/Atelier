// 画像の短い名前（編集・説明・ライブラリで共用）。

import type { ImageOut } from "@/lib/types";

const KIND_LABEL: Record<string, string> = {
  generated: "生成",
  edited: "編集",
  uploaded: "アップロード",
  mark: "印",
  video: "動画",
};
const STAMP = new Intl.DateTimeFormat("ja-JP", { month: "2-digit", day: "2-digit", hour: "2-digit", minute: "2-digit" });

/** 「生成 · 11/09 14:02」 */
export function imageTitle(img: Pick<ImageOut, "kind" | "created_at">): string {
  const kind = KIND_LABEL[img.kind] ?? img.kind;
  if (!img.created_at) return kind;
  const d = new Date(img.created_at);
  return Number.isNaN(d.getTime()) ? kind : `${kind} · ${STAMP.format(d)}`;
}
