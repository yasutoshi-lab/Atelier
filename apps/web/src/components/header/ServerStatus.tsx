"use client";

// ヘッダーの「サーバーの状態」（ui-requirements 3.3 節）。
// ■ 担当: Phase 3。いまは固定表示の仮実装。
//   GET /api/server/status を SWR で 5 秒ごとに読み（useSWR(key, { refreshInterval: 5000 })）、
//   ready → ok「受付中」＋モデル名と量子化（mono）／loading → warn「読み込み中」／
//   stopped → err「停止中 · 管理者に連絡してください」を出す。色だけで伝えない。
//   compact はモバイルのヘッダー（右上に短く出す。モデル名は出さない）。

import { StatusDot } from "@/components/ui";
import styles from "./Header.module.css";

export function ServerStatus({ compact = false }: { compact?: boolean }) {
  return (
    <span className={styles.status}>
      <StatusDot tone="muted" />
      状態を確認中
      {compact ? null : <span className={`muted mono ${styles.model}`}>—</span>}
    </span>
  );
}
