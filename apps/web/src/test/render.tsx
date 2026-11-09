// 画面の単体テストの道具: SWR のキャッシュを毎回分け、fetch を差し替える。

import { render } from "@testing-library/react";
import { SWRConfig } from "swr";
import { vi } from "vitest";
import { fetcher } from "@/lib/api";

export function renderWithSWR(ui: React.ReactElement) {
  return render(
    <SWRConfig value={{ provider: () => new Map(), fetcher, dedupingInterval: 0, shouldRetryOnError: false }}>
      {ui}
    </SWRConfig>,
  );
}

export function json(status: number, body: unknown) {
  return new Response(body === undefined ? null : JSON.stringify(body), {
    status,
    headers: { "Content-Type": "application/json" },
  });
}

/** URL とメソッドごとの応答を決めた fetch。呼ばれた内容は calls に残る。 */
export function mockFetch(routes: Record<string, (init?: RequestInit) => Response | Promise<Response>>) {
  const fn = vi.fn<typeof fetch>(async (input, init) => {
    const url = typeof input === "string" ? input : input instanceof URL ? input.href : input.url;
    const method = (init?.method ?? "GET").toUpperCase();
    const handler = routes[`${method} ${url}`];
    if (!handler) return json(404, { error: { kind: "not_found", message: `${method} ${url}` } });
    return handler(init);
  });
  vi.stubGlobal("fetch", fn);
  return fn;
}
