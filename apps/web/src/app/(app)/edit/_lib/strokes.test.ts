import { describe, expect, it, vi } from "vitest";
import {
  brushWidth,
  drawStrokes,
  hasStrokes,
  MARK_COLOR,
  strokesToPng,
  toImagePoint,
  VIEW_RESET,
  zoomView,
  type CanvasLike,
  type Stroke,
  type StrokeContext,
} from "./strokes";

/** 呼ばれた順に記録する 2D コンテキスト */
function fakeContext() {
  const calls: Array<[string, ...unknown[]]> = [];
  const ctx = {
    strokeStyle: "",
    fillStyle: "",
    lineWidth: 0,
    lineCap: "butt",
    lineJoin: "miter",
    globalCompositeOperation: "source-over",
  } as StrokeContext;
  for (const name of ["clearRect", "beginPath", "moveTo", "lineTo", "arc", "stroke", "fill", "fillRect"] as const) {
    (ctx as unknown as Record<string, unknown>)[name] = (...args: unknown[]) => {
      const snapshot = name === "stroke" || name === "fill" ? [ctx.strokeStyle, ctx.fillStyle, ctx.lineWidth] : [];
      calls.push([name, ...args, ...snapshot]);
    };
  }
  return { ctx, calls };
}

function fakeCanvas(ctx: StrokeContext) {
  const made: Array<{ width: number; height: number; type?: string }> = [];
  const create = (w: number, h: number): CanvasLike => {
    const c = {
      width: w,
      height: h,
      getContext: () => ctx,
      toBlob: (cb: (b: Blob | null) => void, type?: string) => {
        made.push({ width: c.width, height: c.height, type });
        cb(new Blob(["png"], { type: type ?? "" }));
      },
    };
    return c;
  };
  return { create, made };
}

const LINE: Stroke = { width: 17, points: [[10, 20], [30, 40], [50, 45]] };
const DOT: Stroke = { width: 10, points: [[100, 100]] };

describe("印のストローク → 透過 PNG", () => {
  it("元画像と同じ大きさの PNG を作り、背景は塗らずに赤い線だけを描く", async () => {
    const { ctx, calls } = fakeContext();
    const { create, made } = fakeCanvas(ctx);
    const blob = await strokesToPng([LINE, DOT], 896, 1184, create);
    expect(blob?.type).toBe("image/png");
    expect(made).toEqual([{ width: 896, height: 1184, type: "image/png" }]);
    // 最初に全体を消す（透過のまま）。塗りつぶしの fillRect は使わない
    expect(calls[0]).toEqual(["clearRect", 0, 0, 896, 1184]);
    expect(calls.some(([n]) => n === "fillRect")).toBe(false);
    // 線: moveTo → lineTo ×2 → stroke（赤・太さ 17）
    expect(calls.filter(([n]) => n === "moveTo")).toEqual([["moveTo", 10, 20]]);
    expect(calls.filter(([n]) => n === "lineTo")).toEqual([
      ["lineTo", 30, 40],
      ["lineTo", 50, 45],
    ]);
    expect(calls.find(([n]) => n === "stroke")).toEqual(["stroke", MARK_COLOR, MARK_COLOR, 17]);
    // 1 点だけのストロークは太さの円
    expect(calls.find(([n]) => n === "arc")).toEqual(["arc", 100, 100, 5, 0, Math.PI * 2]);
    expect(calls.find(([n]) => n === "fill")?.[1]).toBe(MARK_COLOR);
    expect(ctx.lineCap).toBe("round");
    expect(ctx.globalCompositeOperation).toBe("source-over");
  });

  it("描いていなければ PNG を作らない", async () => {
    const create = vi.fn();
    expect(await strokesToPng([], 100, 100, create)).toBeNull();
    expect(await strokesToPng([{ width: 4, points: [] }], 100, 100, create)).toBeNull();
    expect(create).not.toHaveBeenCalled();
    expect(hasStrokes([{ width: 4, points: [] }])).toBe(false);
    expect(hasStrokes([DOT])).toBe(true);
  });

  it("大きさは整数に丸める", async () => {
    const { ctx } = fakeContext();
    const { create, made } = fakeCanvas(ctx);
    await strokesToPng([DOT], 895.6, 1184.2, create);
    expect(made[0]).toMatchObject({ width: 896, height: 1184 });
  });

  it("drawStrokes は clear を省くと消さない（画面のキャンバスに重ねて描く）", () => {
    const { ctx, calls } = fakeContext();
    drawStrokes(ctx, [LINE]);
    expect(calls.some(([n]) => n === "clearRect")).toBe(false);
  });
});

describe("太さ・座標・拡大", () => {
  it("太さは元画像の長辺に比例する", () => {
    expect(brushWidth("M", 896, 1184)).toBe(17);
    expect(brushWidth("S", 896, 1184)).toBeLessThan(brushWidth("M", 896, 1184));
    expect(brushWidth("L", 896, 1184)).toBeGreaterThan(brushWidth("M", 896, 1184));
    expect(brushWidth("S", 10, 10)).toBe(2);
  });

  it("画面の座標を元画像の画素にする（拡大していても rect から）", () => {
    const rect = { left: 100, top: 50, width: 448, height: 592 };
    expect(toImagePoint(100, 50, rect, 896, 1184)).toEqual([0, 0]);
    expect(toImagePoint(324, 346, rect, 896, 1184)).toEqual([448, 592]);
    // 2 倍に拡大した枠
    expect(toImagePoint(100 + 448, 50, { ...rect, width: 896, height: 1184 }, 896, 1184)).toEqual([448, 0]);
    // 枠の外は端に寄せる
    expect(toImagePoint(0, 9999, rect, 896, 1184)).toEqual([0, 1184]);
  });

  it("指の中心を保ったまま拡大し、1 倍に戻ると移動も戻す", () => {
    const v = zoomView(VIEW_RESET, 2, { x: 100, y: 100 });
    expect(v).toEqual({ scale: 2, x: -100, y: -100 });
    // 中心の点（元の 100,100）が画面の同じ場所に残る
    expect(v.x + 100 * v.scale).toBe(100);
    // 指を動かすと、その分だけ移動する
    expect(zoomView(VIEW_RESET, 2, { x: 100, y: 100 }, { x: 130, y: 90 })).toEqual({ scale: 2, x: -70, y: -110 });
    expect(zoomView(v, 0.5, { x: 0, y: 0 })).toEqual(VIEW_RESET);
    expect(zoomView(VIEW_RESET, 100, { x: 0, y: 0 }).scale).toBe(8);
  });
});
