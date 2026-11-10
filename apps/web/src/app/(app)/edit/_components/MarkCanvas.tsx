"use client";

// 印を描くキャンバス（mocks/pc/02・mobile/05）。元画像の上に <canvas>（元画像と同じ画素数）を重ね、
// 赤い線を元画像の座標で持つ。
// - 描く: 1 本指（マウスは左ボタン）で描く。2 本指で拡大と移動（描きかけの線は捨てる）
// - 見る: 1 本指で移動、2 本指で拡大。描けない（誤って描くのを防ぐ）
// - PC はホイールで拡大（カーソルの位置を中心に）。ダブルクリックか「100%」で元に戻す
// - 元画像が変わったら呼び出し側が key を変えて作り直す（拡大を戻す）

import { useCallback, useEffect, useRef, useState } from "react";
import { cx } from "@/components/ui";
import { drawStrokes, toImagePoint, VIEW_RESET, zoomView, type Point, type Stroke, type View } from "../_lib/strokes";
import styles from "./edit.module.css";

export type MarkCanvasProps = {
  src: string;
  alt: string;
  /** 元画像の画素の幅・高さ */
  width: number;
  height: number;
  strokes: Stroke[];
  onStroke: (stroke: Stroke) => void;
  mode: "draw" | "view";
  /** 線の太さ（元画像の画素） */
  brush: number;
  disabled?: boolean;
};

type Pinch = { d0: number; m0: { x: number; y: number }; v0: View };

function dist(a: { x: number; y: number }, b: { x: number; y: number }) {
  return Math.hypot(a.x - b.x, a.y - b.y);
}

