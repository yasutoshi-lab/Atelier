"use client";

// 最新の状態に読み直すボタン（#145）。ホーム画面に追加したアプリ（standalone）にはブラウザの再読み込みが無く、
// Safari でも下へ引いて読み直せないことがあるので、モバイルのヘッダーに置く。
// SSE をつなぎ直してジョブを読み直し（lib/events.ts の resume）、SWR の値もすべて読み直す。

import { useState } from "react";
import { useSWRConfig } from "swr";
import { Button } from "@/components/ui";
import { RefreshIcon } from "@/components/shell/icons";
import { jobEvents } from "@/lib/events";

export function RefreshButton() {
  const { mutate } = useSWRConfig();
  const [busy, setBusy] = useState(false);
  async function refresh() {
    setBusy(true);
    try {
      await Promise.allSettled([jobEvents().resume(), mutate(() => true)]);
    } finally {
      setBusy(false);
    }
  }
  return (
    <Button
      size="sm"
      variant="ghost"
      onClick={() => void refresh()}
      disabled={busy}
      aria-label="最新の状態に読み直す"
    >
      <RefreshIcon />
    </Button>
  );
}
