import { screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";
import { json, mockFetch, renderWithSWR } from "@/test/render";
import { SignupForm, validateSignup } from "./SignupForm";

const replace = vi.fn();
vi.mock("next/navigation", () => ({ useRouter: () => ({ replace, refresh: vi.fn() }) }));

const INFO = {
  github: { login: "octocat", name: "Octocat Mock", avatar_url: null },
  emails: ["y1@example.lan", "y2@example.lan"],
  display_name: "利用者 Y",
  access: "allowlist",
};

describe("validateSignup", () => {
  it("表示名が空・同意が足りない", () => {
    expect(validateSignup({ displayName: "", agreeLicense: true, agreeResponsibility: true })).toEqual({
      displayName: "表示名を入れてください。",
    });
    expect(validateSignup({ displayName: "Y", agreeLicense: true, agreeResponsibility: false }).agree).toMatch(/2 つ/);
    expect(validateSignup({ displayName: "Y", agreeLicense: true, agreeResponsibility: true })).toEqual({});
  });
});

describe("SignupForm", () => {
  afterEach(() => {
    vi.unstubAllGlobals();
    replace.mockReset();
  });

  it("GitHub の情報を出し、同意なしでは送らない", async () => {
    const fetchMock = mockFetch({ "GET /api/auth/signup": () => json(200, INFO) });
    const user = userEvent.setup();
    renderWithSWR(<SignupForm next="/" />);
    expect(await screen.findByText("octocat")).toBeInTheDocument();
    expect(screen.getByText("許可一覧に登録済み")).toBeInTheDocument();
    expect(screen.getByLabelText("表示名")).toHaveValue("利用者 Y");
    expect(screen.getByRole("radio", { name: "y1@example.lan" })).toBeChecked();

    await user.click(screen.getByRole("button", { name: "登録してはじめる" }));
    expect(screen.getByText("登録するには、2 つの条件に同意してください。")).toBeInTheDocument();
    expect(fetchMock).toHaveBeenCalledTimes(1);
  });

  it("同意して送ると登録し、next へ", async () => {
    const fetchMock = mockFetch({
      "GET /api/auth/signup": () => json(200, INFO),
      "POST /api/auth/signup": () => json(201, { user: {}, session: {}, next: "/" }),
    });
    const user = userEvent.setup();
    renderWithSWR(<SignupForm next="/" />);
    await screen.findByText("octocat");
    await user.click(screen.getByRole("radio", { name: "y2@example.lan" }));
    for (const box of screen.getAllByRole("checkbox")) await user.click(box);
    await user.click(screen.getByRole("button", { name: "登録してはじめる" }));
    await vi.waitFor(() => expect(replace).toHaveBeenCalledWith("/"));
    const body = JSON.parse(String(fetchMock.mock.calls[1][1]?.body));
    expect(body).toEqual({
      display_name: "利用者 Y",
      email: "y2@example.lan",
      agree_license: true,
      agree_responsibility: true,
    });
  });

  it("一時 Cookie が切れていたらログインへ戻す案内", async () => {
    mockFetch({ "GET /api/auth/signup": () => json(401, { error: { kind: "signup_expired", message: "" } }) });
    renderWithSWR(<SignupForm next="/" />);
    expect(await screen.findByRole("alert")).toHaveTextContent("登録の手続きの期限が切れました");
    expect(screen.getByRole("link", { name: "ログインに戻る" })).toHaveAttribute("href", "/login");
  });
});
