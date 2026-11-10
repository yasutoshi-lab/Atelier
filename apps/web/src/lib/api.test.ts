import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { api, ApiError, browserNavigation, kindFromStatus } from "./api";

function jsonResponse(status: number, body: unknown) {
  return new Response(JSON.stringify(body), {
    status,
    headers: { "Content-Type": "application/json" },
  });
}

describe("api", () => {
  const fetchMock = vi.fn<typeof fetch>();
  let assign: ReturnType<typeof vi.spyOn>;

  beforeEach(() => {
    vi.stubGlobal("fetch", fetchMock);
    assign = vi.spyOn(browserNavigation, "assign").mockImplementation(() => {});
    window.history.pushState({}, "", "/jobs?status=done");
  });

  afterEach(() => {
    fetchMock.mockReset();
    vi.unstubAllGlobals();
    vi.restoreAllMocks();
  });

  it("同一オリジンの /api へ same-origin・JSON で送り、JSON を返す", async () => {
    fetchMock.mockResolvedValue(jsonResponse(200, { ok: true }));
    const result = await api<{ ok: boolean }>("/api/me/settings", { method: "PUT", json: { theme: "dark" } });

    expect(result).toEqual({ ok: true });
    const [url, init] = fetchMock.mock.calls[0];
    expect(url).toBe("/api/me/settings");
    expect(init?.credentials).toBe("same-origin");
    expect(init?.body).toBe('{"theme":"dark"}');
    expect(new Headers(init?.headers).get("Content-Type")).toBe("application/json");
  });

  it("204 は undefined を返す", async () => {
    fetchMock.mockResolvedValue(new Response(null, { status: 204 }));
    await expect(api("/api/auth/logout", { method: "POST" })).resolves.toBeUndefined();
  });

  it("エラーの本文を ApiError（status・kind・message）にする", async () => {
    fetchMock.mockResolvedValue(
      jsonResponse(507, { error: { kind: "vram", message: "CUDA out of memory" } }),
    );
    const err = await api("/api/jobs/generate", { method: "POST" }).catch((e: unknown) => e);

    expect(err).toBeInstanceOf(ApiError);
    expect(err).toMatchObject({ status: 507, kind: "vram", message: "CUDA out of memory" });
    expect(assign).not.toHaveBeenCalled();
  });

  it("422 の欄ごとの理由を fields に入れる", async () => {
    fetchMock.mockResolvedValue(
      jsonResponse(422, {
        error: { kind: "invalid", message: "email: bad", fields: [{ loc: ["email"], message: "bad" }] },
      }),
    );
    await expect(api("/api/auth/login", { method: "POST", json: {} })).rejects.toMatchObject({
      kind: "invalid",
      fields: [{ loc: ["email"], message: "bad" }],
    });
  });

  it("本文が決まりの形でなければステータスから kind を決める", async () => {
    fetchMock.mockResolvedValue(new Response("<html>Bad Gateway</html>", { status: 502 }));
    await expect(api("/api/server/status")).rejects.toMatchObject({ status: 502, kind: "server_stopped" });
  });

  it("通信できなければ status 0 の ApiError", async () => {
    fetchMock.mockRejectedValue(new TypeError("Failed to fetch"));
    await expect(api("/api/me")).rejects.toMatchObject({ status: 0, kind: "network" });
  });

  it("401 は今のパスを next に付けてログインへ送る", async () => {
    fetchMock.mockResolvedValue(
      jsonResponse(401, { error: { kind: "unauthenticated", message: "" } }),
    );
    await expect(api("/api/me")).rejects.toMatchObject({ status: 401, kind: "unauthenticated" });
    expect(assign).toHaveBeenCalledWith("/login?next=%2Fjobs%3Fstatus%3Ddone");
  });

  it("/api/auth/* の 401（ログインの失敗）ではログインへ送らない", async () => {
    fetchMock.mockResolvedValue(
      jsonResponse(401, { error: { kind: "unauthenticated", message: "" } }),
    );
    await expect(api("/api/auth/login", { method: "POST", json: {} })).rejects.toBeInstanceOf(ApiError);
    expect(assign).not.toHaveBeenCalled();
  });

  it("redirectOn401: false なら送らない", async () => {
    fetchMock.mockResolvedValue(jsonResponse(401, {}));
    await expect(api("/api/me", { redirectOn401: false })).rejects.toBeInstanceOf(ApiError);
    expect(assign).not.toHaveBeenCalled();
  });

  it("ログイン系の画面にいるときは 401 でも送らない（ループを防ぐ）", async () => {
    window.history.pushState({}, "", "/login?next=%2F");
    fetchMock.mockResolvedValue(jsonResponse(401, {}));
    await expect(api("/api/me")).rejects.toBeInstanceOf(ApiError);
    expect(assign).not.toHaveBeenCalled();
  });
});

describe("kindFromStatus", () => {
  it.each([
    [401, "unauthenticated"],
    [403, "forbidden"],
    [404, "not_found"],
    [422, "invalid"],
    [507, "vram"],
    [504, "timeout"],
    [503, "server_stopped"],
    [500, "unknown"],
  ])("%i → %s", (status, kind) => {
    expect(kindFromStatus(status)).toBe(kind);
  });
});
