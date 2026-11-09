// 編集の「印」（ui-requirements 5.3 節、設計 5.5 節）。キャンバスに描いた赤い線を、元画像と同じ大きさの
// **ストロークだけの透過 PNG** にして POST /api/jobs/edit の mark に送る。Backend は描いた画素
// （アルファが 0 より大きい画素）を印として元画像に赤で重ねる（qwen_image_core.strokes_alpha・prepare_edit）。
// 座標はすべて元画像の画素。画面の拡大・移動とは関係なく持つ。

export type Point = readonly [number, number];
export type Stroke = { /** 線の太さ（元画像の画素） */ width: number; points: Point[] };

/** 印の色（qwen_image_core.MARK_COLOR） */
export const MARK_COLOR = "#ff0000";

export const BRUSH_SIZES = ["S", "M", "L"] as const;
export type BrushSize = (typeof BRUSH_SIZES)[number];

/** 太さ（元画像の長辺に対する割合）。M は 1184 の長辺で約 17 px（Gradio の既定 12 px より少し太い） */
export const BRUSH_RATIO: Record<BrushSize, number> = { S: 0.008, M: 0.014, L: 0.024 };

export function brushWidth(size: BrushSize, width: number, height: number): number {
  return Math.max(2, Math.round(Math.max(width, height) * BRUSH_RATIO[size]));
}

export function hasStrokes(strokes: readonly Stroke[]): boolean {
  return strokes.some((s) => s.points.length > 0);
}

/** 画面の座標 → 元画像の画素（rect は描いているキャンバスの getBoundingClientRect。拡大・移動を含む） */
export function toImagePoint(
  clientX: number,
  clientY: number,
  rect: { left: number; top: number; width: number; height: number },
  width: number,
  height: number,
): Point {
  const x = ((clientX - rect.left) / (rect.width || 1)) * width;
  const y = ((clientY - rect.top) / (rect.height || 1)) * height;
  return [Math.min(width, Math.max(0, x)), Math.min(height, Math.max(0, y))];
}

/** 描くのに使う 2D コンテキストの部分（テストで差し替える） */
export type StrokeContext = {
  strokeStyle: unknown;
  fillStyle: unknown;
  lineWidth: number;
  lineCap: CanvasLineCap;
  lineJoin: CanvasLineJoin;
  globalCompositeOperation: GlobalCompositeOperation;
  clearRect(x: number, y: number, w: number, h: number): void;
  beginPath(): void;
  moveTo(x: number, y: number): void;
  lineTo(x: number, y: number): void;
  arc(x: number, y: number, r: number, start: number, end: number): void;
  stroke(): void;
  fill(): void;
};

/** 線を描く（背景は塗らない＝透過のまま）。clear を渡せばその大きさを先に消す。 */
export function drawStrokes(ctx: StrokeContext, strokes: readonly Stroke[], clear?: { width: number; height: number }): void {
  if (clear) ctx.clearRect(0, 0, clear.width, clear.height);
  ctx.globalCompositeOperation = "source-over";
  ctx.strokeStyle = MARK_COLOR;
  ctx.fillStyle = MARK_COLOR;
  ctx.lineCap = "round";
  ctx.lineJoin = "round";
  for (const s of strokes) {
    if (s.points.length === 0) continue;
    if (s.points.length === 1) {
      const [x, y] = s.points[0];
      ctx.beginPath();
      ctx.arc(x, y, s.width / 2, 0, Math.PI * 2);
      ctx.fill();
      continue;
    }
    ctx.lineWidth = s.width;
    ctx.beginPath();
    ctx.moveTo(s.points[0][0], s.points[0][1]);
    for (let i = 1; i < s.points.length; i++) ctx.lineTo(s.points[i][0], s.points[i][1]);
    ctx.stroke();
  }
}

export type CanvasLike = {
  width: number;
  height: number;
  getContext(type: "2d"): StrokeContext | null;
  toBlob(cb: (blob: Blob | null) => void, type?: string): void;
};

function defaultCanvas(width: number, height: number): CanvasLike {
  const c = document.createElement("canvas");
  c.width = width;
  c.height = height;
  return c as unknown as CanvasLike;
}

/**
 * ストロークだけの透過 PNG（元画像と同じ幅・高さ）。描いていなければ null。
 * 画面のキャンバスは拡大の都合で別に持つので、送る PNG はここで描き直す。
 */
export async function strokesToPng(
  strokes: readonly Stroke[],
  width: number,
  height: number,
  createCanvas: (w: number, h: number) => CanvasLike = defaultCanvas,
): Promise<Blob | null> {
  if (!hasStrokes(strokes)) return null;
  const w = Math.max(1, Math.round(width));
  const h = Math.max(1, Math.round(height));
  const canvas = createCanvas(w, h);
  canvas.width = w;
  canvas.height = h;
  const ctx = canvas.getContext("2d");
  if (!ctx) throw new Error("canvas 2d is not available");
  drawStrokes(ctx, strokes, { width: w, height: h });
  return new Promise<Blob | null>((resolve) => canvas.toBlob((b) => resolve(b), "image/png"));
}

// ── 拡大・移動（2 本指・ホイール） ──

/** 拡大率と移動（画面の px）。枠の左上を原点に translate(x, y) scale(scale) */
export type View = { scale: number; x: number; y: number };
export const VIEW_RESET: View = { scale: 1, x: 0, y: 0 };
export const MIN_SCALE = 1;
export const MAX_SCALE = 8;

export function clampScale(s: number): number {
  return Math.min(MAX_SCALE, Math.max(MIN_SCALE, s));
}

/**
 * 点 from（拡大前の位置）を点 to に動かしながら、拡大率を scale にする（2 本指の拡大・移動、ホイール）。
 * 点は枠の元の左上からの画面の px。
 */
export function zoomView(v0: View, scale: number, from: { x: number; y: number }, to: { x: number; y: number } = from): View {
  const s = clampScale(scale);
  if (s === 1) return VIEW_RESET;
  const k = s / v0.scale;
  return { scale: s, x: to.x - (from.x - v0.x) * k, y: to.y - (from.y - v0.y) * k };
}
