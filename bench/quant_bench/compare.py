"""gen_edit.py の結果を集計する。速度・VRAM の表と、Q8_0・full-layer を基準にした画質の差（PSNR・SSIM）を出す。

使い方: compare.py <結果ディレクトリ>
出力: <結果ディレクトリ>/compare/summary.json、sheet_<条件>_p<プロンプト>.jpg（量子化ごとに並べた画像）、表の標準出力
"""

import json
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw
from skimage.metrics import peak_signal_noise_ratio, structural_similarity

src = Path(sys.argv[1])
out = src / "compare"
out.mkdir(parents=True, exist_ok=True)
QUANTS = ["Q8_0", "Q6_K", "Q5_K_M", "Q4_K_M"]
OFFLOADS = ["te-layer", "full-layer"]
BASE = ("Q8_0", "full-layer")
THUMB = 384


def load(p: Path) -> np.ndarray:
    return np.asarray(Image.open(p).convert("RGB"))


def quality(a: np.ndarray, b: np.ndarray) -> dict:
    ga = np.asarray(Image.fromarray(a).convert("L"))
    gb = np.asarray(Image.fromarray(b).convert("L"))
    if np.array_equal(a, b):
        return {"psnr": float("inf"), "ssim": 1.0}
    return {"psnr": round(float(peak_signal_noise_ratio(a, b, data_range=255)), 2),
            "ssim": round(float(structural_similarity(ga, gb, data_range=255)), 4)}


runs = {}
for q in QUANTS:
    for o in OFFLOADS:
        p = src / f"{q}_{o}.json"
        if p.exists():
            runs[(q, o)] = json.loads(p.read_text())

table = []
for (q, o), run in runs.items():
    for cfg in sorted({r["cfg"] for r in run["records"]}, reverse=True):
        recs = [r for r in run["records"] if r["cfg"] == cfg]
        ok = [r for r in recs if r.get("ok")]
        row = {"quant": q, "offload": o, "cfg": cfg, "n": len(recs), "ok": len(ok),
               "oom": sum("out of memory" in (r.get("error") or "") for r in recs),
               "stalled": sum(bool(r.get("stalled")) for r in recs),
               "sec_mean": round(float(np.mean([r["sec"] for r in ok])), 1) if ok else None,
               "sec_min": min((r["sec"] for r in ok), default=None),
               "sec_max": max((r["sec"] for r in ok), default=None),
               "vram_peak_mib": max(r["vram_peak_mib"] for r in recs) if recs else None,
               "mem_available_min_mib": min(r["mem_available_min_mib"] for r in recs) if recs else None,
               "swap_used_max_mib": max(r["swap_used_max_mib"] for r in recs) if recs else None,
               "load_sec": run["load_sec"], "restarts": run["restarts"]}
        # 画質は、同じプロンプト・シード・CFG の Q8_0・full-layer の画像と比べる
        qs = []
        for r in ok:
            base = src / r["file"].replace(f"{q}_{o}", f"{BASE[0]}_{BASE[1]}", 1)
            if base.exists() and (q, o) != BASE:
                qs.append(quality(load(base), load(src / r["file"])))
        if qs:
            row["psnr_vs_q8_full"] = round(float(np.mean([x["psnr"] for x in qs])), 2)
            row["ssim_vs_q8_full"] = round(float(np.mean([x["ssim"] for x in qs])), 4)
        table.append(row)

# 量子化ごとに並べた画像（行: オフロード、列: 量子化）
files = sorted({r["file"] for run in runs.values() for r in run["records"] if r.get("ok")})
keys = sorted({f.split(f"{q}_{o}_", 1)[1] for (q, o) in runs for f in files if f.startswith(f"{q}_{o}_")})
for key in keys:
    pad = 28
    any_img = next(src / f"{q}_{o}_{key}" for (q, o) in runs if (src / f"{q}_{o}_{key}").exists())
    w, h = Image.open(any_img).size
    th = THUMB * h // w
    sheet = Image.new("RGB", (THUMB * len(QUANTS), (pad + th) * len(OFFLOADS)), "white")
    d = ImageDraw.Draw(sheet)
    for yi, o in enumerate(OFFLOADS):
        for xi, q in enumerate(QUANTS):
            x, y = xi * THUMB, yi * (pad + th)
            p = src / f"{q}_{o}_{key}"
            d.text((x + 6, y + 8), f"{q} / {o}", fill="black")
            if p.exists():
                im = Image.open(p).convert("RGB")
                im = im.resize((THUMB, th), Image.LANCZOS)
                sheet.paste(im, (x, y + pad))
            else:
                d.text((x + 6, y + pad + th // 2), "failed (OOM)", fill="red")
    sheet.save(out / f"sheet_{key.removesuffix('.png')}.jpg", quality=85)

(out / "summary.json").write_text(json.dumps(table, ensure_ascii=False, indent=1))
hdr = ["quant", "offload", "cfg", "ok", "n", "oom", "stalled", "sec_mean", "sec_min", "sec_max", "vram_peak_mib",
       "psnr_vs_q8_full", "ssim_vs_q8_full", "mem_available_min_mib", "swap_used_max_mib", "load_sec"]
print("\t".join(hdr))
for row in table:
    print("\t".join(str(row.get(h, "")) for h in hdr))
