// 画像のアップロード（POST /api/images/upload、multipart の images[]、1〜4 枚）。
// 編集の元画像と、説明の画像に使う。返るのは images（同じ内容なら前と同じ id）。

import { api } from "@/lib/api";
import type { ImageOut, UploadResult } from "@/lib/types";

export const MAX_UPLOAD = 4;

export function isImageFile(f: File | Blob): boolean {
  return f.type.startsWith("image/") || /\.(heic|heif)$/i.test((f as File).name ?? "");
}

export async function uploadImages(files: readonly (File | Blob)[]): Promise<ImageOut[]> {
  const fd = new FormData();
  for (const f of files.slice(0, MAX_UPLOAD)) fd.append("images[]", f, (f as File).name || "image.png");
  const res = await api<UploadResult>("/api/images/upload", { method: "POST", body: fd });
  return res.images ?? [];
}
