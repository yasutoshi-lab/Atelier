"""Turbo 版（Q5_K_M・full-layer・fp8_v）の生成検証（PR #25 のマージ前）。

1. text-to-image（1024×1024）
2. 参考画像 1 枚
3. 参考画像 2 枚: 順番 AB / BA × 表記（image1 タグ / the first image）× シード 2 つ。順番とラベルの対応と、OOM しないか
4. 負荷の確認: 参考画像 2 枚・CFG 4.0、参考画像 3 枚・CFG 1.0（最後に回す。OOM してもほかの結果に響かないように）

1 枚ごとに成否・所要時間・サーバーが返す VRAM ピーク（metrics.peak_memory_mb）を results.jsonl に記録する。
使い方: .venv/bin/python outputs/turbo-verify/run.py
"""

from __future__ import annotations

import base64
import json
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts"))
from imagegen import MODEL, _multipart, load_ref_images  # noqa: E402

URL = "http://127.0.0.1:8091"
OUT = Path(__file__).resolve().parent
REF_A = ROOT / "outputs/prompt-ref-test/refA/001_seed11.png"  # 架空の人物 A（赤黒チェックのシャツ・公園）
REF_B = ROOT / "outputs/prompt-ref-test/refB/001_seed12.png"  # 架空の人物 B（黄色いレインコート・白い壁）

P_TAG = ("Dress the person in image1 in the outfit worn by the person in image2. "
         "Keep the face, hairstyle, pose and background of image1 unchanged.")
P_ORD = ("Dress the person in the first image in the outfit worn by the person in the second image. "
         "Keep the face, hairstyle, pose and background of the first image unchanged.")


class GpuSampler:
    """nvidia-smi で GPU 全体の使用量を 0.5 秒ごとに取り、区間の最大値を返す。"""

    def __init__(self) -> None:
        self.peak = 0
        self._stop = threading.Event()
        self._t = threading.Thread(target=self._run, daemon=True)
        self._t.start()

    def _run(self) -> None:
        while not self._stop.is_set():
            try:
                v = int(subprocess.check_output(
                    ["nvidia-smi", "--query-gpu=memory.used", "--format=csv,noheader,nounits"], text=True).split()[0])
                self.peak = max(self.peak, v)
            except (subprocess.SubprocessError, ValueError, IndexError):
                pass
            time.sleep(0.5)

    def reset(self) -> None:
        self.peak = 0


def gen(name: str, prompt: str, *, seed: int, size: str, refs: list[Path] | None = None,
        steps: int = 8, cfg: float = 1.0, negative: str | None = None, sampler: GpuSampler) -> dict:
    body = {"model": MODEL, "prompt": prompt, "size": size, "n": 1, "seed": seed, "num_inference_steps": steps,
            "true_cfg_scale": cfg, "response_format": "b64_json", "output_format": "png"}
    if negative:
        body["negative_prompt"] = negative
    if refs:
        data, ctype = _multipart(body, load_ref_images(refs))
        req = urllib.request.Request(f"{URL}/v1/images/edits", data=data, headers={"Content-Type": ctype})
    else:
        req = urllib.request.Request(f"{URL}/v1/images/generations", data=json.dumps(body).encode(),
                                     headers={"Content-Type": "application/json"})
    rec = {"name": name, "seed": seed, "size": size, "steps": steps, "cfg": cfg,
           "refs": [str(r.relative_to(ROOT)) for r in refs or []], "prompt": prompt}
    sampler.reset()
    t0 = time.perf_counter()
    try:
        with urllib.request.urlopen(req, timeout=900) as r:
            resp = json.load(r)
        (OUT / f"{name}.png").write_bytes(base64.b64decode(resp["data"][0]["b64_json"]))
        rec.update(ok=True, peak_mib=(resp.get("metrics") or {}).get("peak_memory_mb"))
    except urllib.error.HTTPError as e:
        rec.update(ok=False, error=f"HTTP {e.code}: {e.read().decode(errors='replace')[:400]}")
    except Exception as e:  # noqa: BLE001  接続断なども記録して続ける
        rec.update(ok=False, error=f"{type(e).__name__}: {e}")
    rec.update(seconds=round(time.perf_counter() - t0, 1), gpu_peak_mib=sampler.peak)
    print(json.dumps({k: v for k, v in rec.items() if k != "prompt"}, ensure_ascii=False), flush=True)
    with (OUT / "results.jsonl").open("a", encoding="utf-8") as f:
        f.write(json.dumps(rec, ensure_ascii=False) + "\n")
    return rec


def main() -> None:
    for _ in range(200):
        try:
            urllib.request.urlopen(f"{URL}/health", timeout=3)
            break
        except OSError:
            time.sleep(3)
    s = GpuSampler()
    gen("warmup", "A red apple on a white table", seed=0, size="1024x1024", sampler=s)  # CUDA グラフの取り込み

    # 1. text-to-image
    t2i = {
        "apple": "A glossy red apple on a rustic wooden table, soft window light, shallow depth of field",
        "cafe": "A cozy street cafe at dusk with a wooden sign that reads OPEN, warm lights, people walking by",
    }
    for k, p in t2i.items():
        for seed in (1, 2):
            gen(f"t2i_{k}_s{seed}", p, seed=seed, size="1024x1024", sampler=s)

    # 2. 参考画像 1 枚（出力は参考画像と同じ 896×1184）
    one = {
        "snow": "Turn this into a snowy winter scene. Keep the person, pose and clothing unchanged.",
        "sweater": "Change the shirt of the person to a green knit sweater. Keep everything else unchanged.",
    }
    for k, p in one.items():
        for seed in (1, 2):
            gen(f"ref1_{k}_s{seed}", p, seed=seed, size="896x1184", refs=[REF_A], sampler=s)

    # 3. 参考画像 2 枚（順番を入れ替えると結果も入れ替わるか）
    for order, refs in (("AB", [REF_A, REF_B]), ("BA", [REF_B, REF_A])):
        for k, p in (("tag", P_TAG), ("ordinal", P_ORD)):
            for seed in (1, 2):
                gen(f"ref2_{order}_{k}_s{seed}", p, seed=seed, size="896x1184", refs=refs, sampler=s)

    # 4. 負荷の確認
    gen("stress_ref2_cfg4", P_ORD, seed=1, size="896x1184", refs=[REF_A, REF_B], cfg=4.0, negative=" ", sampler=s)
    gen("stress_ref3_cfg1",
        "Dress the person in the first image in the outfit of the person in the second image, "
        "and place them in the cafe from the third image.",
        seed=1, size="896x1184", refs=[REF_A, REF_B, OUT / "t2i_cafe_s1.png"], sampler=s)
    print("DONE", flush=True)


if __name__ == "__main__":
    main()
