"use client";

// ライブラリ（/library）。見た目の正本は mocks/pc/05・mobile/04、機能は ui-requirements 5.5 節。
// - 絞り込みと選んだ画像は URL（?q=&kind=&from=&to=&size=&favorite=&image=）に持つ（戻る・共有で戻せる）
// - 一覧は GET /api/images をカーソルで続けて読む（下端が見えたら次を読む。ボタンでも読める）
// - PC は右の列に詳細。モバイルは画像を押すと全画面の詳細
// - ← → で選ぶ画像を移す（入力欄にいないとき）

import { useRouter, useSearchParams } from "next/navigation";
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import useSWR, { mutate as globalMutate } from "swr";
import useSWRInfinite from "swr/infinite";
import { Button, ButtonLink, cx, EmptyState, Notice, Spinner } from "@/components/ui";
import { HeaderActions } from "@/components/shell/HeaderActions";
import { imageTitle } from "@/components/media/format";
import { ConfirmDelete, requestDeleteText } from "@/components/media/ConfirmDelete";
import { Fullscreen } from "@/components/media/Fullscreen";
import { useIsMobile } from "@/components/media/useIsMobile";
import { api } from "@/lib/api";
import { describeError } from "@/lib/errors";
import { useRevalidateOnJobChanges } from "@/lib/events";
import { fileUrl, thumbUrl } from "@/lib/jobs";
import type { ImageList, LibraryImage, LibraryListItem, SettingsEnvelope } from "@/lib/types";
import { parseSettings, SETTINGS_KEY } from "../../settings/_lib/settings";
import {
  buildImagesQuery,
  DEFAULT_FILTERS,
  filtersFromSearch,
  filtersToSearch,
  groupByDay,
  hasFilters,
  type LibraryFilters,
} from "../_lib/query";
import { Detail } from "./Detail";
import { Filters } from "./Filters";
import styles from "./library.module.css";
import { MobileDetail } from "./MobileDetail";
import { deleteRequest, Requests } from "./Requests";

