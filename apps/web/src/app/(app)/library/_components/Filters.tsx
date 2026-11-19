"use client";

// ライブラリの検索と絞り込み（mocks/pc/05 のヘッダー・mobile/04 の上）。
// 検索の文字は打ち終わってから（DEBOUNCE_MS 後に）URL へ入れる。

import { useEffect, useId, useRef, useState } from "react";
import { Chip, cx, Segmented } from "@/components/ui";
import { periodLabel, SIZE_OPTIONS, type LibraryFilters, type LibraryKind, type LibraryView } from "../_lib/query";
import styles from "./library.module.css";

export const DEBOUNCE_MS = 350;

export type FiltersProps = {
  filters: LibraryFilters;
  onChange: (next: LibraryFilters) => void;
  variant: "header" | "mobile";
};

const KIND_OPTIONS: Array<{ value: LibraryKind; label: string }> = [
  { value: "all", label: "すべて" },
  { value: "generated", label: "生成" },
  { value: "edited", label: "編集" },
  { value: "video", label: "動画" },
];

const VIEW_OPTIONS: Array<{ value: LibraryView; label: string }> = [
  { value: "images", label: "画像" },
  { value: "requests", label: "リクエスト" },
];

export function Filters({ filters, onChange, variant }: FiltersProps) {
  // 表示を変えたら、開いていたフォルダは閉じる
  const view = (
    <Segmented
      label="表示"
      value={filters.view}
      onChange={(v) => onChange({ ...filters, view: v, job: "" })}
      options={VIEW_OPTIONS}
    />
  );
  const searchId = useId();
  const [text, setText] = useState(filters.q);
  const latest = useRef(filters);
  useEffect(() => {
    latest.current = filters;
  }, [filters]);

  // URL の q が外から変わったら（戻る・絞り込みを外す）欄も合わせる
  const [shownQ, setShownQ] = useState(filters.q);
  if (shownQ !== filters.q) {
    setShownQ(filters.q);
    setText(filters.q);
  }

  useEffect(() => {
    if (text === latest.current.q) return;
    const t = setTimeout(() => onChange({ ...latest.current, q: text }), DEBOUNCE_MS);
    return () => clearTimeout(t);
  }, [text, onChange]);

  const search = (
    <div className={cx(styles.search, variant === "mobile" && styles.searchMobile)}>
      <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" aria-hidden="true">
        <circle cx="11" cy="11" r="7" />
        <path d="M20 20l-3.5-3.5" />
      </svg>
      <label htmlFor={searchId} className="visually-hidden">
        プロンプトで探す（日本語・英語）
      </label>
      <input
        id={searchId}
        type="search"
        className={styles.searchInput}
        placeholder="プロンプトで探す"
        value={text}
        onChange={(e) => setText(e.currentTarget.value)}
        onKeyDown={(e) => {
          if (e.key === "Enter") onChange({ ...filters, q: text });
        }}
      />
    </div>
  );

  if (variant === "mobile") {
    return (
      <div className={styles.filtersMobile}>
        {search}
        <div className={styles.viewRow}>
          <span className="cap">表示</span>
          {view}
        </div>
        <div className={styles.chips} role="group" aria-label="絞り込み">
          {KIND_OPTIONS.map((o) => (
            <Chip
              key={o.value}
              className={styles.chipLg}
              pressed={!filters.favorite && filters.kind === o.value}
              onClick={() => onChange({ ...filters, kind: o.value, favorite: false })}
            >
              {o.label}
            </Chip>
          ))}
          <Chip className={styles.chipLg} pressed={filters.favorite} onClick={() => onChange({ ...filters, favorite: !filters.favorite })}>
            お気に入り
          </Chip>
          <PeriodPopover filters={filters} onChange={onChange} chip />
          <SizePopover filters={filters} onChange={onChange} chip />
        </div>
      </div>
    );
  }

  return (
    <div className={styles.filters}>
      {search}
      <Segmented label="種類" value={filters.kind} onChange={(kind) => onChange({ ...filters, kind })} options={KIND_OPTIONS} />
      <PeriodPopover filters={filters} onChange={onChange} />
      <SizePopover filters={filters} onChange={onChange} />
      <button
        type="button"
        className={styles.filterButton}
        aria-pressed={filters.favorite}
        onClick={() => onChange({ ...filters, favorite: !filters.favorite })}
      >
        お気に入り
      </button>
      {view}
    </div>
  );
}

