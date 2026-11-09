"""この端末で測る量子化・オフロード方式の組み合わせを決める。

``scripts/autoconfig.py`` の見積もりで「収まる」と判定した組み合わせを、すべて対象にする。
GGUF を取得済みかどうかも付ける（取得は ``bench/run.sh`` が ``scripts/download.sh`` で行う）。

使い方: plan.py [--model turbo] [--quants Q8_0,Q4_0] [--offloads te-layer,full-layer] [--json]
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

import autoconfig  # noqa: E402

GIB = 1024**3
DROP = {"nvidia", "geforce", "gpu"}


def hw_name() -> str:
    """GPU の型番から端末の呼び名を作る（例: rtx-3060、rtx-a6000、rtx-4090-laptop）。ホスト名は使わない。"""
    gpu = autoconfig.detect_or_exit().gpu_name
    words = [w for w in re.split(r"[^0-9a-z]+", gpu.lower()) if w and w not in DROP]
    return "-".join(words) or "gpu"


def plan(model: str | None, quants: list[str] | None, offloads: list[str] | None) -> dict:
    """測る組み合わせと、外した組み合わせ（理由付き）を返す。"""
    machine = autoconfig.detect_or_exit()
    m = autoconfig.get_model(model)
    runs, skipped = [], []
    for c in autoconfig.candidates(machine, m.key):
        item = {"quant": c.quant, "offload": c.offload, "gguf_file": c.gguf_file,
                "est_vram_gib": round(c.vram_bytes / GIB, 1), "est_ram_gib": round(c.ram_bytes / GIB, 1)}
        if quants and c.quant not in quants:
            continue
        if offloads and c.offload not in offloads:
            continue
        if not c.fits:
            skipped.append({**item, "reason": "見積もりが VRAM か RAM に収まらない"})
            continue
        item["downloaded"] = autoconfig.local_gguf(c.gguf_file, m.key) is not None
        runs.append(item)
    return {"model": m.key, "repo": m.repo, "revision": m.revision, "runs": runs, "skipped": skipped}


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--model", default=None, help="turbo（既定）か uc")
    p.add_argument("--quants", default=None, help="量子化を絞る（カンマ区切り）")
    p.add_argument("--offloads", default=None, help="オフロード方式を絞る（カンマ区切り）")
    p.add_argument("--json", action="store_true", help="JSON で出力する")
    p.add_argument("--hw-name", action="store_true", help="GPU の型番から作った端末の呼び名だけを出す")
    a = p.parse_args()
    if a.hw_name:
        print(hw_name())
        return
    split = lambda s: [x.strip() for x in s.split(",") if x.strip()] if s else None  # noqa: E731
    res = plan(a.model, split(a.quants), split(a.offloads))
    if a.json:
        print(json.dumps(res, ensure_ascii=False, indent=1))
        return
    print(f"モデル: {res['model']}（{res['repo']}@{res['revision'][:7]}）")
    for r in res["runs"]:
        mark = "取得済" if r["downloaded"] else "未取得"
        print(f"  測る  {r['quant']:<7}{r['offload']:<11} VRAM {r['est_vram_gib']:>5} GiB  RAM {r['est_ram_gib']:>5} GiB  {mark}")
    for r in res["skipped"]:
        print(f"  外す  {r['quant']:<7}{r['offload']:<11} VRAM {r['est_vram_gib']:>5} GiB  RAM {r['est_ram_gib']:>5} GiB  {r['reason']}")


if __name__ == "__main__":
    main()
