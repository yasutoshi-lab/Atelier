"use client";

import { useRef } from "react";
import { cx } from "./cx";
import styles from "./Tabs.module.css";

export type TabItem<T extends string> = { value: T; label: React.ReactNode };

export type TabsProps<T extends string> = {
  /** タブの一覧の読み上げ名 */
  label: string;
  items: ReadonlyArray<TabItem<T>>;
  value: T;
  onChange: (value: T) => void;
  /** タブとパネルの id の接頭辞。パネルは `${idPrefix}-panel-${value}` にし、TabPanel を使う */
  idPrefix: string;
  className?: string;
};

/**
 * タブ（WAI-ARIA の tabs。←→・Home・End で移る）。中身は TabPanel で出す。
 *
 *   <Tabs label="管理" idPrefix="admin" items={[{value:"users",label:"利用者"}]} value={tab} onChange={setTab} />
 *   <TabPanel idPrefix="admin" value="users" hidden={tab !== "users"}>…</TabPanel>
 */
export function Tabs<T extends string>({ label, items, value, onChange, idPrefix, className }: TabsProps<T>) {
  const refs = useRef<Array<HTMLButtonElement | null>>([]);

  function onKeyDown(e: React.KeyboardEvent, index: number) {
    let next = -1;
    if (e.key === "ArrowRight") next = (index + 1) % items.length;
    else if (e.key === "ArrowLeft") next = (index - 1 + items.length) % items.length;
    else if (e.key === "Home") next = 0;
    else if (e.key === "End") next = items.length - 1;
    if (next < 0) return;
    e.preventDefault();
    onChange(items[next].value);
    refs.current[next]?.focus();
  }

  return (
    <div role="tablist" aria-label={label} className={cx(styles.list, className)}>
      {items.map((item, i) => {
        const selected = item.value === value;
        return (
          <button
            key={item.value}
            ref={(el) => {
              refs.current[i] = el;
            }}
            type="button"
            role="tab"
            id={`${idPrefix}-tab-${item.value}`}
            aria-selected={selected}
            aria-controls={`${idPrefix}-panel-${item.value}`}
            tabIndex={selected ? 0 : -1}
            className={styles.tab}
            onClick={() => onChange(item.value)}
            onKeyDown={(e) => onKeyDown(e, i)}
          >
            {item.label}
          </button>
        );
      })}
    </div>
  );
}

export function TabPanel({
  idPrefix,
  value,
  ...rest
}: React.ComponentProps<"div"> & { idPrefix: string; value: string }) {
  return (
    <div
      role="tabpanel"
      id={`${idPrefix}-panel-${value}`}
      aria-labelledby={`${idPrefix}-tab-${value}`}
      tabIndex={0}
      {...rest}
    />
  );
}