export function LibraryScreen() {
  const router = useRouter();
  const search = useSearchParams();
  const isMobile = useIsMobile();
  const searchKey = search.toString();
  const filters = useMemo(() => filtersFromSearch(new URLSearchParams(searchKey)), [searchKey]);
  const selected = search.get("image");
  const sentinel = useRef<HTMLDivElement>(null);
  const gridRef = useRef<HTMLDivElement>(null);

  const { data: settingsData } = useSWR<SettingsEnvelope>(SETTINGS_KEY, { revalidateOnFocus: false });
  const view = parseSettings(settingsData?.settings).library;

  // リクエストの表示でフォルダを開いていなければ、画像の一覧は読まない（フォルダの一覧を出す）
  const showRequests = filters.view === "requests" && !filters.job;
  const inFolder = filters.view === "requests" && !!filters.job;
  const { data, error, isLoading, isValidating, size, setSize, mutate } = useSWRInfinite<ImageList>(
    (index, prev: ImageList | null) => {
      if (showRequests) return null;
      if (index === 0) return buildImagesQuery(filters);
      return prev?.next_cursor ? buildImagesQuery(filters, prev.next_cursor) : null;
    },
    { revalidateFirstPage: false, revalidateOnFocus: false },
  );
  // 開き直したとき・ジョブが終わったとき・画面に戻ったときに読み直す（#145）
  useRevalidateOnJobChanges(mutate, !!data && !showRequests);
  const items = useMemo(() => (data ?? []).flatMap((p) => p.items ?? []), [data]);
  const hasMore = !!data?.[data.length - 1]?.next_cursor;
  const loadingMore = isValidating && size > (data?.length ?? 0);
  const groups = useMemo(() => groupByDay(items), [items]);

  // PC では何も選んでいなければ先頭を出す（URL は変えない）
  const current = selected ?? (isMobile ? null : (items[0]?.id ?? null));
  const currentItem = items.find((i) => i.id === current) ?? null;
  const selectedIndex = selected ? items.findIndex((i) => i.id === selected) : -1;

  const navigate = useCallback(
    (next: LibraryFilters, imageId: string | null) => {
      router.replace(`/library${filtersToSearch(next, imageId)}`, { scroll: false });
    },
    [router],
  );
  const setFilters = useCallback((next: LibraryFilters) => navigate(next, null), [navigate]);
  const select = useCallback((id: string | null) => navigate(filters, id), [navigate, filters]);
  // フォルダの中から、リクエストごと消す（#70）
  const [removingFolder, setRemovingFolder] = useState(false);
  const [folderBusy, setFolderBusy] = useState(false);
  const [folderNotice, setFolderNotice] = useState<string | null>(null);
  async function removeFolder() {
    if (!filters.job) return;
    setFolderBusy(true);
    setFolderNotice(null);
    try {
      await deleteRequest(filters.job);
      setFilters({ ...filters, job: "" });
      void mutate();
    } catch (e) {
      setFolderNotice(describeError(e));
    } finally {
      setFolderBusy(false);
      setRemovingFolder(false);
    }
  }

  // 全画面（#72）。前後へ移るのは今の一覧の中。閉じたら、最後に見ていた画像を選ぶ
  const [full, setFull] = useState<number | null>(null);
  const fullImages = useMemo(
    // 動画は全画面に出さず、縮小版（先頭のフレーム）で並びだけ保つ（再生は詳細の動画で）
    () =>
      items.map((i) => ({
        src: i.kind === "video" ? thumbUrl(i.id) : fileUrl(i.id),
        alt: i.prompt || imageTitle(i),
        label: imageTitle(i),
      })),
    [items],
  );
  const openFull = (id: string) => {
    const i = items.findIndex((it) => it.id === id);
    if (i >= 0) setFull(i);
  };
  const stepFull = (i: number) => {
    setFull(i);
    if (i >= items.length - 2 && hasMore && !isValidating) void setSize((s) => s + 1);
  };
  const closeFull = () => {
    const shown = full != null ? items[full]?.id : undefined;
    setFull(null);
    if (shown && shown !== current) select(shown);
  };
  // モバイルの詳細で前後の画像へ（画像の左右の「‹ ›」と ←→ キー）
  const stepDetail = (delta: -1 | 1) => {
    const next = selectedIndex + delta;
    if (selectedIndex < 0 || next < 0 || next >= items.length) return;
    select(items[next].id);
    // 末尾に近づいたら続きを読む（「次」で読み込み済みの端を越えられるように）
    if (next >= items.length - 2 && hasMore && !isValidating) void setSize((s) => s + 1);
  };

  // 下端が見えたら次を読む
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

  // ← → で選ぶ画像を移す
  useEffect(() => {
    function onKey(e: KeyboardEvent) {
      if (e.key !== "ArrowLeft" && e.key !== "ArrowRight") return;
      const t = e.target as HTMLElement | null;
      if (t?.closest("input, textarea, select, [contenteditable], dialog[open]")) return;
      if (!items.length) return;
      const at = items.findIndex((i) => i.id === current);
      const next = e.key === "ArrowRight" ? Math.min(items.length - 1, at + 1) : Math.max(0, at - 1);
      if (next === at || next < 0) return;
      e.preventDefault();
      select(items[next].id);
      requestAnimationFrame(() => {
        gridRef.current?.querySelector<HTMLElement>(`[data-image-id="${items[next].id}"]`)?.focus();
      });
    }
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [items, current, select]);

  const onFavorite = useCallback(
    async (id: string, favorite: boolean) => {
      const patchPages = (pages: ImageList[] | undefined) =>
        pages?.map((p) => ({ ...p, items: p.items.map((i) => (i.id === id ? { ...i, favorite } : i)) }));
      const detailKey = `/api/images/${encodeURIComponent(id)}`;
      await mutate(patchPages, { revalidate: false });
      await mutateDetail(detailKey, (d) => (d ? { ...d, favorite } : d));
      try {
        await api(detailKey, { method: "PATCH", json: { favorite } });
      } catch (e) {
        await mutate(
          (pages) => pages?.map((p) => ({ ...p, items: p.items.map((i) => (i.id === id ? { ...i, favorite: !favorite } : i)) })),
          { revalidate: false },
        );
        await mutateDetail(detailKey, (d) => (d ? { ...d, favorite: !favorite } : d));
        throw e;
      }
      if (filters.favorite) void mutate();
    },
    [mutate, filters.favorite],
  );

  const onDeleted = useCallback(
    (id: string) => {
      const at = items.findIndex((i) => i.id === id);
      const rest = items.filter((i) => i.id !== id);
      const next = rest[Math.min(Math.max(at, 0), rest.length - 1)]?.id ?? null;
      void mutate((pages) => pages?.map((p) => ({ ...p, items: p.items.filter((i) => i.id !== id) })), { revalidate: false });
      select(isMobile ? null : next);
    },
    [items, mutate, select, isMobile],
  );

  const filtersUi = <Filters filters={filters} onChange={setFilters} variant={isMobile ? "mobile" : "header"} />;
  const filtered = hasFilters(filters);

  return (
    <div className={cx(styles.screen, current && !isMobile && styles.withDetail)}>
      {isMobile ? filtersUi : <HeaderActions>{filtersUi}</HeaderActions>}

      <div className={styles.listPane}>
        {showRequests ? (
          <Requests
            filters={filters}
            onOpen={(job) => setFilters({ ...filters, job })}
            onClearFilters={() => setFilters({ ...DEFAULT_FILTERS, view: "requests" })}
            onDeleted={() => void mutate()}
          />
        ) : null}
        {inFolder ? (
          <div className={styles.folderHead}>
            <Button size="sm" variant="ghost" onClick={() => setFilters({ ...filters, job: "" })}>
              ← リクエスト一覧
            </Button>
            {items[0] ? (
              <>
                <h2 className={styles.folderTitle} data-testid="library-folder">
                  {items[0].prompt_ja || items[0].prompt || "（プロンプトなし）"}
                </h2>
                <span className="muted mono">
                  {items.length}
                  {hasMore ? "+" : ""} 枚
                </span>
              </>
            ) : null}
            <Button
              size="sm"
              variant="danger"
              className={styles.folderDelete}
              disabled={folderBusy}
              onClick={() => setRemovingFolder(true)}
              data-testid="library-folder-delete"
            >
              このリクエストを削除
            </Button>
            {folderNotice ? <Notice tone="err">{folderNotice}</Notice> : null}
            <ConfirmDelete
              open={removingFolder}
              title="このリクエストを削除しますか"
              busy={folderBusy}
              onCancel={() => setRemovingFolder(false)}
              onConfirm={() => void removeFolder()}
            >
              <p>{requestDeleteText(items.length, items.filter((i) => i.favorite).length)}</p>
            </ConfirmDelete>
          </div>
        ) : null}
        {error && !data ? <Notice tone="err">{describeError(error)}</Notice> : null}
        {isLoading ? <Skeleton columns={view.columns} /> : null}
        {!showRequests && !isLoading && !error && items.length === 0 ? (
          filtered ? (
            <EmptyState
              title="条件に合う画像がありません"
              description="検索の言葉や絞り込みを変えてみてください。"
              action={<Button onClick={() => setFilters({ ...DEFAULT_FILTERS, view: filters.view, job: filters.job })}>絞り込みを外す</Button>}
            />
          ) : (
            <EmptyState
              title="まだ画像がありません"
              description="生成や編集をすると、ここに新しい順に並びます。"
              action={
                <ButtonLink href="/" variant="primary">
                  生成する
                </ButtonLink>
              }
            />
          )
        ) : null}

        <div ref={gridRef}>
          {groups.map((g) => (
            <section key={g.key} className={styles.group} aria-label={g.label}>
              <h2 className={styles.groupTitle}>{g.label}</h2>
              <ul
                className={cx(styles.grid, view.thumb === "square" && styles.gridSquare)}
                style={{ "--cols": view.columns } as React.CSSProperties}
              >
                {g.items.map((img) => (
                  <li key={img.id}>
                    <Thumb img={img} selected={img.id === current} onSelect={select} />
                  </li>
                ))}
              </ul>
            </section>
          ))}
        </div>

        <div ref={sentinel} className={styles.more}>
          {hasMore ? (
            <Button size="sm" disabled={loadingMore} onClick={() => void setSize(size + 1)}>
              {loadingMore ? "読み込み中" : "さらに読み込む"}
            </Button>
          ) : null}
          {loadingMore ? <Spinner label="読み込み中" /> : null}
        </div>
      </div>

      {current && !isMobile ? (
        <aside className={styles.detailPane} aria-label="詳細">
          <Detail
            key={current}
            id={current}
            item={currentItem}
            onSelect={select}
            onFavorite={onFavorite}
            onDeleted={onDeleted}
            onFullscreen={currentItem ? () => openFull(current) : undefined}
          />
        </aside>
      ) : null}
      {isMobile ? (
        <MobileDetail
          open={!!selected}
          onClose={() => select(null)}
          index={selectedIndex}
          total={items.length}
          onStep={stepDetail}
        >
          {selected ? (
            <Detail
              key={selected}
              id={selected}
              item={currentItem}
              onSelect={select}
              onFavorite={onFavorite}
              onDeleted={onDeleted}
              nav={{ index: selectedIndex, total: items.length, onStep: stepDetail }}
              onFullscreen={selectedIndex >= 0 ? () => openFull(selected) : undefined}
            />
          ) : null}
        </MobileDetail>
      ) : null}
      <Fullscreen images={fullImages} index={full != null && full < fullImages.length ? full : null} onIndex={stepFull} onClose={closeFull} />
    </div>
  );
}

// 詳細の SWR を外から書き換える（お気に入りの切り替え）
function mutateDetail(key: string, fn: (d: LibraryImage | undefined) => LibraryImage | undefined) {
  return globalMutate<LibraryImage>(key, fn, { revalidate: false });
}

function Thumb({ img, selected, onSelect }: { img: LibraryListItem; selected: boolean; onSelect: (id: string) => void }) {
  const label = `${imageTitle(img)}${img.favorite ? "・お気に入り" : ""}${img.prompt_ja || img.prompt ? `（${img.prompt_ja || img.prompt}）` : ""}`;
  return (
    <button
      type="button"
      className={cx(styles.thumb, selected && styles.thumbOn)}
      aria-pressed={selected}
      aria-label={label}
      data-testid="library-item"
      data-image-id={img.id}
      onClick={() => onSelect(img.id)}
    >
      {/* eslint-disable-next-line @next/next/no-img-element -- 縮小版は Backend が作る */}
      <img src={img.thumb_url || thumbUrl(img.id)} alt="" loading="lazy" width={img.width} height={img.height} className={styles.thumbImg} />
      {img.favorite ? (
        <svg className={styles.thumbHeart} width="12" height="12" viewBox="0 0 24 24" fill="currentColor" aria-hidden="true">
          <path d="M12 20s-7-4.4-7-10a4 4 0 0 1 7-2.6A4 4 0 0 1 19 10c0 5.6-7 10-7 10z" />
        </svg>
      ) : null}
      {img.kind === "edited" ? <span className={styles.thumbKind}>編集</span> : null}
      {img.kind === "video" ? (
        <span className={styles.thumbKind}>▶ {img.duration ? `${img.duration.toFixed(1)} 秒` : "動画"}</span>
      ) : null}
    </button>
  );
}

function Skeleton({ columns }: { columns: number }) {
  return (
    <ul className={styles.grid} style={{ "--cols": columns } as React.CSSProperties} aria-hidden="true">
      {Array.from({ length: columns * 2 }, (_, i) => (
        <li key={i}>
          <div className={cx("img-placeholder shimmer", styles.thumbSkeleton)} />
        </li>
      ))}
    </ul>
  );
}
