"""起動中の vLLM-Omni サーバーへ画像生成リクエストを送り、PNG を outputs/ に保存する。

Send a text-to-image request to a running ``scripts/serve.sh`` server.
"""

from __future__ import annotations

import argparse
import base64
import json
import time
import urllib.request
from datetime import datetime
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent


def main() -> None:
    """引数のプロンプトで /v1/images/generations を呼び、結果を保存する。

    Raises:
        urllib.error.URLError: サーバーに接続できない場合。
        KeyError: 応答に画像データが含まれていない場合。
    """
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("prompt")
    p.add_argument("--url", default="http://127.0.0.1:8091")
    p.add_argument("--size", default="1024x1024")
    p.add_argument("--steps", type=int, default=8, help="既定は Turbo 版向け。UC 版なら 50")
    p.add_argument("--cfg-scale", type=float, default=1.0, help="既定は Turbo 版向け。UC 版なら 4.0")
    p.add_argument("--negative-prompt", default=None)
    p.add_argument("--seed", type=int, default=42)
    args = p.parse_args()

    body = {
        "model": "Qwen/Qwen-Image-2.1",
        "prompt": args.prompt,
        "size": args.size,
        "seed": args.seed,
        "n": 1,
        "num_inference_steps": args.steps,
        "true_cfg_scale": args.cfg_scale,
        "response_format": "b64_json",
    }
    if args.negative_prompt:
        body["negative_prompt"] = args.negative_prompt
    req = urllib.request.Request(
        f"{args.url}/v1/images/generations",
        data=json.dumps(body).encode(),
        headers={"Content-Type": "application/json"},
    )
    t0 = time.perf_counter()
    with urllib.request.urlopen(req, timeout=1800) as r:
        resp = json.load(r)
    sec = time.perf_counter() - t0

    out_dir = PROJECT_ROOT / "outputs" / (datetime.now().strftime("%Y%m%d-%H%M%S") + "_api")
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / f"000_00_seed{args.seed}.png").write_bytes(base64.b64decode(resp["data"][0]["b64_json"]))
    (out_dir / "run.json").write_text(
        json.dumps({"request": body, "seconds": round(sec, 2)}, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print(f"{sec:.1f}s -> {out_dir}")


if __name__ == "__main__":
    main()
