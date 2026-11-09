"use client";

// ライブラリから画像を選ぶダイアログ（編集の元画像・説明の画像）。GET /api/images（生成・編集・アップロード）を新しい順に出し、
// max 枚まで選んで「選ぶ」。max が 1 なら押したらすぐ決まる。

import { useEffect, useId, useRef, useState } from "react";
import useSWRInfinite from "swr/infinite";
import { Button, cx, EmptyState, Spinner, TextInput } from "@/components/ui";
import { describeError } from "@/lib/errors";
import { thumbUrl } from "@/lib/jobs";
import type { ImageList, LibraryListItem } from "@/lib/types";
import { imageTitle } from "./format";
import styles from "./media.module.css";

const PICK_PAGE = 30;

export type LibraryPickerProps = {
  open: boolean;
  onClose: () => void;
  onPick: (images: LibraryListItem[]) => void;
  /** 選べる枚数（既定 1） */
  max?: number;
  title?: string;
};

function pickerKey(q: string) {
  return (index: number, prev: ImageList | null): string | null => {
    if (prev && !prev.next_cursor) return null;
    const p = new URLSearchParams();
    if (q.trim()) p.set("q", q.trim());
    p.set("kind", "generated,edited,uploaded");
    p.set("limit", String(PICK_PAGE));
    if (index > 0 && prev?.next_cursor) p.set("cursor", prev.next_cursor);
    return `/api/images?${p.toString()}`;
  };
}

export function LibraryPicker({ open, onClose, onPick, max = 1, title = "ライブラリから選ぶ" }: LibraryPickerProps) {
  const ref = useRef<HTMLDialogElement>(null);
  const titleId = useId();
  const searchId = useId();

  useEffect(() => {
    const el = ref.current;
    if (!el) return;
    if (open && !el.open) {
      if (typeof el.showModal === "function") el.showModal();
      else el.setAttribute("open", "");
    } else if (!open && el.open) {
      if (typeof el.close === "function") el.close();
      else el.removeAttribute("open");
    }
  }, [open]);

  return (
    <dialog
      ref={ref}
      className={styles.picker}
      aria-labelledby={titleId}
      onClose={onClose}
      onCancel={(e) => {
        e.preventDefault();
        onClose();
      }}
      onClick={(e) => {
        if (e.target === e.currentTarget) onClose();
      }}
    >
      {open ? (
        <PickerBody titleId={titleId} searchId={searchId} title={title} max={max} onClose={onClose} onPick={onPick} />
      ) : null}
    </dialog>
  );
}

function PickerBody({
  titleId,
  searchId,
  title,
  max,
  onClose,
  onPick,
}: {
  titleId: string;
  searchId: string;
  title: string;
  max: number;
  onClose: () => void;
  onPick: (images: LibraryListItem[]) => void;
}) {
  const [q, setQ] = useState("");
  const [query, setQuery] = useState("");
  const [picked, setPicked] = useState<LibraryListItem[]>([]);
  const { data, error, isLoading, size, setSize, isValidating } = useSWRInfinite<ImageList>(pickerKey(query), {
    revalidateFirstPage: false,
  });
  const items = (data ?? []).flatMap((p) => p.items ?? []).filter((i) => i.kind !== "mark");
  const more = !!data?.[data.length - 1]?.next_cursor;

  useEffect(() => {
    const t = setTimeout(() => setQuery(q), 300);
    return () => clearTimeout(t);
  }, [q]);

  function toggle(img: LibraryListItem) {
    if (max === 1) {
      onPick([img]);
      return;
    }
    setPicked((p) => (p.some((x) => x.id === img.id) ? p.filter((x) => x.id !== img.id) : p.length >= max ? p : [...p, img]));
  }

  return (
    <div className={styles.pickerBody}>
      <div className={styles.pickerHead}>
        <h2 id={titleId} className={styles.pickerTitle}>
          {title}
        </h2>
        {max > 1 ? (
          <span className="muted mono">
            {picked.length} / {max}
          </span>
        ) : null}
        <Button variant="ghost" size="sm" className={styles.pickerClose} onClick={onClose}>
          閉じる
        </Button>
      </div>
      <label htmlFor={searchId} className="visually-hidden">
        プロンプトで探す
      </label>
      <TextInput id={searchId} type="search" value={q} placeholder="プロンプトで探す" onChange={(e) => setQ(e.currentTarget.value)} />
      <div className={styles.pickerGrid} role="list" aria-label="ライブラリの画像">
        {items.map((img) => {
          const on = picked.some((x) => x.id === img.id);
          return (
            <div role="listitem" key={img.id}>
              <button
                type="button"
                className={cx(styles.pickerItem, on && styles.pickerItemOn)}
                aria-pressed={max > 1 ? on : undefined}
                aria-label={`${imageTitle(img)}${img.prompt ? `（${img.prompt}）` : ""}を選ぶ`}
                onClick={() => toggle(img)}
              >
                {/* eslint-disable-next-line @next/next/no-img-element -- 縮小版は Backend が作る */}
                <img src={thumbUrl(img.id)} alt="" loading="lazy" className={styles.pickerImg} />
              </button>
            </div>
          );
        })}
      </div>
      {isLoading ? <Spinner label="読み込み中" showLabel /> : null}
      {error ? <p className={styles.errorText}>{describeError(error)}</p> : null}
      {!isLoading && !error && items.length === 0 ? (
        <EmptyState title="画像がありません" description="生成した画像・編集した画像・アップロードした画像がここに出ます。" />
      ) : null}
      <div className={styles.pickerFoot}>
        {more ? (
          <Button size="sm" disabled={isValidating} onClick={() => setSize(size + 1)}>
            さらに読み込む
          </Button>
        ) : (
          <span />
        )}
        {max > 1 ? (
          <Button variant="primary" disabled={picked.length === 0} onClick={() => onPick(picked)}>
            選ぶ
          </Button>
        ) : null}
      </div>
    </div>
  );
}
