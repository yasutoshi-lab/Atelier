"""MiniMax-H3 の動画（mp4）を、基準（上流の BF16）と比べる（#158）。

使い方: compare.py --ref <基準のディレクトリ> <比べるディレクトリ>... [--json <出力>]

- 同じファイル名（条件・プロンプト・シード）の動画どうしを比べる
- 映像はフレームごとの PSNR（dB）の平均と最小、音声はステレオを並べた波形の SN 比（dB）
- mp4（H.264・AAC）の圧縮の誤差を含むので、同じ動画でも 99 にはならないことがある
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import av
import numpy as np


def frames(path: Path) -> np.ndarray:
    with av.open(str(path)) as c:
        return np.stack([f.to_ndarray(format="rgb24") for f in c.decode(video=0)]).astype(np.float64)


def audio(path: Path) -> np.ndarray | None:
    with av.open(str(path)) as c:
        if not c.streams.audio:
            return None
        chunks = [f.to_ndarray() for f in c.decode(audio=0)]
    a = np.concatenate([x if x.ndim == 2 else x[None] for x in chunks], axis=1).astype(np.float64)
    return a


def psnr(a: np.ndarray, b: np.ndarray) -> float:
    mse = float(((a - b) ** 2).mean())
    return 99.0 if mse == 0 else 10 * np.log10(255.0**2 / mse)


def compare(ref: Path, other: Path) -> dict:
    fa, fb = frames(ref), frames(other)
    n = min(len(fa), len(fb))
    per = [psnr(fa[i], fb[i]) for i in range(n)]
    out = {"frames": [len(fa), len(fb)], "psnr_mean": round(float(np.mean(per)), 2), "psnr_min": round(float(np.min(per)), 2),
           "psnr_first": round(per[0], 2), "psnr_last": round(per[-1], 2)}
    aa, ab = audio(ref), audio(other)
    if aa is not None and ab is not None:
        m = min(aa.shape[1], ab.shape[1])
        noise = float(((aa[:, :m] - ab[:, :m]) ** 2).sum())
        sig = float((aa[:, :m] ** 2).sum())
        out["audio_snr"] = 99.0 if noise == 0 else round(10 * np.log10(sig / noise), 2)
    return out


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("--ref", type=Path, required=True)
    p.add_argument("dirs", type=Path, nargs="+")
    p.add_argument("--json", type=Path)
    a = p.parse_args()
    res = {}
    for d in a.dirs:
        for f in sorted(a.ref.glob("*.mp4")):
            if (d / f.name).is_file():
                r = compare(f, d / f.name)
                res[f"{d.name}/{f.name}"] = r
                print(d.name, f.name, json.dumps(r), flush=True)
    if a.json:
        a.json.write_text(json.dumps(res, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