export function MarkCanvas({ src, alt, width, height, strokes, onStroke, mode, brush, disabled }: MarkCanvasProps) {
  const stageRef = useRef<HTMLDivElement>(null);
  const canvasRef = useRef<HTMLCanvasElement>(null);
  const [box, setBox] = useState({ w: 0, h: 0 });
  const [view, setView] = useState<View>(VIEW_RESET);
  const viewRef = useRef(view);
  useEffect(() => {
    viewRef.current = view;
  }, [view]);
  const pointers = useRef(new Map<number, { x: number; y: number }>());
  const current = useRef<Stroke | null>(null);
  const pan = useRef<{ x: number; y: number; v0: View } | null>(null);
  const pinch = useRef<Pinch | null>(null);
  const frame = useRef<number | null>(null);

  // 枠の大きさ（画面に収まる最大の大きさ）
  useEffect(() => {
    const el = stageRef.current;
    if (!el) return;
    const measure = () => setBox({ w: el.clientWidth, h: el.clientHeight });
    measure();
    const ro = typeof ResizeObserver === "function" ? new ResizeObserver(measure) : null;
    ro?.observe(el);
    return () => ro?.disconnect();
  }, []);

  const fit = box.w && box.h ? Math.min((box.w - 2) / width, (box.h - 2) / height) : 0;
  const fw = Math.max(0, Math.floor(width * fit));
  const fh = Math.max(0, Math.floor(height * fit));
  const left = (box.w - fw) / 2;
  const top = (box.h - fh) / 2;

  const redraw = useCallback(() => {
    const ctx = canvasRef.current?.getContext("2d");
    if (!ctx) return;
    const all = current.current ? [...strokes, current.current] : strokes;
    drawStrokes(ctx as unknown as Parameters<typeof drawStrokes>[0], all, { width, height });
  }, [strokes, width, height]);

  useEffect(() => {
    redraw();
  }, [redraw]);

  function schedule() {
    if (frame.current != null) return;
    frame.current = requestAnimationFrame(() => {
      frame.current = null;
      redraw();
    });
  }

  /** 画面の点 → 枠の元の左上からの位置 */
  function local(e: { clientX: number; clientY: number }) {
    const r = stageRef.current!.getBoundingClientRect();
    return { x: e.clientX - r.left - left, y: e.clientY - r.top - top };
  }

  function imagePoint(e: { clientX: number; clientY: number }): Point {
    const rect = canvasRef.current!.getBoundingClientRect();
    return toImagePoint(e.clientX, e.clientY, rect, width, height);
  }

  function startPinch() {
    const pts = [...pointers.current.values()];
    if (pts.length < 2) return;
    current.current = null;
    pan.current = null;
    schedule();
    pinch.current = {
      d0: dist(pts[0], pts[1]) || 1,
      m0: { x: (pts[0].x + pts[1].x) / 2, y: (pts[0].y + pts[1].y) / 2 },
      v0: viewRef.current,
    };
  }

  function onPointerDown(e: React.PointerEvent<HTMLDivElement>) {
    if (e.pointerType === "mouse" && e.button !== 0) return;
    e.currentTarget.setPointerCapture?.(e.pointerId);
    pointers.current.set(e.pointerId, local(e));
    if (pointers.current.size === 2) {
      startPinch();
      return;
    }
    if (pointers.current.size > 2) return;
    if (mode === "draw" && !disabled) {
      current.current = { width: brush, points: [imagePoint(e)] };
      schedule();
    } else {
      pan.current = { ...local(e), v0: viewRef.current };
    }
  }

  function onPointerMove(e: React.PointerEvent<HTMLDivElement>) {
    if (!pointers.current.has(e.pointerId)) return;
    const p = local(e);
    pointers.current.set(e.pointerId, p);
    if (pinch.current && pointers.current.size >= 2) {
      const pts = [...pointers.current.values()];
      const m = { x: (pts[0].x + pts[1].x) / 2, y: (pts[0].y + pts[1].y) / 2 };
      const { d0, m0, v0 } = pinch.current;
      setView(zoomView(v0, (v0.scale * dist(pts[0], pts[1])) / d0, m0, m));
      return;
    }
    if (current.current) {
      current.current.points.push(imagePoint(e));
      schedule();
      return;
    }
    if (pan.current && pan.current.v0.scale > 1) {
      const { v0 } = pan.current;
      setView({ ...v0, x: v0.x + p.x - pan.current.x, y: v0.y + p.y - pan.current.y });
    }
  }

  function onPointerUp(e: React.PointerEvent<HTMLDivElement>) {
    if (!pointers.current.has(e.pointerId)) return;
    pointers.current.delete(e.pointerId);
    if (current.current && pointers.current.size === 0) {
      const stroke = current.current;
      current.current = null;
      onStroke(stroke);
    }
    if (pointers.current.size < 2) pinch.current = null;
    if (pointers.current.size === 0) pan.current = null;
  }

  // ホイールで拡大（passive: false で既定のスクロールを止める）
  useEffect(() => {
    const el = stageRef.current;
    if (!el) return;
    function onWheel(e: WheelEvent) {
      e.preventDefault();
      const r = el!.getBoundingClientRect();
      const p = { x: e.clientX - r.left - (r.width - fw) / 2, y: e.clientY - r.top - (r.height - fh) / 2 };
      const v = viewRef.current;
      setView(zoomView(v, v.scale * Math.exp(-e.deltaY / 400), p));
    }
    el.addEventListener("wheel", onWheel, { passive: false });
    return () => el.removeEventListener("wheel", onWheel);
  }, [fw, fh]);

  return (
    <div
      ref={stageRef}
      className={cx(styles.canvasStage, mode === "draw" && !disabled ? styles.canvasDraw : styles.canvasView)}
      onPointerDown={onPointerDown}
      onPointerMove={onPointerMove}
      onPointerUp={onPointerUp}
      onPointerCancel={onPointerUp}
      onDoubleClick={() => setView(VIEW_RESET)}
      data-testid="mark-canvas"
    >
      {fw > 0 ? (
        <div
          className={styles.canvasFrame}
          style={{
            left,
            top,
            width: fw,
            height: fh,
            transform: `translate(${view.x}px, ${view.y}px) scale(${view.scale})`,
          }}
        >
          {/* eslint-disable-next-line @next/next/no-img-element -- Backend が配る画像 */}
          <img src={src} alt={alt} width={width} height={height} draggable={false} className={styles.canvasImg} />
          <canvas ref={canvasRef} width={width} height={height} className={styles.canvasLayer} aria-hidden="true" />
        </div>
      ) : null}
      <button
        type="button"
        className={cx("mono", styles.zoom)}
        onClick={() => setView(VIEW_RESET)}
        onPointerDown={(e) => e.stopPropagation()}
        aria-label={`拡大率 ${Math.round(view.scale * 100)}%。押すと 100% に戻す`}
      >
        {Math.round(view.scale * 100)}%
      </button>
    </div>
  );
}

/** 描いた印を画像の上に重ねて見せる（結果の「印を見せる」） */
export function StrokeOverlay({ strokes, width, height }: { strokes: Stroke[]; width: number; height: number }) {
  const ref = useRef<HTMLCanvasElement>(null);
  useEffect(() => {
    const ctx = ref.current?.getContext("2d");
    if (ctx) drawStrokes(ctx as unknown as Parameters<typeof drawStrokes>[0], strokes, { width, height });
  }, [strokes, width, height]);
  return <canvas ref={ref} width={width} height={height} className={styles.canvasLayer} aria-hidden="true" />;
}
