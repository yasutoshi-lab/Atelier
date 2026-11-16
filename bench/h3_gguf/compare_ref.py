"""MiniMax-H3-Image を GGUF から読んで作った画像を、BF16 の基準（#90 の h3_ref.py）と比べる（#91）。

使い方: compare_ref.py <基準の出力先> <比べる出力先> [<比べる出力先> ...]

どちらも ``bench/upgrade_compare/h3_ref.py`` の出力（``result.json`` と PNG）。同じ名前の画像どうしの PSNR・SSIM と、
1 枚の秒数・VRAM のピーク（サーバーが返す ``metrics.peak_memory_mb``）を、生成と編集に分けて表にする。
"""

from __future__ import annotations

import json
import statistics as st
import sys
from pathlib import Path

import numpy as np
from PIL import Image
from skimage.metrics import peak_signal_noise_ratio, structural_similarity


def load(d: Path) -> dict[str, dict]:
    return {r["file"]: r for r in json.loads((d / "result.json").read_text())["records"]}


def scores(ref: Path, test: Path, name: str) -> tuple[float, float]:
    a = np.asarray(Image.open(ref / name).convert("RGB"))
    b = np.asarray(Image.open(test / name).convert("RGB"))
    return peak_signal_noise_ratio(a, b, data_range=255), structural_similarity(a, b, channel_axis=2, data_range=255)


def main() -> None:
    ref = Path(sys.argv[1])
    base = load(ref)
    print("| 出力先 | 条件 | 枚数 | PSNR 中央値（最小） | SSIM 中央値（最小） | 1 枚の秒数 | VRAM ピーク MiB |")
    print("|---|---|---:|---|---|---|---|")
    for arg in sys.argv[2:]:
        test = Path(arg)
        recs = load(test)
        for cond in ("t2i", "edit", "edit2"):
            names = sorted(n for n, r in recs.items() if r["cond"] == cond and n in base)
            if not names:
                continue
            ps, ss = zip(*(scores(ref, test, n) for n in names))
            secs = [recs[n]["sec"] for n in names]
            mem = [recs[n]["metrics"].get("peak_memory_mb") for n in names if recs[n].get("metrics")]
            mem = [m for m in mem if m is not None]
            print(f"| {test.name} | {cond} | {len(names)} | {st.median(ps):.1f}（{min(ps):.1f}） | "
                  f"{st.median(ss):.3f}（{min(ss):.3f}） | {min(secs):.1f}〜{max(secs):.1f} | "
                  f"{f'{max(mem):,.0f}' if mem else '-'} |")
            for n, p, s in zip(names, ps, ss):
                print(f"|  | {n} |  | {p:.1f} | {s:.3f} | {recs[n]['sec']:.1f} |  |")


if __name__ == "__main__":
    main()
