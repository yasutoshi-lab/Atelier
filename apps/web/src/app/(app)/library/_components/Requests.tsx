"use client";

// ライブラリの「リクエスト」の表示。1 回のリクエスト（同時に作った n 枚 = 1 つのジョブ）を 1 つのフォルダにして
// 新しい順に並べる。絞り込み（種類・お気に入り・期間・サイズ・検索）は画像の表示と同じで、枚数と縮小版は
// 合う画像だけで数える。押すとフォルダを開く（URL の ?job=）。

import { useEffect, useRef } from "react";
import useSWRInfinite from "swr/infinite";
import { Button, ButtonLink, cx, EmptyState, Notice, Spinner } from "@/components/ui";
import { describeError } from "@/lib/errors";
import { KIND_LABEL } from "@/lib/jobs";
import type { LibraryRequest, LibraryRequestList } from "@/lib/types";
import { buildRequestsQuery, hasFilters, type LibraryFilters } from "../_lib/query";
import styles from "./library.module.css";

const DATE_TIME = new Intl.DateTimeFormat("ja-JP", { month: "numeric", day: "numeric", hour: "2-digit", minute: "2-digit" });

/** フォルダの 2 行目（「生成 · 4 枚 · 11/10 18:31」） */
export function requestMeta(r: Pick<LibraryRequest, "kind" | "count" | "created_at">): string {
  return [KIND_LABEL[r.kind] ?? r.kind, `${r.count} 枚`, DATE_TIME.format(new Date(r.created_at))].join(" · ");
}

export function requestTitle(r: Pick<LibraryRequest, "prompt" | "prompt_ja">): string {
  return r.prompt_ja || r.prompt || "（プロンプトなし）";
}

export function Requests({
  filters,
  onOpen,
  onClearFilters,
}: {
  filters: LibraryFilters;
  onOpen: (jobId: string) => void;
  onClearFilters: () => void;
}) {
  const sentinel = useRef<HTMLDivElement>(null);
  const { data, error, isLoading, isValidating, size, setSize } = useSWRInfinite<LibraryRequestList>(
    (i, prev: LibraryRequestList | null) =>
      i === 0 ? buildRequestsQuery(filters) : prev?.next_cursor ? buildRequestsQuery(filters, prev.next_cursor) : null,
    { revalidateFirstPage: false, revalidateOnFocus: false },
  );
  const items = (data ?? []).flatMap((p) => p.items ?? []);
  const hasMore = !!data?.[data.length - 1]?.next_cursor;
  const loadingMore = isValidating && size > (data?.length ?? 0);

  useEffect(() => {
    const el = sentinel.current;
    if (!el || !hasMore || typeof IntersectionObserver !== "function") return;
    const io = new IntersectionObserver(
      (entries) => {
        if (entries.some((e) => e.isIntersecting) && !isValidating) void setSize((s) => s + 1);
      },
      { rootMargin: "400px 0px" },
    );
    io.observe(el);
    return () => io.disconnect();
  }, [hasMore, isValidating, setSize]);

  if (error && !data) return <Notice tone="err">{describeError(error)}</Notice>;
  if (isLoading) return <Spinner label="読み込み中" />;
  if (!items.length) {
    return hasFilters(filters) ? (
      <EmptyState
        title="条件に合うリクエストがありません"
        description="検索の言葉や絞り込みを変えてみてください。"
        action={<Button onClick={onClearFilters}>絞り込みを外す</Button>}
      />
    ) : (
      <EmptyState
        title="まだリクエストがありません"
        description="生成や編集をすると、1 回のリクエストごとにここにまとまります。"
        action={
          <ButtonLink href="/" variant="primary">
            生成する
          </ButtonLink>
        }
      />
    );
  }
  return (
    <>
      <ul className={styles.requestGrid} aria-label="リクエスト">
        {items.map((r) => (
          <li key={r.job_id}>
            <button
              type="button"
              className={styles.requestCard}
              data-testid="library-request"
              data-job-id={r.job_id}
              aria-label={`${requestTitle(r)}（${requestMeta(r)}）を開く`}
              onClick={() => onOpen(r.job_id)}
            >
              <span className={cx(styles.requestCovers, r.covers.length === 1 && styles.requestCoversOne)} aria-hidden="true">
                {r.covers.map((c) => (
                  // eslint-disable-next-line @next/next/no-img-element -- 縮小版は Backend が作る
                  <img key={c.id} src={c.thumb_url} alt="" loading="lazy" className={styles.requestCover} />
                ))}
              </span>
              <span className={styles.requestText}>{requestTitle(r)}</span>
              <span className={cx("muted mono", styles.requestMeta)}>
                {requestMeta(r)}
                {r.favorite_count ? ` · ♥ ${r.favorite_count}` : ""}
              </span>
            </button>
          </li>
        ))}
      </ul>
      <div ref={sentinel} className={styles.more}>
        {hasMore ? (
          <Button size="sm" disabled={loadingMore} onClick={() => void setSize(size + 1)}>
            {loadingMore ? "読み込み中" : "さらに読み込む"}
          </Button>
        ) : null}
      </div>
    </>
  );
}
