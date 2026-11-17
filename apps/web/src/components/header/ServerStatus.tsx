"use client";

// ヘッダーの「サーバーの状態」（ui-requirements 3.3 節）。
// GET /api/server/status を 5 秒ごとに読み、ready → 「受付中」＋モデル名と量子化（mono）／
// loading → 「読み込み中」／stopped → 「停止中 · 管理者に連絡してください」。色だけで伝えない（文字を必ず添える）。
// compact はモバイルのヘッダー（右上に短く。モデル名は出さず、待ち行列の短い文を続ける。mocks/mobile/01）。

import useSWR from "swr";
import { Badge, StatusDot, type BadgeTone } from "@/components/ui";
import { useJobEvents } from "@/lib/events";
import type { QueueItem, ServerState, ServerStatus as ServerStatusBody } from "@/lib/types";
import styles from "./Header.module.css";

export const SERVER_STATUS_KEY = "/api/server/status";

const VIEW: Record<ServerState | "unknown", { tone: BadgeTone; label: string; short: string }> = {
  ready: { tone: "ok", label: "受付中", short: "受付中" },
  loading: { tone: "warn", label: "読み込み中", short: "読み込み中" },
  stopped: { tone: "err", label: "停止中 · 管理者に連絡してください", short: "停止中" },
  unknown: { tone: "muted", label: "状態を確認中", short: "確認中" },
};

/** モバイルの右上に続ける待ち行列の短い文（「次に 1 件」「待ち · 2 番目」） */
export function queueShort(items: readonly QueueItem[]): string {
  const mine = items.filter((i) => i.mine && i.status === "queued").sort((a, b) => a.position - b.position)[0];
  if (mine) return `待ち · ${mine.position} 番目`;
  const waiting = items.filter((i) => i.status === "queued").length;
  if (waiting) return `次に ${waiting} 件`;
  return items.length ? "実行中 1 件" : "";
}

export function ServerStatus({ compact = false }: { compact?: boolean }) {
  const { data, error } = useSWR<ServerStatusBody>(SERVER_STATUS_KEY, { refreshInterval: 5000 });
  // Backend につながらない（502・503）ときも、利用者から見れば生成できないので停止中として出す
  const state: ServerState | "unknown" = data?.state ?? (error ? "stopped" : "unknown");
  const view = VIEW[state] ?? VIEW.unknown;
  const { queue } = useJobEvents();

  if (compact) {
    const q = queue ? queueShort(queue.items) : "";
    return (
      <span className={styles.status} data-testid="server-status">
        <StatusDot tone={view.tone} />
        {view.short}
        {q ? ` · ${q}` : ""}
      </span>
    );
  }

  // モデル種別の名前と版・量子化（「MiniMax-H3-Image · Q4_K_M」「Qwen-Image-2.1 Turbo 版 · Q8_0」。#92）
  const name = data?.capabilities?.name;
  const label = data?.model_label && data.model_label !== name ? data.model_label : null;
  const model =
    state === "ready" ? [[name, label ?? (name ? null : data?.model)].filter(Boolean).join(" "), data?.quant].filter(Boolean).join(" · ") : "";
  return (
    <span className={styles.status} data-testid="server-status">
      <Badge tone={view.tone}>{view.label}</Badge>
      {model ? <span className={`muted mono ${styles.model}`}>{model}</span> : null}
    </span>
  );
}
