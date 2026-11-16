"""参考画像ありの編集の速さを、サーバーを起動し直しながら何度も測る（#90 の「編集が約 14% 遅い」の確認）。

使い方: repeat_ref.py --root <リポジトリ> --out <出力先> --label <old|new>-<回> [--config turbo:Q8_0:Q8_0:none]
        [--seeds 1-5] [--port 8094] [--allow-foreign]

- ``--root`` のリポジトリの ``scripts/serve.sh`` と ``.venv`` でサーバーを起動する（gen.py と同じ）
- 最初の 1 枚（形ごとの調整・CUDA グラフの取り込み）は捨て、bench/measure.py の編集の 2 プロンプト × ``--seeds`` を測る
- ``<出力先>/<label>.json`` に 1 枚ごとの秒数を書く。統計は ``repeat_stats.py`` で出す
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

PROMPTS = [
    "Replace the red apple with a green pear. Keep everything else unchanged.",
    "Change the wooden table to white marble. Keep the apple and the lighting unchanged.",
]


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--root", type=Path, required=True)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--label", required=True)
    p.add_argument("--config", default="turbo:Q8_0:Q8_0:none")
    p.add_argument("--seeds", default="1-5")
    p.add_argument("--port", type=int, default=8094)
    p.add_argument("--load-timeout", type=float, default=900)
    p.add_argument("--allow-foreign", action="store_true")
    a = p.parse_args()
    root = a.root.resolve()
    sys.path.insert(0, str(root / "scripts"))
    sys.path.insert(0, str(root / "bench"))
    from imagegen import load_ref_images, request_image, resolve_size
    import server_manager
    from server_manager import ServerManager

    if a.allow_foreign:
        server_manager._foreign_servers = lambda own_pgid: []
    lo, hi = (int(x) for x in a.seeds.split("-"))
    seeds = list(range(lo, hi + 1))
    model, dit, te, offload = a.config.split(":")
    out = a.out / a.config.replace(":", "_")
    out.mkdir(parents=True, exist_ok=True)
    url = f"http://127.0.0.1:{a.port}"
    m = ServerManager(url, state_file=out / f"{a.label}-state.json", log_dir=out / "logs")
    extra = {"QWEN_FALLBACK": "0", "QWEN_MODE": "accuracy", "QWEN_TE_QUANT": te}
    print(f"[{a.label}] {m.start(dit, offload, extra_env=extra, model=model)}", flush=True)
    t0 = time.time()
    while (st := m.status()).state not in ("ready", "exited") and time.time() - t0 < a.load_timeout:
        time.sleep(2)
    rec: dict = {"label": a.label, "config": a.config, "load_state": st.state, "load_sec": round(time.time() - t0, 1),
                 "times": []}
    try:
        if st.state != "ready":
            rec["error"] = m.log_tail(40)
            return
        refs = load_ref_images([root / "bench/assets/ref_apple.jpg"])
        size = resolve_size("auto", refs)
        _, warm = request_image(url, PROMPTS[0], size=size, seed=0, steps=8, cfg_scale=1.0, negative_prompt=" ",
                                timeout=600, images=refs)
        rec["warmup_sec"] = round(warm, 3)
        for pi, prompt in enumerate(PROMPTS):
            for seed in seeds:
                _, sec = request_image(url, prompt, size=size, seed=seed, steps=8, cfg_scale=1.0, negative_prompt=" ",
                                       timeout=600, images=refs)
                rec["times"].append({"prompt": pi, "seed": seed, "sec": round(sec, 4)})
        ts = [t["sec"] for t in rec["times"]]
        print(f"  warmup {warm:.2f}s  mean {sum(ts) / len(ts):.3f}s  min {min(ts):.3f}  max {max(ts):.3f}", flush=True)
    finally:
        print(f"  {m.stop()}", flush=True)
        (out / f"{a.label}.json").write_text(json.dumps(rec, ensure_ascii=False, indent=1))
        time.sleep(10)


if __name__ == "__main__":
    main()
