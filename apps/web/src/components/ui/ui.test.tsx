import { fireEvent, render, screen } from "@testing-library/react";
import { useState } from "react";
import { describe, expect, it } from "vitest";
import { Notice, Progress, Tabs } from "./index";

describe("ui", () => {
  it("Notice: エラーは role=alert、ほかは role=status", () => {
    render(
      <>
        <Notice tone="err">VRAM が足りませんでした。</Notice>
        <Notice tone="ok">保存しました。</Notice>
      </>,
    );
    expect(screen.getByRole("alert")).toHaveTextContent("VRAM");
    expect(screen.getByRole("status")).toHaveTextContent("保存しました");
  });

  it("Progress: 値を 0〜100 に丸めて aria に出す", () => {
    render(<Progress value={0.42} label="2 枚中 1 枚目" />);
    expect(screen.getByRole("progressbar", { name: "2 枚中 1 枚目" })).toHaveAttribute("aria-valuenow", "42");
  });

  it("Tabs: ←→ で選択が移る", () => {
    function Demo() {
      const [tab, setTab] = useState<"users" | "queue">("users");
      return (
        <Tabs
          label="管理"
          idPrefix="admin"
          items={[
            { value: "users", label: "利用者" },
            { value: "queue", label: "待ち行列" },
          ]}
          value={tab}
          onChange={setTab}
        />
      );
    }
    render(<Demo />);
    fireEvent.keyDown(screen.getByRole("tab", { name: "利用者" }), { key: "ArrowRight" });
    expect(screen.getByRole("tab", { name: "待ち行列" })).toHaveAttribute("aria-selected", "true");
  });
});
