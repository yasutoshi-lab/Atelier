import { describe, expect, it } from "vitest";
import { FORM_STORAGE_KEY } from "@/lib/persist";
import {
  cacheSettings,
  DEFAULT_SETTINGS,
  generateDefaults,
  isFirstGenerate,
  parseSettings,
  settingsBody,
  updateSettings,
} from "./settings";

function memoryStorage() {
  const m = new Map<string, string>();
  return {
    getItem: (k: string) => m.get(k) ?? null,
    setItem: (k: string, v: string) => void m.set(k, v),
    removeItem: (k: string) => void m.delete(k),
  } as Storage;
}

describe("設定の形", () => {
  it("空・壊れた値は既定", () => {
    expect(parseSettings(undefined)).toEqual(DEFAULT_SETTINGS);
    expect(parseSettings({ theme: "pink", generate: { n: 9, aspect: "2:1" }, library: { columns: 5 } })).toEqual(DEFAULT_SETTINGS);
  });

  it("保存した値を読む", () => {
    const s = parseSettings({ theme: "dark", generate: { aspect: "16:9", n: 3, open_details: true }, notify: { sound: true } });
    expect(s.theme).toBe("dark");
    expect(s.generate).toMatchObject({ aspect: "16:9", n: 3, open_details: true, use_model_defaults: true });
    expect(s.notify).toEqual({ in_app: true, browser: false, sound: true });
  });

  it("PUT の本文は知らない項目を残す（Backend は丸ごと置き換える）", () => {
    const next = updateSettings(DEFAULT_SETTINGS, "generate", { n: 4 });
    expect(next.generate.n).toBe(4);
    expect(next.generate.aspect).toBe(DEFAULT_SETTINGS.generate.aspect);
    const body = settingsBody(next, { future_key: 1, theme: "light" });
    expect(body.settings).toMatchObject({ future_key: 1, theme: "os", generate: { n: 4 } });
  });

  it("生成画面の既定値は端末の控えから読む", () => {
    const store = memoryStorage();
    expect(generateDefaults(store)).toEqual({ aspect: "ref", n: 1 });
    cacheSettings(updateSettings(DEFAULT_SETTINGS, "generate", { aspect: "3:4", n: 2 }), store);
    expect(generateDefaults(store)).toEqual({ aspect: "3:4", n: 2 });
    expect(isFirstGenerate(store)).toBe(true);
    store.setItem(FORM_STORAGE_KEY, "{}");
    expect(isFirstGenerate(store)).toBe(false);
  });
});
