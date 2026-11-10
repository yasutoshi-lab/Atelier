import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { useState } from "react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { HeaderSlotContext } from "@/components/shell/HeaderActions";
import { json, mockFetch, renderWithSWR } from "@/test/render";
import { SETTINGS_CACHE_KEY } from "../_lib/settings";
import { SettingsView } from "./SettingsView";

/** ヘッダーの差し込み口（「すべて既定に戻す」がここに出る） */
function WithHeader({ children }: { children: React.ReactNode }) {
  const [slot, setSlot] = useState<HTMLElement | null>(null);
  return (
    <HeaderSlotContext.Provider value={slot}>
      <div ref={setSlot} />
      {children}
    </HeaderSlotContext.Provider>
  );
}

describe("設定の保存", () => {
  beforeEach(() => localStorage.clear());
  afterEach(() => vi.unstubAllGlobals());

  it("読み込んだ値を出し、変えると PUT /api/me/settings で保存する（知らない項目は残す）", async () => {
    let saved: unknown = null;
    const fetchMock = mockFetch({
      "GET /api/me/settings": () => json(200, { settings: { generate: { n: 2 }, extra: "keep" } }),
      "GET /api/server/status": () => json(200, { defaults: { steps: 8, cfg_scale: 1 } }),
      "PUT /api/me/settings": (init) => {
        saved = JSON.parse(String(init?.body));
        return json(200, saved);
      },
    });
    const user = userEvent.setup();
    renderWithSWR(
      <WithHeader>
        <SettingsView />
      </WithHeader>,
    );

    const count = await screen.findByRole("group", { name: "枚数" });
    await waitFor(() => expect(count.querySelector('[aria-pressed="true"]')).toHaveTextContent("2"));

    await user.click(within(count).getByRole("button", { name: "4" }));
    await user.click(screen.getByRole("checkbox", { name: /完了時に短い音/ }));

    await waitFor(() => expect(saved).not.toBeNull(), { timeout: 3000 });
    // 続けて変えた分は 1 回にまとめて送る
    expect(fetchMock.mock.calls.filter(([, init]) => init?.method === "PUT")).toHaveLength(1);
    expect(saved).toMatchObject({ settings: { extra: "keep", generate: { n: 4 }, notify: { sound: true } } });
    expect(await screen.findByText("保存しました")).toBeInTheDocument();
    // 生成画面が読む控え
    expect(JSON.parse(localStorage.getItem(SETTINGS_CACHE_KEY) ?? "{}").generate.n).toBe(4);
  });

  it("すべて既定に戻す", async () => {
    let saved: { settings: Record<string, unknown> } | null = null;
    mockFetch({
      "GET /api/me/settings": () => json(200, { settings: { theme: "dark", generate: { n: 3 } } }),
      "GET /api/server/status": () => json(200, {}),
      "PUT /api/me/settings": (init) => {
        saved = JSON.parse(String(init?.body));
        return json(200, saved);
      },
    });
    const user = userEvent.setup();
    renderWithSWR(
      <WithHeader>
        <SettingsView />
      </WithHeader>,
    );
    const button = await screen.findByRole("button", { name: "すべて既定に戻す" });
    await waitFor(() => expect(button).toBeEnabled());
    await user.click(button);
    await waitFor(() => expect(saved).not.toBeNull(), { timeout: 3000 });
    expect(saved!.settings).toMatchObject({ theme: "os", generate: { n: 1, aspect: "ref" } });
  });

  it("保存に失敗したら消えない表示で知らせる", async () => {
    mockFetch({
      "GET /api/me/settings": () => json(200, { settings: {} }),
      "GET /api/server/status": () => json(200, {}),
      "PUT /api/me/settings": () => json(413, { error: { kind: "too_large", message: "x" } }),
    });
    const user = userEvent.setup();
    renderWithSWR(
      <WithHeader>
        <SettingsView />
      </WithHeader>,
    );
    await screen.findByRole("group", { name: "枚数" });
    await waitFor(() => expect(screen.getByRole("button", { name: "すべて既定に戻す" })).toBeEnabled());
    await user.click(screen.getByRole("button", { name: "3" }));
    expect(await screen.findByRole("alert", undefined, { timeout: 3000 })).toHaveTextContent("保存できませんでした");
  });
});
