import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { SWRConfig } from "swr";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { fetcher } from "@/lib/api";
import { FORM_STORAGE_KEY, DEFAULT_FORM } from "@/lib/persist";
import type { Job } from "@/lib/types";
import { GenerateScreen } from "./GenerateScreen";

vi.mock("next/navigation", () => ({
  useRouter: () => ({ replace: vi.fn(), push: vi.fn() }),
  useSearchParams: () => new URLSearchParams(),
  usePathname: () => "/",
}));

function json(body: unknown, status = 200) {
  return new Response(JSON.stringify(body), { status, headers: { "Content-Type": "application/json" } });
}

function job(patch: Partial<Job> = {}): Job {
  return {
    id: "job-1",
    kind: "generate",
    status: "queued",
    params: { prompt: "a cat", n: 2, size: "1024x1024" },
    ref_image_ids: [],
    progress: { done: 0, total: 2 },
    cancel_requested: false,
    error: null,
    result: null,
    images: [],
    queue: { position: 0, eta_seconds: 40 },
    created_at: "2026-11-09T05:00:00Z",
    started_at: null,
    finished_at: null,
    seconds: null,
    ...patch,
  };
}

const fetchMock = vi.fn<typeof fetch>();

function routes(extra: (url: string, init?: RequestInit) => Response | undefined = () => undefined) {
  fetchMock.mockImplementation(async (input, init) => {
    const url = String(input);
    const hit = extra(url, init);
    if (hit) return hit;
    if (url.startsWith("/api/server/status")) {
      return json({ state: "ready", model: "turbo", model_label: "Turbo 版", quant: "Q5_K_M", offload: null, started: null, served_models: [], queue_length: 0, defaults: { steps: 8, cfg_scale: 1 } });
    }
    if (url.startsWith("/api/jobs/queue")) return json({ length: 0, eta_seconds: 0, items: [] });
    if (url.startsWith("/api/jobs?")) return json({ items: [], next_cursor: null });
    return json({ error: { kind: "not_found", message: "" } }, 404);
  });
}

function renderScreen() {
  return render(
    <SWRConfig value={{ fetcher, provider: () => new Map(), dedupingInterval: 0 }}>
      <GenerateScreen />
    </SWRConfig>,
  );
}

