"use client";

// 1 秒ごとに進む「いま」（経過時間・残りの目安の表示に使う）。
// 描画の中で Date.now() を呼ばずに済むよう、外の値として購読する。

import { useSyncExternalStore } from "react";

let now = 0;
let timer: ReturnType<typeof setInterval> | null = null;
const listeners = new Set<() => void>();

function subscribe(listener: () => void) {
  listeners.add(listener);
  if (timer == null) {
    now = Date.now();
    timer = setInterval(() => {
      now = Date.now();
      for (const l of listeners) l();
    }, 1000);
  }
  return () => {
    listeners.delete(listener);
    if (listeners.size === 0 && timer != null) {
      clearInterval(timer);
      timer = null;
    }
  };
}

function getSnapshot() {
  if (now === 0) now = Date.now();
  return now;
}

/** いまの時刻（ミリ秒）。active が false のあいだは更新を止める（0 を返す）。 */
export function useNow(active = true): number {
  const value = useSyncExternalStore(active ? subscribe : noop, getSnapshot, () => 0);
  return active ? value : 0;
}

function noop() {
  return () => {};
}
