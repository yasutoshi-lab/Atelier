import { fireEvent, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { useState } from "react";
import { describe, expect, it, vi } from "vitest";
import { Fullscreen, type FullscreenImage } from "./Fullscreen";

const IMAGES: FullscreenImage[] = [
  { src: "/a.png", alt: "画像 A", label: "結果 01" },
  { src: "/b.png", alt: "画像 B", label: "結果 02" },
  { src: "/c.png", alt: "画像 C" },
];

function Harness({ start = 0, onClose = () => {} }: { start?: number | null; onClose?: () => void }) {
  const [index, setIndex] = useState<number | null>(start);
  return (
    <Fullscreen
      images={IMAGES}
      index={index}
      onIndex={setIndex}
      onClose={() => {
        setIndex(null);
        onClose();
      }}
    />
  );
}

describe("Fullscreen", () => {
  it("開いた画像・位置・名前を出し、‹ › と ←→ キーで前後へ移る", async () => {
    const user = userEvent.setup();
    render(<Harness />);
    expect(screen.getByRole("img", { name: "画像 A", hidden: true })).toHaveAttribute("src", "/a.png");
    expect(screen.getByText("1 / 3")).toBeInTheDocument();
    expect(screen.getByText("結果 01")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "前の画像", hidden: true })).toBeDisabled();

    await user.click(screen.getByRole("button", { name: "次の画像", hidden: true }));
    expect(screen.getByText("2 / 3")).toBeInTheDocument();

    fireEvent.keyDown(screen.getByTestId("fullscreen"), { key: "ArrowRight" });
    expect(screen.getByText("3 / 3")).toBeInTheDocument();
    // 名前が無ければ alt を出す
    expect(screen.getByText("画像 C")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "次の画像", hidden: true })).toBeDisabled();

    fireEvent.keyDown(screen.getByTestId("fullscreen"), { key: "ArrowLeft" });
    expect(screen.getByText("2 / 3")).toBeInTheDocument();
  });

  it("「閉じる」と画像の外のクリックで閉じ、画像のクリックでは閉じない", async () => {
    const user = userEvent.setup();
    const onClose = vi.fn();
    const { rerender } = render(<Harness onClose={onClose} />);
    await user.click(screen.getByRole("img", { name: "画像 A", hidden: true }));
    expect(onClose).not.toHaveBeenCalled();
    await user.click(screen.getByRole("button", { name: "閉じる", hidden: true }));
    expect(onClose).toHaveBeenCalledTimes(1);

    rerender(<Harness key="again" onClose={onClose} />);
    fireEvent.click(screen.getByTestId("fullscreen"));
    expect(onClose).toHaveBeenCalledTimes(2);
  });

  it("←→ キーを外側（拡大表示の <dialog>）へ伝えない", () => {
    const outer = vi.fn();
    render(
      <div onKeyDown={outer}>
        <Harness />
      </div>,
    );
    fireEvent.keyDown(screen.getByTestId("fullscreen"), { key: "ArrowRight" });
    expect(outer).not.toHaveBeenCalled();
  });

  it("1 枚だけなら ‹ › と位置を出さず、index が null なら中身を出さない", () => {
    const { rerender } = render(<Fullscreen images={IMAGES.slice(0, 1)} index={0} onIndex={() => {}} onClose={() => {}} />);
    expect(screen.queryByRole("button", { name: "次の画像", hidden: true })).toBeNull();
    expect(screen.queryByText("1 / 1")).toBeNull();
    rerender(<Fullscreen images={IMAGES} index={null} onIndex={() => {}} onClose={() => {}} />);
    expect(screen.queryByRole("img", { hidden: true })).toBeNull();
  });
});
