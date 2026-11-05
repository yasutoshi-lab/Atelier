"""同一条件・同一プロンプト・同一シードの UC 版と Turbo 版の画像を並べ、差と生成時間を数値にする。

使い方: compare.py <画像ディレクトリ> <出力ディレクトリ>
出力: pair_<条件>_p<プロンプト>.png（上段 UC・中段 Turbo・下段 差分の強調、シードごとに列）、metrics.json、表の標準出力
"""

import json
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw
from skimage.metrics import peak_signal_noise_ratio, structural_similarity

src, out = Path(sys.argv[1]), Path(sys.argv[2])
out.mkdir(parents=True, exist_ok=True)
CONDS = [("s8_cfg1", "8 steps / CFG 1"), ("s50_cfg4", "50 steps / CFG 4")]
PROMPTS = ["apple", "cafe", "watercolor", "portrait"]
SEEDS = [1, 2]
THUMB = 384


def load(p: Path) -> np.ndarray:
    return np.asarray(Image.open(p).convert("RGB"))


def metrics(a: np.ndarray, b: np.ndarray) -> dict:
    ga = np.asarray(Image.fromarray(a).convert("L"))
    gb = np.asarray(Image.fromarray(b).convert("L"))
    # 縮小版の差は、細部ではなく構図・配色の違いを見るため
    sa = np.asarray(Image.fromarray(a).resize((64, 64), Image.BICUBIC), float)
    sb = np.asarray(Image.fromarray(b).resize((64, 64), Image.BICUBIC), float)
    return {
        "psnr": round(float(peak_signal_noise_ratio(a, b, data_range=255)), 2),
        "ssim": round(float(structural_similarity(ga, gb, data_range=255)), 4),
        "mean_abs_diff": round(float(np.abs(a.astype(float) - b.astype(float)).mean()), 2),
        "low_freq_mae_64px": round(float(np.abs(sa - sb).mean()), 2),
        "contrast_uc": round(float(ga.std()), 1),
        "contrast_turbo": round(float(gb.std()), 1),
    }


rows = []
for ckey, ctitle in CONDS:
    for pi, pname in enumerate(PROMPTS):
        cols = []
        for seed in SEEDS:
            fu, ft = src / f"uc_{ckey}_p{pi}_seed{seed}.png", src / f"turbo_{ckey}_p{pi}_seed{seed}.png"
            if not (fu.exists() and ft.exists()):
                continue
            a, b = load(fu), load(ft)
            m = {"cond": ckey, "prompt": pname, "seed": seed, **metrics(a, b)}
            rows.append(m)
            diff = np.clip(np.abs(a.astype(int) - b.astype(int)).mean(2) * 3, 0, 255).astype(np.uint8)
            cols.append((Image.fromarray(a), Image.fromarray(b), Image.fromarray(diff).convert("RGB"), seed, m))
        if not cols:
            continue
        pad = 28
        sheet = Image.new("RGB", (THUMB * len(cols), pad + THUMB * 3), "white")
        d = ImageDraw.Draw(sheet)
        d.text((6, 6), f"{ctitle} / prompt {pi} ({pname})  rows: UC, Turbo, |diff|x3", fill="black")
        for ci, (ia, ib, idf, seed, m) in enumerate(cols):
            for ri, im in enumerate((ia, ib, idf)):
                sheet.paste(im.resize((THUMB, THUMB), Image.LANCZOS), (ci * THUMB, pad + ri * THUMB))
            d.text((ci * THUMB + 6, pad + 2 * THUMB + 6),
                   f"seed {seed}  PSNR {m['psnr']}  SSIM {m['ssim']}", fill="white")
        sheet.save(out / f"pair_{ckey}_p{pi}.png")

print(f"{'条件':10} {'プロンプト':11} {'seed':>4} {'PSNR':>6} {'SSIM':>6} {'平均差':>6} {'構図差':>6} {'明暗差(UC→Turbo)':>18}")
for r in rows:
    print(f"{r['cond']:10} {r['prompt']:11} {r['seed']:4d} {r['psnr']:6.2f} {r['ssim']:6.3f} {r['mean_abs_diff']:6.1f}"
          f" {r['low_freq_mae_64px']:6.1f} {r['contrast_uc']:8.1f}→{r['contrast_turbo']:.1f}")
for ckey, _ in CONDS:
    rs = [r for r in rows if r["cond"] == ckey]
    if rs:
        print(f"{ckey}: 平均 PSNR {np.mean([r['psnr'] for r in rs]):.2f} dB, SSIM {np.mean([r['ssim'] for r in rs]):.3f}, "
              f"構図差 {np.mean([r['low_freq_mae_64px'] for r in rs]):.1f}（n={len(rs)}）")

# 生成時間（止まったもの・失敗したものは成功数に入れず、失敗として数える）
timing = []
print(f"\n{'モデル':6} {'条件':8} {'成功':>4} {'失敗':>4} {'停止':>4} {'1枚 平均':>8} {'最小':>6} {'最大':>6} {'s/step':>7} {'VRAM最大':>8} {'空きRAM最小':>10} {'swap最大':>8}")
for label in ("uc", "turbo"):
    f = src / f"{label}.json"
    if not f.exists():
        continue
    recs = json.loads(f.read_text())["records"]
    for steps, cfg in ((8, 1.0), (50, 4.0)):
        rs = [r for r in recs if r["steps"] == steps and r["cfg"] == cfg]
        ok = [r for r in rs if r.get("ok")]
        t = {"label": label, "steps": steps, "cfg": cfg, "n": len(rs), "ok": len(ok),
             "failed": len(rs) - len(ok), "stalled": sum(bool(r.get("stalled")) for r in rs)}
        if ok:
            secs = [r["sec"] for r in ok]
            dn = [r["denoise_sec"] / steps for r in ok if r.get("denoise_sec")]
            t.update(sec_mean=round(float(np.mean(secs)), 2), sec_min=min(secs), sec_max=max(secs),
                     sec_per_step=round(float(np.mean(dn)), 2) if dn else None,
                     vram_peak_mib=max(r["vram_peak_mib"] for r in rs),
                     mem_available_min_mib=min(r["mem_available_min_mib"] for r in rs),
                     swap_used_max_mib=max(r["swap_used_max_mib"] for r in rs))
        timing.append(t)
        print(f"{label:6} s{steps}/cfg{cfg:g} {t['ok']:4d} {t['failed']:4d} {t['stalled']:4d} {t.get('sec_mean', 0):8.1f} "
              f"{t.get('sec_min', 0):6.1f} {t.get('sec_max', 0):6.1f} {t.get('sec_per_step') or 0:7.2f} "
              f"{t.get('vram_peak_mib', 0):8d} {t.get('mem_available_min_mib', 0):10d} {t.get('swap_used_max_mib', 0):8d}")
(out / "metrics.json").write_text(json.dumps({"pairs": rows, "timing": timing}, ensure_ascii=False, indent=1))
