"use client";

// モバイルの幅（767px 以下。generate.module.css などの @media と同じ境）か。
// 同じ部品を PC ではヘッダー、モバイルでは中身に出すときなど、DOM の置き場所を変えるのに使う
// （見た目だけの違いは CSS の @media で書く）。サーバーでは false。

import { useSyncExternalStore } from "react";

export const MOBILE_QUERY = "(max-width: 767px)";

function subscribe(listener: () => void) {
  if (typeof window === "undefined" || !window.matchMedia) return () => {};
  const mq = window.matchMedia(MOBILE_QUERY);
  mq.addEventListener?.("change", listener);
  return () => mq.removeEventListener?.("change", listener);
}

function getSnapshot() {
  return typeof window !== "undefined" && !!window.matchMedia?.(MOBILE_QUERY).matches;
}

export function useIsMobile(): boolean {
  return useSyncExternalStore(subscribe, getSnapshot, () => false);
}
