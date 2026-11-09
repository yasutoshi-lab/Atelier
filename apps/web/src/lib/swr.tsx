"use client";

// SWR の既定（app-architecture.md 4.1 節）。ルートの layout.tsx で全体を包む。
// - fetcher は api.ts（キーは `/api/...` の URL。useSWR("/api/me") のように書く）
// - 401・403・404・入力の誤りは、何度やり直しても変わらないので再試行しない
// - フォーカスで取り直す（サーバーの状態・待ち行列が古いまま残らないように）。間隔の更新は各 hook で
//   refreshInterval を指定する（例: サーバーの状態は 5 秒）

import { SWRConfig } from "swr";
import { ApiError, fetcher } from "./api";

const NO_RETRY_STATUS = new Set([400, 401, 403, 404, 422]);

export function SWRProvider({ children }: { children: React.ReactNode }) {
  return (
    <SWRConfig
      value={{
        fetcher,
        revalidateOnFocus: true,
        shouldRetryOnError: true,
        errorRetryCount: 3,
        onErrorRetry: (error, _key, config, revalidate, { retryCount }) => {
          if (error instanceof ApiError && NO_RETRY_STATUS.has(error.status)) return;
          if (retryCount >= (config.errorRetryCount ?? 3)) return;
          setTimeout(() => revalidate({ retryCount }), 2000 * 2 ** retryCount);
        },
      }}
    >
      {children}
    </SWRConfig>
  );
}
