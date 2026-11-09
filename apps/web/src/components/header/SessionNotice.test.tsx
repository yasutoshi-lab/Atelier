import { screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";
import { json, mockFetch, renderWithSWR } from "@/test/render";
import { msLeft, SessionNotice, sessionNoticeText } from "./SessionNotice";

function me(expiresInMs: number) {
  return {
    user: { id: "u", display_name: "Y", role: "user" },
    session: { expires_at: new Date(Date.now() + expiresInMs).toISOString() },
  };
}

describe("SessionNotice", () => {
  afterEach(() => vi.unstubAllGlobals());

  it("残り時間と文", () => {
    expect(msLeft(undefined, 0)).toBeNull();
    expect(msLeft("1970-01-01T00:05:00Z", 0)).toBe(300_000);
    expect(sessionNoticeText(4 * 60_000 + 1)).toBe("ログインはあと 5 分で切れます。入力中の内容はこのブラウザに残ります。");
  });

  it("5 分より前は出さない", async () => {
    const fetchMock = mockFetch({ "GET /api/me": () => json(200, me(30 * 60_000)) });
    renderWithSWR(<SessionNotice />);
    await vi.waitFor(() => expect(fetchMock).toHaveBeenCalled());
    expect(screen.queryByRole("button", { name: "続ける" })).toBeNull();
  });

  it("5 分以内なら帯を出し、「続ける」で延ばす", async () => {
    let expires = 4 * 60_000;
    const fetchMock = mockFetch({
      "GET /api/me": () => json(200, me(expires)),
      "POST /api/auth/extend": () => {
        expires = 12 * 3600_000;
        return json(200, {});
      },
    });
    const user = userEvent.setup();
    renderWithSWR(<SessionNotice />);
    expect(await screen.findByText(/ログインはあと 4 分で切れます/)).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "続ける" }));
    await vi.waitFor(() => expect(screen.queryByRole("button", { name: "続ける" })).toBeNull());
    expect(fetchMock.mock.calls.some(([u, i]) => u === "/api/auth/extend" && i?.method === "POST")).toBe(true);
  });
});
