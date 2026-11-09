"use client";

// ログイン中の利用者（GET /api/me）。ヘッダーのアカウントのメニュー・アイコン列の「管理」・
// アカウント画面が同じキーで共有する（SWR が 1 回の取得にまとめる）。
// 表示名の変更などで更新したら `mutate(ME_KEY)` で取り直す。

import useSWR from "swr";
import type { Me } from "./types";

export const ME_KEY = "/api/me";

export function useMe() {
  return useSWR<Me>(ME_KEY);
}
