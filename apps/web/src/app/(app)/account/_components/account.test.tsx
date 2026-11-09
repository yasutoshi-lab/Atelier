import { screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";
import { json, mockFetch, renderWithSWR } from "@/test/render";
import { AccountView, initialFlash } from "./AccountView";
import { normalizeSessions } from "./SessionsSection";

const replace = vi.fn();
vi.mock("next/navigation", () => ({ useRouter: () => ({ replace, refresh: vi.fn() }) }));

const FLASH = { passwordRequired: false, result: null };
const ME = {
  user: {
    id: "u1",
    display_name: "利用者 Y",
    email: "y@example.lan",
    role: "admin",
    github: { login: "octocat", avatar_url: null },
    has_password: true,
    must_change_password: false,
    disabled: false,
    created_at: "2026-11-01T00:00:00Z",
    last_login_at: null,
  },
  role: "admin",
  session: { id: "s1", expires_at: new Date(Date.now() + 3600_000).toISOString(), remember: false, reauth_at: null },
  usage: { today: 12, week: 58, daily_limit: null, weekly_limit: 100 },
};
const SESSIONS = [
  { id: "s2", device: "Safari · iOS", user_agent: null, ip: "192.168.1.57", created_at: "", last_used_at: "2026-11-09T00:12:00Z", expires_at: "", remember: true, current: false },
  { id: "s1", device: "Chrome · macOS", user_agent: null, ip: "192.168.1.24", created_at: "", last_used_at: "2026-11-09T05:00:00Z", expires_at: "", remember: false, current: true },
];

describe("account", () => {
  afterEach(() => {
    vi.unstubAllGlobals();
    replace.mockReset();
  });

  it("知らせの初期値", () => {
    expect(initialFlash(FLASH)).toBeNull();
    expect(initialFlash({ ...FLASH, passwordRequired: true })?.tone).toBe("warn");
    expect(initialFlash(FLASH, true)?.tone).toBe("warn");
    expect(initialFlash({ ...FLASH, result: "reauthed" })).toMatchObject({ tone: "ok" });
    expect(initialFlash({ ...FLASH, result: "github_mismatch" })).toMatchObject({ tone: "err" });
  });

  it("セッションは今のものが先頭", () => {
    expect(normalizeSessions({ sessions: SESSIONS }).map((s) => s.id)).toEqual(["s1", "s2"]);
  });

  it("セッションの一覧を出し、1 つ切れる", async () => {
    const fetchMock = mockFetch({
      "GET /api/me": () => json(200, ME),
      "GET /api/me/sessions": () => json(200, { sessions: SESSIONS }),
      "DELETE /api/me/sessions/s2": () => json(200, { revoked: 1, signed_out: false }),
    });
    const user = userEvent.setup();
    renderWithSWR(<AccountView flash={FLASH} />);
    const table = await screen.findByRole("table");
    const rows = within(table).getAllByRole("row");
    expect(rows[1]).toHaveTextContent("Chrome · macOS");
    expect(rows[1]).toHaveTextContent("このセッション");
    await user.click(screen.getByRole("button", { name: "Safari · iOS（192.168.1.57）のセッションを切る" }));
    expect(await screen.findByText("Safari · iOS のセッションを切りました。")).toBeInTheDocument();
    expect(fetchMock.mock.calls.some(([u, i]) => u === "/api/me/sessions/s2" && i?.method === "DELETE")).toBe(true);
  });

  it("403 reauth_required ならパスワードで本人確認してからやり直す", async () => {
    let reauthed = false;
    const fetchMock = mockFetch({
      "GET /api/me": () => json(200, ME),
      "GET /api/me/sessions": () => json(200, { sessions: SESSIONS }),
      "POST /api/me/sessions/revoke-others": () =>
        reauthed
          ? json(200, { revoked: 1, signed_out: false })
          : json(403, { error: { kind: "reauth_required", message: "", methods: ["github", "password"] } }),
      "POST /api/auth/reauth": () => {
        reauthed = true;
        return json(200, { session: {} });
      },
    });
    const user = userEvent.setup();
    renderWithSWR(<AccountView flash={FLASH} />);
    await user.click(await screen.findByRole("button", { name: "このセッション以外を切る" }));
    await user.type(await screen.findByLabelText("今のパスワード"), "my-password-123");
    await user.click(screen.getByRole("button", { name: "確認する" }));
    expect(await screen.findByText("このセッション以外を切りました。")).toBeInTheDocument();
    const revokes = fetchMock.mock.calls.filter(([u]) => u === "/api/me/sessions/revoke-others");
    expect(revokes).toHaveLength(2);
  });

  it("ログアウトしたらログイン画面へ", async () => {
    mockFetch({
      "GET /api/me": () => json(200, ME),
      "GET /api/me/sessions": () => json(200, { sessions: SESSIONS }),
      "POST /api/auth/logout": () => json(204, undefined),
    });
    const user = userEvent.setup();
    renderWithSWR(<AccountView flash={FLASH} />);
    await user.click(await screen.findByRole("button", { name: "ログアウト" }));
    await vi.waitFor(() => expect(replace).toHaveBeenCalledWith("/login?result=logged_out"));
  });
});
