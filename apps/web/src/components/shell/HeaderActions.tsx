"use client";

// 画面ごとにヘッダーへ部品を差し込む口（ライブラリの検索、設定の「すべて既定に戻す」など）。
// ページの中で <HeaderActions>…</HeaderActions> と書くと、ヘッダーの右側（待ち行列の左）に出る。

import { createContext, useContext } from "react";
import { createPortal } from "react-dom";

export const HeaderSlotContext = createContext<HTMLElement | null>(null);

export function HeaderActions({ children }: { children: React.ReactNode }) {
  const el = useContext(HeaderSlotContext);
  return el ? createPortal(children, el) : null;
}
