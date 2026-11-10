import { describe, expect, it } from "vitest";
import type { AdminUser } from "@/lib/types";
import { shortInvitePath } from "./AccessTab";
import { listFrom } from "./list";
import { filterUsers } from "./UsersTab";

const u = (over: Partial<AdminUser>): AdminUser => ({
  id: "1",
  display_name: "利用者 A",
  email: null,
  role: "user",
  github: null,
  has_password: false,
  must_change_password: false,
  disabled: false,
  disabled_at: null,
  created_at: "2026-11-01T00:00:00Z",
  last_login_at: null,
  usage_today: 0,
  ...over,
});

describe("admin", () => {
  it("利用者を名前・GitHub のユーザー名・メールで探す", () => {
    const users = [
      u({ id: "1", github: { login: "octocat", avatar_url: null } }),
      u({ id: "2", display_name: "利用者 B", email: "b@x.lan" }),
    ];
    expect(filterUsers(users, "OCTO").map((x) => x.id)).toEqual(["1"]);
    expect(filterUsers(users, "b@x").map((x) => x.id)).toEqual(["2"]);
    expect(filterUsers(users, " ")).toHaveLength(2);
  });

  it("招待の短い形", () => {
    expect(shortInvitePath("7f3kabcdefghq2")).toBe("/invite/7f3k…q2");
    expect(shortInvitePath("short")).toBe("/invite/short");
  });

  it("一覧の応答の包みを外す", () => {
    expect(listFrom({ users: [1] }, "users")).toEqual([1]);
    expect(listFrom({ entries: [3] }, "entries")).toEqual([3]);
    expect(listFrom(undefined, "users")).toEqual([]);
  });
});