/** 押すと下に開く小さな枠。外を押すか Esc で閉じる */
function Popover({
  label,
  active,
  chip,
  children,
}: {
  label: string;
  active: boolean;
  chip?: boolean;
  children: (close: () => void) => React.ReactNode;
}) {
  const [open, setOpen] = useState(false);
  const ref = useRef<HTMLDivElement>(null);
  const panelId = useId();
  useEffect(() => {
    if (!open) return;
    function onDown(e: PointerEvent) {
      if (!ref.current?.contains(e.target as Node)) setOpen(false);
    }
    function onKey(e: KeyboardEvent) {
      if (e.key === "Escape") setOpen(false);
    }
    document.addEventListener("pointerdown", onDown);
    document.addEventListener("keydown", onKey);
    return () => {
      document.removeEventListener("pointerdown", onDown);
      document.removeEventListener("keydown", onKey);
    };
  }, [open]);
  return (
    <div ref={ref} className={styles.popoverWrap}>
      <button
        type="button"
        className={chip ? cx(styles.chipButton, active && styles.chipButtonOn) : cx(styles.filterButton, active && styles.filterButtonOn)}
        aria-expanded={open}
        aria-controls={panelId}
        onClick={() => setOpen((v) => !v)}
      >
        {label}
      </button>
      {open ? (
        <div id={panelId} className={styles.popover} role="group" aria-label={label}>
          {children(() => setOpen(false))}
        </div>
      ) : null}
    </div>
  );
}

function PeriodPopover({ filters, onChange, chip }: { filters: LibraryFilters; onChange: (f: LibraryFilters) => void; chip?: boolean }) {
  const fromId = useId();
  const toId = useId();
  return (
    <Popover label={periodLabel(filters)} active={!!(filters.from || filters.to)} chip={chip}>
      {(close) => (
        <div className={styles.period}>
          <label htmlFor={fromId}>から</label>
          <input
            id={fromId}
            type="date"
            className={styles.dateInput}
            value={filters.from}
            max={filters.to || undefined}
            onChange={(e) => onChange({ ...filters, from: e.currentTarget.value })}
          />
          <label htmlFor={toId}>まで</label>
          <input
            id={toId}
            type="date"
            className={styles.dateInput}
            value={filters.to}
            min={filters.from || undefined}
            onChange={(e) => onChange({ ...filters, to: e.currentTarget.value })}
          />
          <div className={styles.popoverFoot}>
            <button
              type="button"
              className={styles.linkButton}
              onClick={() => {
                onChange({ ...filters, from: "", to: "" });
                close();
              }}
            >
              期間を外す
            </button>
            <button type="button" className={styles.linkButton} onClick={close}>
              閉じる
            </button>
          </div>
        </div>
      )}
    </Popover>
  );
}

function SizePopover({ filters, onChange, chip }: { filters: LibraryFilters; onChange: (f: LibraryFilters) => void; chip?: boolean }) {
  const current = SIZE_OPTIONS.find((o) => o.value === filters.size);
  return (
    <Popover label={current ? `サイズ · ${current.label.split(" · ")[0]}` : "サイズ"} active={!!filters.size} chip={chip}>
      {(close) => (
        <ul className={styles.sizeList}>
          {[{ value: "", label: "すべて" }, ...SIZE_OPTIONS].map((o) => (
            <li key={o.value || "all"}>
              <button
                type="button"
                className={styles.sizeOption}
                aria-pressed={filters.size === o.value}
                onClick={() => {
                  onChange({ ...filters, size: o.value });
                  close();
                }}
              >
                {o.label}
              </button>
            </li>
          ))}
        </ul>
      )}
    </Popover>
  );
}
