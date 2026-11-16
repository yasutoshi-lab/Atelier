"""gen.py で作った、版を上げる前（--old）と後（--new）の結果を突き合わせて Markdown の表を出す（#90）。

使い方: compare.py --old <出力先> --new <出力先> [--md summary.md]

- 画像は、同じ組・条件・プロンプト・シードどうしの PSNR（dB）と SSIM。画素まで同じなら「一致」
- 説明文・訳文は、文が同じかどうか
- 時間は 1 枚の平均（秒）、VRAM はサーバーが返すピーク（MiB）の最大
"""

from __future__ import annotations

import argparse
import json
import statistics as st
from pathlib import Path

import numpy as np
from PIL import Image
from skimage.metrics import peak_signal_noise_ratio, structural_similarity


def load(d: Path) -> dict:
    p = d / "result.json"
    return json.loads(p.read_text()) if p.exists() else {}


def image_scores(old_dir: Path, new_dir: Path, recs_old: list, recs_new: list) -> dict[str, list]:
    new_by_file = {r["file"]: r for r in recs_new}
    out: dict[str, list] = {}
    for r in recs_old:
        n = new_by_file.get(r["file"])
        if "error" in r or n is None or "error" in n:
            out.setdefault(r["cond"], []).append(None)
            continue
        a = np.asarray(Image.open(old_dir / r["file"]).convert("RGB"))
        b = np.asarray(Image.open(new_dir / r["file"]).convert("RGB"))
        if a.shape != b.shape:
            out.setdefault(r["cond"], []).append(None)
            continue
        if np.array_equal(a, b):
            out.setdefault(r["cond"], []).append((float("inf"), 1.0))
            continue
        out.setdefault(r["cond"], []).append(
            (peak_signal_noise_ratio(a, b), structural_similarity(a, b, channel_axis=2)))
    return out


def fmt_scores(scores: list) -> str:
    ok = [s for s in scores if s is not None]
    if not ok:
        return "比べられない"
    if all(p == float("inf") for p, _ in ok):
        txt = "一致"
    else:
        finite = [p for p, _ in ok if p != float("inf")]
        txt = f"PSNR 中央値 {st.median(finite):.1f}（最小 {min(finite):.1f}）/ SSIM 最小 {min(s for _, s in ok):.3f}"
        if len(finite) < len(ok):
            txt += f"、{len(ok) - len(finite)} 枚は一致"
    if len(ok) < len(scores):
        txt += f"、{len(scores) - len(ok)} 枚は失敗"
    return txt


def timing(recs: list, cond: str) -> tuple[str, str]:
    secs = [r["sec"] for r in recs if r["cond"] == cond and "sec" in r]
    vram = [r.get("metrics", {}).get("peak_memory_mb") for r in recs if r["cond"] == cond]
    vram = [v for v in vram if v]
    return (f"{st.mean(secs):.1f}" if secs else "-", f"{max(vram):,.0f}" if vram else "-")


def texts_equal(old: list, new: list, key: str) -> str:
    if not old or not new:
        return "-"
    same = sum(1 for a, b in zip(old, new) if "text" in a and a.get("text") == b.get("text"))
    return f"{same}/{len(old)} 同じ"


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--old", type=Path, required=True)
    p.add_argument("--new", type=Path, required=True)
    p.add_argument("--md", type=Path)
    args = p.parse_args()

    lines = ["| 組 | 条件 | 画像（旧と新） | 1 枚の秒数 旧 → 新 | VRAM ピーク MiB 旧 → 新 |", "|---|---|---|---|---|"]
    text_lines = ["| 組 | 説明文 | 訳文 |", "|---|---|---|"]
    diffs: list[str] = []
    for d in sorted(x for x in args.old.iterdir() if x.is_dir()):
        old, new = load(d), load(args.new / d.name)
        if not old or not new:
            lines.append(f"| {d.name} | - | どちらかが未計測 | - | - |")
            continue
        if old.get("load_state") != "ready" or new.get("load_state") != "ready":
            lines.append(f"| {d.name} | - | 起動 旧={old.get('load_state')} 新={new.get('load_state')} | - | - |")
            continue
        scores = image_scores(d, args.new / d.name, old["images"], new["images"])
        for cond, sc in scores.items():
            ot, ov = timing(old["images"], cond)
            nt, nv = timing(new["images"], cond)
            lines.append(f"| {d.name} | {cond} | {fmt_scores(sc)} | {ot} → {nt} | {ov} → {nv} |")
        text_lines.append(f"| {d.name} | {texts_equal(old['describe'], new['describe'], 'text')} | "
                          f"{texts_equal(old['translate'], new['translate'], 'text')} |")
        for kind in ("describe", "translate"):
            for a, b in zip(old[kind], new[kind]):
                if a.get("text") != b.get("text"):
                    diffs.append(f"- {d.name} {kind}\n  - 旧: {a.get('text', a.get('error'))!r}\n"
                                 f"  - 新: {b.get('text', b.get('error'))!r}")
    md = "\n".join(lines + [""] + text_lines + ([""] + ["### 文が違ったもの", ""] + diffs if diffs else [])) + "\n"
    print(md)
    if args.md:
        args.md.write_text(md)


if __name__ == "__main__":
    main()
