import { screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";
import { json, mockFetch, renderWithSWR } from "@/test/render";
import { ResetForm } from "./ResetForm";

const replace = vi.fn();
vi.mock("next/navigation", () => ({ useRouter: () => ({ replace, refresh: vi.fn() }) }));

const INFO = { email: "y@example.lan", expires_at: "2026-11-09T01:00:00Z" };

describe("ResetForm", () => {
  it("開いた時点で使えないリンクなら、やり直しへ", async () => {
    mockFetch({ "GET /api/auth/password/reset/old": () => json(400, { error: { kind: "token_invalid", message: "" } }) });
    renderWithSWR(<ResetForm token="old" />);
    expect(await screen.findByRole("alert")).toHaveTextContent("このリンクは使えません");
  });

  it("宛先のメールアドレスを出す", async () => {
    mockFetch({ "GET /api/auth/password/reset/t": () => json(200, INFO) });
    renderWithSWR(<ResetForm token="t" />);
    expect(await screen.findByText("y@example.lan")).toBeInTheDocument();
  });

  afterEach(() => {
    vi.unstubAllGlobals();
    replace.mockReset();
  });

  it("一致しないときは確認の欄のそばに出す", async () => {
    const fetchMock = mockFetch({ "GET /api/auth/password/reset/t": () => json(200, INFO) });
    const user = userEvent.setup();
    renderWithSWR(<ResetForm token="t" />);
    await user.type(screen.getByLabelText("新しいパスワード"), "abcdefghijkl");
    await user.type(screen.getByLabelText("もう一度"), "abcdefghijkx");
    await user.click(screen.getByRole("button", { name: "パスワードを変える" }));
    expect(screen.getByText("2 つのパスワードが一致しません。")).toBeInTheDocument();
    expect(screen.getByLabelText("もう一度")).toHaveFocus();
    expect(fetchMock.mock.calls.filter(([, i]) => i?.method === "POST")).toHaveLength(0);
  });

  it("使えないリンクなら、やり直しへ誘導する", async () => {
    mockFetch({
      "GET /api/auth/password/reset/t": () => json(200, INFO),
      "POST /api/auth/password/reset": () => json(400, { error: { kind: "token_invalid", message: "" } }),
    });
    const user = userEvent.setup();
    renderWithSWR(<ResetForm token="t" />);
    await user.type(screen.getByLabelText("新しいパスワード"), "abcdefghijkl");
    await user.type(screen.getByLabelText("もう一度"), "abcdefghijkl");
    await user.click(screen.getByRole("button", { name: "パスワードを変える" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("このリンクは使えません");
    expect(screen.getByRole("link", { name: "再設定をやり直す" })).toHaveAttribute("href", "/password/forgot");
  });

  it("変えたらログイン画面へ（ほかのセッションを切るかを送る）", async () => {
    const fetchMock = mockFetch({
      "GET /api/auth/password/reset/tok": () => json(200, INFO),
      "POST /api/auth/password/reset": () => json(200, { ok: true }),
    });
    const user = userEvent.setup();
    renderWithSWR(<ResetForm token="tok" />);
    await user.type(screen.getByLabelText("新しいパスワード"), "abcdefghijkl");
    await user.type(screen.getByLabelText("もう一度"), "abcdefghijkl");
    await user.click(screen.getByRole("checkbox"));
    await user.click(screen.getByRole("button", { name: "パスワードを変える" }));
    await vi.waitFor(() => expect(replace).toHaveBeenCalledWith("/login?result=password_reset"));
    expect(JSON.parse(String(fetchMock.mock.calls.find(([, i]) => i?.method === "POST")?.[1]?.body))).toEqual({
      token: "tok",
      password: "abcdefghijkl",
      revoke_other_sessions: false,
    });
  });
});
