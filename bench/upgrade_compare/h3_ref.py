"""上流の vLLM-Omni で MiniMax-H3-Image を動かし、画質と速度の基準（BF16）を取る（#90）。

使い方: h3_ref.py --url http://127.0.0.1:8093 --out <出力先> [--model MiniMaxAI/MiniMax-H3-Image]
                 [--ref2 <2 枚目の参照画像>] [--only t2i,edit,edit2] [--extra JSON]

サーバーは先に起動しておく（量子化なし。例: 1 GPU で DiT を常駐させ、text encoder を層単位で流す）::

    CUDA_VISIBLE_DEVICES=1 .venv/bin/vllm serve <公式のスナップショット> --omni --num-gpus 1 \\
      --served-model-name MiniMaxAI/MiniMax-H3-Image \\
      --diffusion-offload-config '{"mode":"layer","components":["text_encoder"]}' --port 8093

- 条件は #89 の sd.cpp での評価と同じプロンプト・シード（bench/measure.py と同じ）。1024×1024、6 ステップ、CFG なし
- 編集は ``bench/assets/ref_apple.jpg`` 1 枚で、プロンプトの前に ``Edit <Picture 1>. `` を付ける（#89 と同じ）
- 乱数は CPU で作る（``generator_device=cpu``）。GPU によらず同じ初期ノイズになるので、#91・#95 の比較の基準に使える
- ``--ref2`` を渡すと、参照画像 2 枚の編集（``edit2``。1 プロンプト × 2 シード）も作る（#91）
- 各条件の最初に、計測しない 1 枚を作る（CUDA グラフの取り込みなど）
- ``<出力先>/result.json`` に、1 枚ごとの秒数とサーバーが返す ``metrics`` を書く
"""

from __future__ import annotations

import argparse
import base64
import json
import time
import urllib.request
import uuid
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
T2I_PROMPTS = [
    "A red apple on a wooden table, soft window light, photorealistic",
    "A cozy cafe interior with wooden chairs and a chalkboard menu that reads 'OPEN', warm evening light",
    "A watercolor painting of a mountain lake at sunrise with a small boat",
    "Portrait of an elderly fisherman with a knitted cap, detailed skin texture, overcast light",
]
EDIT_PROMPTS = [
    "Edit <Picture 1>. Replace the red apple with a green pear. Keep everything else unchanged.",
    "Edit <Picture 1>. Change the wooden table to white marble. Keep the apple and the lighting unchanged.",
]
# 参照画像 2 枚の編集（#91）。1 枚目は ref_apple.jpg、2 枚目は --ref2
EDIT2_PROMPTS = [
    "Edit <Picture 2>. Put the red apple from <Picture 1> on the wooden table in <Picture 2>. Keep everything else unchanged.",
]
SEEDS = [1, 2]
SIZE = "1024x1024"
STEPS = 6


def _post(req: urllib.request.Request, timeout: float) -> tuple[bytes, float, dict]:
    t0 = time.perf_counter()
    with urllib.request.urlopen(req, timeout=timeout) as r:
        resp = json.load(r)
    sec = time.perf_counter() - t0
    return base64.b64decode(resp["data"][0]["b64_json"]), sec, resp.get("metrics") or {}


# モデル固有の値（min_generation_area など）。vLLM-Omni は本文の ``extra_params`` の中だけを読み、本文の直下に置くと
# 黙って捨てる。/v1/images/edits（multipart）には渡す欄が無いので、t2i にだけ付ける（#95）
EXTRA: dict = {}


def t2i(url: str, model: str, prompt: str, seed: int, timeout: float) -> tuple[bytes, float, dict]:
    body = {"model": model, "prompt": prompt, "size": SIZE, "n": 1, "seed": seed, "num_inference_steps": STEPS,
            "generator_device": "cpu", "response_format": "b64_json", "output_format": "png"}
    if EXTRA:
        body["extra_params"] = EXTRA
    req = urllib.request.Request(f"{url}/v1/images/generations", data=json.dumps(body).encode(),
                                 headers={"Content-Type": "application/json"})
    return _post(req, timeout)


def edit(url: str, model: str, prompt: str, seed: int, image: Path | list[Path], timeout: float) -> tuple[bytes, float, dict]:
    fields = {"model": model, "prompt": prompt, "size": SIZE, "n": "1", "seed": str(seed),
              "num_inference_steps": str(STEPS), "generator_device": "cpu", "response_format": "b64_json",
              "output_format": "png"}
    boundary = uuid.uuid4().hex
    parts = []
    for k, v in fields.items():
        parts.append(f'--{boundary}\r\nContent-Disposition: form-data; name="{k}"\r\n\r\n{v}\r\n'.encode())
    for img in image if isinstance(image, list) else [image]:
        ctype = "image/png" if img.suffix.lower() == ".png" else "image/jpeg"
        parts.append(f'--{boundary}\r\nContent-Disposition: form-data; name="image"; filename="{img.name}"\r\n'
                     f"Content-Type: {ctype}\r\n\r\n".encode() + img.read_bytes() + b"\r\n")
    parts.append(f"--{boundary}--\r\n".encode())
    req = urllib.request.Request(f"{url}/v1/images/edits", data=b"".join(parts),
                                 headers={"Content-Type": f"multipart/form-data; boundary={boundary}"})
    return _post(req, timeout)


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--url", default="http://127.0.0.1:8093")
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--model", default="MiniMaxAI/MiniMax-H3-Image")
    p.add_argument("--timeout", type=float, default=1200)
    p.add_argument("--ref2", type=Path, help="2 枚目の参照画像（参照画像 2 枚の編集を作る）")
    p.add_argument("--only", default="", help="作る条件（t2i,edit,edit2 のカンマ区切り。既定はすべて）")
    p.add_argument("--extra", default="", help='t2i の要求の extra_params に入れる値（JSON。例: {"min_generation_area": 1024}。#95）')
    a = p.parse_args()
    if a.extra:
        EXTRA.update(json.loads(a.extra))
    a.out.mkdir(parents=True, exist_ok=True)
    ref = ROOT / "bench/assets/ref_apple.jpg"
    records = []
    jobs = [("t2i", i, pr) for i, pr in enumerate(T2I_PROMPTS)] + [("edit", i, pr) for i, pr in enumerate(EDIT_PROMPTS)]
    if a.ref2:
        jobs += [("edit2", i, pr) for i, pr in enumerate(EDIT2_PROMPTS)]
    if a.only:
        jobs = [j for j in jobs if j[0] in a.only.split(",")]
    warmed = set()
    for cond, pi, prompt in jobs:
        refs = [ref, a.ref2] if cond == "edit2" else ref
        run = (lambda s, pr=prompt: t2i(a.url, a.model, pr, s, a.timeout)) if cond == "t2i" else \
              (lambda s, pr=prompt, rf=refs: edit(a.url, a.model, pr, s, rf, a.timeout))
        if cond not in warmed:
            _, sec, _ = run(0)
            print(f"warmup {cond} {sec:.2f}s", flush=True)
            warmed.add(cond)
        for seed in SEEDS:
            png, sec, metrics = run(seed)
            name = f"{cond}_p{pi}_s{seed}.png"
            (a.out / name).write_bytes(png)
            records.append({"file": name, "cond": cond, "prompt": prompt, "seed": seed, "sec": round(sec, 3),
                            "metrics": metrics})
            print(f"{name} {sec:.2f}s {metrics.get('peak_memory_mb', '')}", flush=True)
    (a.out / "result.json").write_text(json.dumps({"size": SIZE, "steps": STEPS, "records": records},
                                                  ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
