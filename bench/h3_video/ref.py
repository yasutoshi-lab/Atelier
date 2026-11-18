"""MiniMax-H3（動画＋音声）を vLLM-Omni のサーバーで生成し、時間と動画を残す（#158）。

上流の BF16 の基準と、GGUF（プラグイン）の結果を同じ条件で作って比べるためのもの。

使い方: ref.py --url http://127.0.0.1:8094 --out <出力先> [--model MiniMaxAI/MiniMax-H3] [--only t2va,i2va]
                [--steps 20] [--frames 107] [--size 864x480]

- 条件は 864×480・107 フレーム（4.46 秒）・24 fps・20 ステップ・CFG 1.0。GGUF の README（stable-diffusion.cpp）は 56 フレームだが、
  vLLM-Omni は出力を 4〜15 秒に限り、フレーム数を 17n+5 に揃えるので、4 秒以上でいちばん短い 107 フレームにする
- 乱数は CPU で作る（``generator_device=cpu``）。GPU によらず同じ初期ノイズにして、BF16 と GGUF の動画を比べられるようにする
- 各条件の最初に、計測しない 1 本を作る（CUDA グラフの取り込みなど）。``--no-warmup`` で省く
- ``<出力先>/result.json`` に、1 本ごとの秒数とサーバーが返すヘッダー（段階ごとの時間・メモリのピーク）を書く
"""

from __future__ import annotations

import argparse
import json
import time
import urllib.request
import uuid
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
T2VA_PROMPTS = [
    "A silver tabby kitten surfs on a tropical ocean wave, riding a white surfboard. Cinematic tracking shot, "
    "bright sunlight. Upbeat surf-rock music.",
    "An elderly fisherman with a knitted cap mends a net on a wooden pier at dawn, seagulls calling, "
    "gentle waves lapping against the posts.",
]
I2VA_PROMPTS = [
    "The camera slowly pushes in on the red apple while soft window light shifts across the wooden table. "
    "Calm ambient piano music.",
]
SEEDS = [1]


def _multipart(fields: dict[str, str], files: dict[str, Path]) -> tuple[bytes, str]:
    boundary = uuid.uuid4().hex
    out = bytearray()
    for k, v in fields.items():
        out += f"--{boundary}\r\nContent-Disposition: form-data; name=\"{k}\"\r\n\r\n{v}\r\n".encode()
    for k, p in files.items():
        ctype = "image/png" if p.suffix == ".png" else "image/jpeg"
        out += (f"--{boundary}\r\nContent-Disposition: form-data; name=\"{k}\"; filename=\"{p.name}\"\r\n"
                f"Content-Type: {ctype}\r\n\r\n").encode() + p.read_bytes() + b"\r\n"
    out += f"--{boundary}--\r\n".encode()
    return bytes(out), f"multipart/form-data; boundary={boundary}"


def generate(url: str, fields: dict[str, str], files: dict[str, Path], timeout: float) -> tuple[bytes, float, dict]:
    body, ctype = _multipart(fields, files)
    req = urllib.request.Request(f"{url}/v1/videos/sync", data=body, headers={"Content-Type": ctype})
    t0 = time.perf_counter()
    with urllib.request.urlopen(req, timeout=timeout) as r:
        data = r.read()
        headers = {k: r.headers.get(k) for k in ("X-Inference-Time-S", "X-Stage-Durations", "X-Peak-Memory-MB")}
    return data, time.perf_counter() - t0, headers


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("--url", default="http://127.0.0.1:8094")
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--model", default="MiniMaxAI/MiniMax-H3")
    p.add_argument("--only", default="t2va,i2va")
    p.add_argument("--steps", type=int, default=20)
    p.add_argument("--frames", type=int, default=107)
    p.add_argument("--size", default="864x480")
    p.add_argument("--image", type=Path, default=ROOT / "bench/assets/ref_apple.jpg", help="i2va の先頭フレーム")
    p.add_argument("--timeout", type=float, default=7200)
    p.add_argument("--no-warmup", action="store_true")
    a = p.parse_args()
    a.out.mkdir(parents=True, exist_ok=True)
    w, h = (int(x) for x in a.size.split("x"))
    base = {"model": a.model, "width": str(w), "height": str(h), "num_frames": str(a.frames), "fps": "24",
            "num_inference_steps": str(a.steps), "guidance_scale": "1.0",
            # t2va は aspect_ratio が要る（幅・高さを渡せばそちらが優先される）
            "extra_params": json.dumps({"generator_device": "cpu", "aspect_ratio": "16:9"})}
    conds = {"t2va": (T2VA_PROMPTS, {}), "i2va": (I2VA_PROMPTS, {"input_reference": a.image})}
    result = {"url": a.url, "model": a.model, "size": a.size, "frames": a.frames, "steps": a.steps, "records": []}
    for key in [c for c in a.only.split(",") if c]:
        prompts, files = conds[key]
        if not a.no_warmup:
            _, sec, _ = generate(a.url, {**base, "prompt": prompts[0], "seed": "0"}, files, a.timeout)
            print(f"warmup {key}: {sec:.1f}s", flush=True)
            result.setdefault("warmup", {})[key] = round(sec, 2)
        for pi, prompt in enumerate(prompts):
            for seed in SEEDS:
                data, sec, headers = generate(a.url, {**base, "prompt": prompt, "seed": str(seed)}, files, a.timeout)
                name = f"{key}_p{pi}_seed{seed}.mp4"
                (a.out / name).write_bytes(data)
                rec = {"cond": key, "prompt": pi, "seed": seed, "sec": round(sec, 2), "file": name, **headers}
                result["records"].append(rec)
                print(json.dumps(rec, ensure_ascii=False), flush=True)
                (a.out / "result.json").write_text(json.dumps(result, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
