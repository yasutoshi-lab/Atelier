"use client";

// 参考画像の一覧（最大 4 枚）。実体は IndexedDB（lib/persist.ts）に置き、並び（id の列）は
// 呼び出し側のフォームの状態（refIds → localStorage）が持つ。画面に出す URL は object URL。

import { useCallback, useEffect, useRef, useState } from "react";
import { deleteRefImage, getRefImages, pruneRefImages, putRefImage, type StoredRefImage } from "@/lib/persist";
import { MAX_REF_IMAGES } from "./form";

export type RefImage = StoredRefImage & { url: string };

function newId(): string {
  return typeof crypto !== "undefined" && "randomUUID" in crypto
    ? crypto.randomUUID()
    : `${Date.now()}-${Math.random().toString(36).slice(2)}`;
}

/** 画素の幅と高さ（EXIF の回転を反映した向き）。読めなければ null（HEIC など） */
async function readDims(blob: Blob): Promise<{ width: number | null; height: number | null }> {
  try {
    if (typeof createImageBitmap === "function") {
      const bmp = await createImageBitmap(blob, { imageOrientation: "from-image" });
      const dims = { width: bmp.width, height: bmp.height };
      bmp.close();
      return dims;
    }
  } catch {
    // 読めない形式
  }
  return { width: null, height: null };
}

function withUrl(r: StoredRefImage): RefImage {
  return { ...r, url: URL.createObjectURL(r.blob) };
}

export function useRefImages(ids: readonly string[], onIdsChange: (ids: string[]) => void) {
  const [items, setItems] = useState<RefImage[]>([]);
  const [loaded, setLoaded] = useState(false);
  const itemsRef = useRef<RefImage[]>([]);
  const initialIds = useRef(ids);

  // 最初の 1 回だけ IndexedDB から戻す
  useEffect(() => {
    let alive = true;
    getRefImages(initialIds.current).then((stored) => {
      if (!alive) return;
      const restored = stored.map(withUrl);
      itemsRef.current = restored;
      setItems(restored);
      setLoaded(true);
      const restoredIds = restored.map((r) => r.id);
      if (restoredIds.join() !== initialIds.current.join()) onIdsChange(restoredIds);
      void pruneRefImages(restoredIds);
    });
    return () => {
      alive = false;
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps -- 最初の 1 回だけ
  }, []);

  useEffect(
    () => () => {
      for (const r of itemsRef.current) URL.revokeObjectURL(r.url);
    },
    [],
  );

  const commit = useCallback(
    (next: RefImage[]) => {
      itemsRef.current = next;
      setItems(next);
      onIdsChange(next.map((r) => r.id));
    },
    [onIdsChange],
  );

  /** 足す。入りきらない分は捨て、捨てた枚数を返す。 */
  const add = useCallback(
    async (files: readonly (File | Blob)[]): Promise<number> => {
      const images = files.filter((f) => f.type.startsWith("image/") || /\.(heic|heif)$/i.test((f as File).name ?? ""));
      const room = MAX_REF_IMAGES - itemsRef.current.length;
      const take = images.slice(0, Math.max(0, room));
      const added: RefImage[] = [];
      for (const blob of take) {
        const dims = await readDims(blob);
        const stored: StoredRefImage = {
          id: newId(),
          blob,
          name: (blob as File).name || "image.png",
          ...dims,
        };
        await putRefImage(stored);
        added.push(withUrl(stored));
      }
      if (added.length) commit([...itemsRef.current, ...added].slice(0, MAX_REF_IMAGES));
      return images.length - take.length;
    },
    [commit],
  );

  const remove = useCallback(
    (id: string) => {
      const target = itemsRef.current.find((r) => r.id === id);
      if (target) URL.revokeObjectURL(target.url);
      void deleteRefImage(id);
      commit(itemsRef.current.filter((r) => r.id !== id));
    },
    [commit],
  );

  /** from 番目を to 番目へ動かす */
  const move = useCallback(
    (from: number, to: number) => {
      const list = [...itemsRef.current];
      if (from < 0 || from >= list.length || to < 0 || to >= list.length || from === to) return;
      const [it] = list.splice(from, 1);
      list.splice(to, 0, it);
      commit(list);
    },
    [commit],
  );

  return { items, loaded, add, remove, move };
}
