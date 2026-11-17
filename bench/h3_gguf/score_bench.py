"""bench/measure.py で測った MiniMax-H3-Image の結果を、上流の BF16 の基準と比べて表にする（#95）。

使い方: score_bench.py --raw <bench/run.sh の raw> --ref <基準の出力先> [--ref-native <...>] [--ref-edit2 <...>]

- 基準は ``bench/upgrade_compare/h3_ref.py`` の出力（``t2i_p{i}_s{seed}.png``・``edit_p{i}_s{seed}.png``・``edit2_p0_s{seed}.png``）。
  条件との対応: t2i → ``--ref`` の t2i、ref → ``--ref`` の edit、t2i_native → ``--ref-native`` の t2i、ref2 → ``--ref-edit2`` の edit2
- 組ごと・条件ごとに、PSNR・SSIM の中央値（最小）、1 枚の秒数の中央値、VRAM・RAM のピーク（画像ごとの値の最大）を出す
- 失敗した組・画像は、理由（VRAM 不足・停止など）を出す
"""

from __future__ import annotations

import argparse
import json
import statistics as st
from pathlib import Path

import numpy as np
from PIL import Image
from skimage.metrics import peak_signal_noise_ratio, structural_similarity

REF_NAME = {"t2i": "t2i", "t2i_native": "t2i", "ref": "edit", "ref2": "edit2"}


def scores(a_path: Path, b_path: Path) -> tuple[float, float]:
    a = np.asarray(Image.open(a_path).convert("RGB"))
    b = np.asarray(Image.open(b_path).convert("RGB"))
    return peak_signal_noise_ratio(a, b, data_range=255), structural_similarity(a, b, channel_axis=2, data_range=255)


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--raw", type=Path, required=True)
    p.add_argument("--ref", type=Path, required=True)
    p.add_argument("--ref-native", type=Path)
    p.add_argument("--ref-edit2", type=Path)
    a = p.parse_args()
    refs = {"t2i": a.ref, "ref": a.ref, "t2i_native": a.ref_native, "ref2": a.ref_edit2}
    print("| DiT × TE | オフロード | 条件 | 枚数 | PSNR 中央値（最小） | SSIM 中央値 | 1 枚の秒数 | VRAM ピーク GiB | RAM ピーク GiB | 備考 |")
    print("|---|---|---|---:|---|---:|---:|---:|---:|---|")
    for f in sorted(a.raw.glob("*.json")):
        if f.name in ("plan.json", "serve-state.json") or f.name.startswith("summary"):
            continue
        run = json.loads(f.read_text())
        if "quant" not in run:
            continue
        head = f"| {run['quant']} × {run['te_quant']} | {run['offload']} |"
        if run.get("state") != "ready":
            print(f"{head} - | 0 | - | - | - | - | {run.get('load', {}).get('ram_peak_mib', 0) / 1024:.1f} | "
                  f"起動できない: {(run.get('error') or '')[:80]} |")
            continue
        for key, c in run["conditions"].items():
            recs = c["records"]
            ok = [r for r in recs if r.get("ok")]
            ps, ss = [], []
            ref_dir = refs.get(key)
            for r in ok:
                ref = ref_dir / f"{REF_NAME[key]}_p{r['prompt']}_s{r['seed']}.png" if ref_dir else None
                if ref is not None and ref.is_file():
                    x, y = scores(a.raw / r["file"], ref)
                    ps.append(x)
                    ss.append(y)
            fails = [r for r in recs if not r.get("ok")]
            note = ""
            if fails:
                kinds = {"VRAM 不足" if r.get("oom") else "停止" if r.get("stalled") else (r.get("error") or "")[:40] for r in fails}
                note = f"失敗 {len(fails)} 枚（{'・'.join(sorted(kinds))}）"
            secs = [r["sec"] for r in ok]
            vram = max((r.get("vram_peak_smi_mib") or 0 for r in recs), default=0) / 1024
            ram = max((r.get("ram_peak_mib") or 0 for r in recs), default=0) / 1024
            psnr = f"{st.median(ps):.1f}（{min(ps):.1f}）" if ps else "-"
            ssim = f"{st.median(ss):.3f}" if ss else "-"
            sec = f"{st.median(secs):.1f}" if secs else "-"
            print(f"{head} {key} | {len(ok)} | {psnr} | {ssim} | {sec} | {vram:.1f} | {ram:.1f} | {note} |")


if __name__ == "__main__":
    main()
