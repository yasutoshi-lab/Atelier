import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";
import { json, mockFetch } from "@/test/render";
import { ForgotForm, forgotModeFrom } from "./ForgotForm";

describe("forgotModeFrom", () => {
  it("メールを送れない構成なら noMail", () => {
    expect(forgotModeFrom(undefined)).toBe("sent");
    expect(forgotModeFrom({ delivery: "email" })).toBe("sent");
    expect(forgotModeFrom({ delivery: "none" })).toBe("noMail");
  });
});

describe("ForgotForm", () => {
  afterEach(() => vi.unstubAllGlobals());

  it("送ったら「送りました」（登録の有無で変えない）", async () => {
    mockFetch({ "POST /api/auth/password/forgot": () => json(200, { delivery: "email" }) });
    const user = userEvent.setup();
    render(<ForgotForm />);
    await user.type(screen.getByLabelText("メールアドレス"), "who@example.lan");
    await user.click(screen.getByRole("button", { name: "再設定のリンクを送る" }));
    expect(await screen.findByRole("status")).toHaveTextContent("送りました");
  });

  it("メールなしなら管理者に連絡", async () => {
    mockFetch({ "POST /api/auth/password/forgot": () => json(200, { delivery: "none" }) });
    const user = userEvent.setup();
    render(<ForgotForm />);
    await user.type(screen.getByLabelText("メールアドレス"), "who@example.lan");
    await user.click(screen.getByRole("button", { name: "再設定のリンクを送る" }));
    expect(await screen.findByText("このサーバーはメールを送れません")).toBeInTheDocument();
  });
});
