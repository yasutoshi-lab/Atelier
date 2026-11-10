import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { json, mockFetch } from "@/test/render";
import { navigation } from "../../_lib/auth";
import { LoginForm } from "./LoginForm";

const replace = vi.fn();
vi.mock("next/navigation", () => ({ useRouter: () => ({ replace, refresh: vi.fn(), push: vi.fn() }) }));

describe("LoginForm", () => {
  let assign: ReturnType<typeof vi.spyOn>;
  beforeEach(() => {
    assign = vi.spyOn(navigation, "assign").mockImplementation(() => {});
  });
  afterEach(() => {
    vi.unstubAllGlobals();
    vi.restoreAllMocks();
    replace.mockReset();
  });

  it("登録されていない: GitHub のユーザー名つきの alert", () => {
    render(<LoginForm next="/" result="not_registered" githubLogin="octocat" />);
    const alert = screen.getByRole("alert");
    expect(alert).toHaveTextContent(
      "この GitHub アカウント（octocat）は、このサーバーの利用者として登録されていません。管理者に連絡してください。",
    );
  });

  it("キャンセルは status（赤くしない）、届かないはパスワードを案内する", () => {
    const { rerender } = render(<LoginForm next="/" result="github_cancelled" />);
    expect(screen.getByRole("status")).toHaveTextContent("GitHub でのログインを取りやめました。");
    rerender(<LoginForm next="/" result="github_unreachable" />);
    expect(screen.getByRole("alert")).toHaveTextContent("下のメールアドレスでもログインできます");
    rerender(<LoginForm next="/" result="account_disabled" />);
    expect(screen.getByRole("alert")).toHaveTextContent("このアカウントは無効になっています");
    rerender(<LoginForm next="/" result="invalid_state" />);
    expect(screen.getByRole("alert")).toHaveTextContent("ログインをやり直してください。");
  });

  it("GitHub で続ける: next と「このブラウザで保つ」を start に渡す", async () => {
    const user = userEvent.setup();
    render(<LoginForm next="/jobs" result={null} />);
    await user.click(screen.getByRole("checkbox", { name: "このブラウザで保つ（30 日）" }));
    await user.click(screen.getByRole("button", { name: /GitHub で続ける/ }));
    expect(assign).toHaveBeenCalledWith("/api/auth/github/start?next=%2Fjobs&remember=1");
  });

  it("空のまま送ると欄のそばにエラーを出し、送らない", async () => {
    const fetchMock = mockFetch({});
    const user = userEvent.setup();
    render(<LoginForm next="/" result={null} />);
    await user.click(screen.getByRole("button", { name: "ログイン" }));
    expect(screen.getByLabelText("メールアドレス")).toHaveAttribute("aria-invalid", "true");
    expect(screen.getByText("メールアドレスを入れてください。")).toBeInTheDocument();
    expect(screen.getByText("パスワードを入れてください。")).toBeInTheDocument();
    expect(screen.getByLabelText("メールアドレス")).toHaveFocus();
    expect(fetchMock).not.toHaveBeenCalled();
  });

  it("失敗は 1 種類の文。値は消さない", async () => {
    mockFetch({ "POST /api/auth/login": () => json(401, { error: { kind: "invalid_credentials", message: "x" } }) });
    const user = userEvent.setup();
    render(<LoginForm next="/" result={null} />);
    await user.type(screen.getByLabelText("メールアドレス"), "a@example.lan");
    await user.type(screen.getByLabelText("パスワード"), "wrong-password");
    await user.click(screen.getByRole("button", { name: "ログイン" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("メールアドレスかパスワードが違います。");
    expect(screen.getByLabelText("メールアドレス")).toHaveValue("a@example.lan");
  });

  it("成功したら next へ。パスワードの変更が要るならアカウントへ", async () => {
    const fetchMock = mockFetch({
      "POST /api/auth/login": () => json(200, { user: { must_change_password: false }, session: {}, next: "/" }),
    });
    const user = userEvent.setup();
    render(<LoginForm next="/library" result={null} />);
    await user.type(screen.getByLabelText("メールアドレス"), "a@example.lan");
    await user.type(screen.getByLabelText("パスワード"), "correct horse battery");
    await user.click(screen.getByRole("checkbox"));
    await user.click(screen.getByRole("button", { name: "ログイン" }));
    await vi.waitFor(() => expect(replace).toHaveBeenCalledWith("/library"));
    expect(JSON.parse(String(fetchMock.mock.calls[0][1]?.body))).toEqual({
      email: "a@example.lan",
      password: "correct horse battery",
      remember: true,
    });

  });

  it("一時パスワードでログインしたらアカウントでパスワードを変えてもらう", async () => {
    mockFetch({ "POST /api/auth/login": () => json(200, { user: { must_change_password: true }, session: {}, next: "/" }) });
    const user = userEvent.setup();
    render(<LoginForm next="/" result={null} />);
    await user.type(screen.getByLabelText("メールアドレス"), "a@example.lan");
    await user.type(screen.getByLabelText("パスワード"), "temporary-pass");
    await user.click(screen.getByRole("button", { name: "ログイン" }));
    await vi.waitFor(() => expect(replace).toHaveBeenCalledWith("/account?password=required"));
  });

  it("パスワードを表示に切り替えられる", async () => {
    const user = userEvent.setup();
    render(<LoginForm next="/" result={null} />);
    const input = screen.getByLabelText("パスワード");
    expect(input).toHaveAttribute("type", "password");
    await user.click(screen.getByRole("button", { name: "パスワードを表示" }));
    expect(input).toHaveAttribute("type", "text");
  });
});