describe("GenerateScreen", () => {
  beforeEach(() => {
    localStorage.clear();
    vi.stubGlobal("fetch", fetchMock);
  });

  afterEach(() => {
    fetchMock.mockReset();
    vi.unstubAllGlobals();
  });

  it("空のプロンプトでは送らず、欄のそばに理由を出す", async () => {
    routes();
    const user = userEvent.setup();
    renderScreen();
    await user.click(await screen.findByRole("button", { name: /生成する/ }));
    expect(await screen.findByText("プロンプトを入れてください。")).toBeInTheDocument();
    expect(screen.getByRole("textbox", { name: "プロンプト" })).toHaveAttribute("aria-invalid", "true");
    expect(fetchMock.mock.calls.some(([u]) => String(u) === "/api/jobs/generate")).toBe(false);
  });

  it("保存したプロンプトを戻し、送ると multipart で生成を受け付けて状態を出す", async () => {
    localStorage.setItem(FORM_STORAGE_KEY, JSON.stringify({ ...DEFAULT_FORM, prompt: "a cat" }));
    let sent: FormData | null = null;
    routes((url, init) => {
      if (url === "/api/jobs/generate") {
        sent = init?.body as FormData;
        return json({ job: job(), queue: { position: 0, eta_seconds: 40 } }, 201);
      }
    });
    const user = userEvent.setup();
    renderScreen();
    expect(await screen.findByRole("textbox", { name: "プロンプト" })).toHaveValue("a cat");

    // 枚数 2（PC の列とモバイルのシートの 2 か所にあるので、最初の方）
    await user.click(screen.getAllByRole("button", { name: "2", pressed: false })[0]);
    await user.click(screen.getByRole("button", { name: /生成する/ }));

    await waitFor(() => expect(sent).not.toBeNull());
    expect(sent!.get("prompt")).toBe("a cat");
    expect(sent!.get("n")).toBe("2");
    expect(sent!.get("size")).toBe("1024x1024");
    expect(await screen.findByText("次に始まります")).toBeInTheDocument();
    expect(JSON.parse(localStorage.getItem(FORM_STORAGE_KEY)!).currentJobId).toBe("job-1");
  });

  it("翻訳: 訳文を待って欄を置き換え、「戻す」で元に戻す", async () => {
    localStorage.setItem(FORM_STORAGE_KEY, JSON.stringify({ ...DEFAULT_FORM, prompt: "雨上がりの路地" }));
    let body: unknown = null;
    routes((url, init) => {
      if (url === "/api/jobs/translate") {
        body = JSON.parse(String(init?.body));
        const done = job({ id: "t-1", kind: "translate", status: "done", params: { text: "雨上がりの路地", target: "en" }, result: { text: "A rainy alley" } });
        return json({ job: done, queue: { position: 0, eta_seconds: 0 } }, 201);
      }
    });
    const user = userEvent.setup();
    renderScreen();
    const box = await screen.findByRole("textbox", { name: "プロンプト" });
    await user.click(screen.getByRole("button", { name: "日本語 → 英語" }));
    await waitFor(() => expect(box).toHaveValue("A rainy alley"));
    expect(body).toEqual({ text: "雨上がりの路地", target: "en" });
    // 元の日本語は prompt_ja として残す
    expect(JSON.parse(localStorage.getItem(FORM_STORAGE_KEY)!).promptJa).toBe("雨上がりの路地");

    await user.click(screen.getByRole("button", { name: "戻す" }));
    expect(box).toHaveValue("雨上がりの路地");
  });

  it("受付の失敗は消えない通知で、直し方の文言を出す", async () => {
    localStorage.setItem(FORM_STORAGE_KEY, JSON.stringify({ ...DEFAULT_FORM, prompt: "a cat" }));
    routes((url) => {
      if (url === "/api/jobs/generate") return json({ error: { kind: "queue_full", message: "5 件" } }, 429);
    });
    const user = userEvent.setup();
    renderScreen();
    await user.click(await screen.findByRole("button", { name: /生成する/ }));
    expect(await screen.findByRole("alert")).toHaveTextContent("待ち行列にあなたのジョブが 5 件あります");
  });

  it("幅・高さと 5 枚以上を詳細で入れると、プリセットの選択が外れ、その値で送る", async () => {
    localStorage.setItem(FORM_STORAGE_KEY, JSON.stringify({ ...DEFAULT_FORM, prompt: "a cat", aspect: "16:9", n: 2 }));
    let sent: FormData | null = null;
    routes((url, init) => {
      if (url === "/api/jobs/generate") {
        sent = init?.body as FormData;
        return json({ job: job(), queue: { position: 0, eta_seconds: 40 } }, 201);
      }
    });
    const user = userEvent.setup();
    renderScreen();
    const preset = (await screen.findAllByRole("button", { name: "16:9" }))[0];
    expect(preset).toHaveAttribute("aria-pressed", "true");

    await user.type(screen.getAllByLabelText("幅")[0], "1000");
    await user.type(screen.getAllByLabelText("高さ")[0], "640");
    expect(preset).toHaveAttribute("aria-pressed", "false");
    await user.type(screen.getAllByLabelText("枚数（5 枚以上）")[0], "8");
    expect(screen.getAllByRole("button", { name: "2" })[0]).toHaveAttribute("aria-pressed", "false");

    // 32 の倍数でなければ送らず、欄のそばに直し方を出す
    await user.click(screen.getByRole("button", { name: /生成する/ }));
    expect((await screen.findAllByText(/32 の倍数にしてください（例: 992）/))[0]).toBeInTheDocument();
    expect(sent).toBeNull();

    await user.clear(screen.getAllByLabelText("幅")[0]);
    await user.type(screen.getAllByLabelText("幅")[0], "1536");
    await user.click(screen.getByRole("button", { name: /生成する/ }));
    await waitFor(() => expect(sent).not.toBeNull());
    expect(sent!.get("size")).toBe("1536x640");
    expect(sent!.get("n")).toBe("8");
    expect(JSON.parse(localStorage.getItem(FORM_STORAGE_KEY)!)).toMatchObject({ width: "1536", height: "640", count: "8" });

    // プリセットを選び直すと、直接入れた幅・高さは外れる
    await user.click(preset);
    expect(preset).toHaveAttribute("aria-pressed", "true");
    expect(screen.getAllByLabelText("幅")[0]).toHaveValue("");
  });
});
