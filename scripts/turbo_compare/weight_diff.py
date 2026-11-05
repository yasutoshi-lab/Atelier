"""UC 版と Turbo 版の Q8_0 GGUF で、同じ名前のテンソルを逆量子化して差を出す。

使い方: weight_diff.py <UC の gguf> <Turbo の gguf> <出力 JSON>
"""

import json
import re
import sys
from collections import defaultdict

import numpy as np
from gguf import GGUFReader
from gguf.quants import dequantize

PREFIX = "model.diffusion_model."


def deq(t) -> np.ndarray:
    return dequantize(t.data, t.tensor_type).astype(np.float32).reshape(-1)


ru, rt = GGUFReader(sys.argv[1]), GGUFReader(sys.argv[2])
tu = {t.name: t for t in ru.tensors}
tt = {t.name.removeprefix(PREFIX): t for t in rt.tensors}
rows = []
for name in sorted(tu):
    a, b = deq(tu[name]), deq(tt[name])
    na, nb = float(np.linalg.norm(a)), float(np.linalg.norm(b))
    d = float(np.linalg.norm(a - b))
    rows.append({
        "name": name,
        "type_uc": tu[name].tensor_type.name,
        "type_turbo": tt[name].tensor_type.name,
        "numel": int(a.size),
        "rel_diff": d / na if na else None,
        "cos": float(a @ b / (na * nb)) if na and nb else None,
        "identical": bool(np.array_equal(a, b)),
        "norm_ratio": nb / na if na else None,
    })
json.dump(rows, open(sys.argv[3], "w"), ensure_ascii=False, indent=1)

groups = defaultdict(list)
for r in rows:
    groups[re.sub(r"transformer_blocks\.\d+\.", "transformer_blocks.N.", r["name"])].append(r)
print(f"{'テンソル種別':58} {'個数':>4} {'相対差 平均':>11} {'最大':>8} {'cos 最小':>9} {'同一':>4}")
for key, rs in sorted(groups.items()):
    rd = [r["rel_diff"] for r in rs if r["rel_diff"] is not None]
    cs = [r["cos"] for r in rs if r["cos"] is not None]
    same = sum(r["identical"] for r in rs)
    print(f"{key:58} {len(rs):4d} {np.mean(rd):11.4f} {np.max(rd):8.4f} {np.min(cs):9.5f} {same:4d}")
allrd = [r["rel_diff"] for r in rows if r["rel_diff"] is not None]
print(f"全体: {len(rows)} 個, 相対差の中央値 {np.median(allrd):.4f}, 同一 {sum(r['identical'] for r in rows)} 個")

# 層ごとの推移（ブロック単位で、線形層の相対差の平均）
per_block = defaultdict(list)
for r in rows:
    m = re.match(r"transformer_blocks\.(\d+)\.", r["name"])
    if m and r["type_uc"] != "BF16":
        per_block[int(m.group(1))].append(r["rel_diff"])
print("ブロックごとの線形層の相対差（平均）:")
print(" ".join(f"{i}:{np.mean(v):.3f}" for i, v in sorted(per_block.items())))
