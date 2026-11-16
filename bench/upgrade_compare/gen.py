"""vLLM-Omni の版を上げる前後で、同じ条件の画像・説明文・訳文を作って保存する（#90）。

使い方: gen.py --root <リポジトリ> --out <出力先> [--configs turbo:Q8_0:Q8_0:full-layer,...] [--port 8091]

- ``--root`` のリポジトリの ``scripts/serve.sh`` と ``.venv`` でサーバーを起動する。古い版と新しい版のリポジトリを
  それぞれ指定して 2 回流し、``compare.py`` で突き合わせる
- 組（``モデル:DiT:TE:オフロード``。TE が ``-`` なら safetensors の TE）ごとに ``<出力先>/<組>/`` に画像と ``result.json`` を書く。
  ``result.json`` があれば飛ばす（途中から再開できる）
- 条件は bench/measure.py と同じプロンプト・シード・参考画像。UC 版は 50 ステップで遅いので、各条件の最初のプロンプトだけ
- 説明文と訳文は ``temperature=0`` で作る
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

CONDITIONS = {
    "t2i": {
        "size": "1024x1024",
        "refs": [],
        "prompts": [
            "A red apple on a wooden table, soft window light, photorealistic",
            "A cozy cafe interior with wooden chairs and a chalkboard menu that reads 'OPEN', warm evening light",
            "A watercolor painting of a mountain lake at sunrise with a small boat",
            "Portrait of an elderly fisherman with a knitted cap, detailed skin texture, overcast light",
        ],
        "seeds": [1, 2],
    },
    "ref": {
        "size": "auto",
        "refs": ["bench/assets/ref_apple.jpg"],
        "prompts": [
            "Replace the red apple with a green pear. Keep everything else unchanged.",
            "Change the wooden table to white marble. Keep the apple and the lighting unchanged.",
        ],
        "seeds": [1, 2],
    },
}
# モデルごとのステップ数と CFG（アプリの既定と同じ）
MODEL_STEPS = {"turbo": (8, 1.0), "uc": (50, 4.0)}
DESCRIBE_PROMPTS = ["", "Describe this image in one short English sentence."]
TRANSLATIONS = [
    ("木のテーブルの上に赤いりんご。窓からのやわらかい光、写真のように", "en"),
    ("A watercolor painting of a mountain lake at sunrise with a small boat", "ja"),
]
DEFAULT_CONFIGS = ",".join([
    "turbo:Q8_0:Q8_0:full-layer",
    "turbo:IQ4_XS:Q8_0:te-layer",
    "turbo:IQ3_S:IQ3_S:full-layer",
    "uc:Q8_0:-:full-layer",
])


def parse_args() -> argparse.Namespace:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--root", type=Path, required=True, help="サーバーを起動するリポジトリ（.venv があること）")
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--configs", default=DEFAULT_CONFIGS)
    p.add_argument("--port", type=int, default=8091)
    p.add_argument("--load-timeout", type=float, default=900)
    p.add_argument("--timeout", type=float, default=1200, help="1 リクエストのタイムアウト秒数")
    p.add_argument("--allow-foreign", action="store_true",
                   help="ほかの vLLM（別の GPU で動くコンテナなど）が動いていても起動する。GPU は CUDA_VISIBLE_DEVICES で分けること")
    return p.parse_args()


def main() -> None:
    args = parse_args()
    root = args.root.resolve()
    sys.path.insert(0, str(root / "scripts"))
    sys.path.insert(0, str(root / "bench"))
    from imagegen import describe_error, load_ref_images, request_description, request_image, request_translation, resolve_size
    import server_manager
    from server_manager import ServerManager

    if args.allow_foreign:
        server_manager._foreign_servers = lambda own_pgid: []

    url = f"http://127.0.0.1:{args.port}"
    args.out.mkdir(parents=True, exist_ok=True)
    for spec in args.configs.split(","):
        model, dit, te, offload = spec.split(":")
        label = f"{model}_{dit}_{te.replace('-', 'st')}_{offload}"
        d = args.out / label
        if (d / "result.json").exists():
            print(f"[{label}] 済み", flush=True)
            continue
        d.mkdir(parents=True, exist_ok=True)
        # 落ちたときに 1 段下の組で起動し直すと比べられなくなるので止める（#104）
        extra = {"QWEN_FALLBACK": "0", "QWEN_MODE": "accuracy"} | ({"QWEN_TE_QUANT": te} if te != "-" else {})
        m = ServerManager(url, state_file=d / "serve-state.json", log_dir=d / "logs")
        print(f"[{label}] {m.start(dit, offload, extra_env=extra, model=model)}", flush=True)
        t0 = time.time()
        while True:
            st = m.status()
            if st.state in ("ready", "exited") or time.time() - t0 > args.load_timeout:
                break
            time.sleep(2)
        result: dict = {"config": spec, "load_state": st.state, "load_sec": round(time.time() - t0, 1), "images": [],
                        "describe": [], "translate": []}
        print(f"  {st.state} {result['load_sec']}s", flush=True)
        try:
            if st.state != "ready":
                result["error"] = m.log_tail(60)
                continue
            steps, cfg = MODEL_STEPS[model]
            for cond_name, cond in CONDITIONS.items():
                refs = load_ref_images([root / r for r in cond["refs"]]) if cond["refs"] else []
                size = resolve_size(cond["size"], refs)
                prompts = cond["prompts"][:1] if model == "uc" else cond["prompts"]
                for pi, prompt in enumerate(prompts):
                    for seed in cond["seeds"]:
                        name = f"{cond_name}_p{pi}_s{seed}.png"
                        rec = {"file": name, "cond": cond_name, "prompt": prompt, "seed": seed}
                        metrics: dict = {}
                        try:
                            png, sec = request_image(url, prompt, size=size, seed=seed, steps=steps, cfg_scale=cfg,
                                                     negative_prompt=" ", timeout=args.timeout, images=refs,
                                                     metrics=metrics)
                            (d / name).write_bytes(png)
                            rec |= {"sec": round(sec, 2), "metrics": metrics}
                        except Exception as e:  # noqa: BLE001
                            rec["error"] = describe_error(e)
                        print(f"  {name} {rec.get('sec', rec.get('error'))}", flush=True)
                        result["images"].append(rec)
            refs = load_ref_images([root / "bench/assets/ref_apple.jpg"])
            for prompt in DESCRIBE_PROMPTS:
                try:
                    r = request_description(url, refs, prompt, max_tokens=128, temperature=0, timeout=args.timeout)
                    result["describe"].append({"prompt": prompt, **r})
                except Exception as e:  # noqa: BLE001
                    result["describe"].append({"prompt": prompt, "error": describe_error(e)})
                print(f"  describe {result['describe'][-1].get('seconds', result['describe'][-1].get('error'))}", flush=True)
            for text, target in TRANSLATIONS:
                try:
                    r = request_translation(url, text, target, timeout=args.timeout)
                    result["translate"].append({"source": text, "target": target, **r})
                except Exception as e:  # noqa: BLE001
                    result["translate"].append({"source": text, "target": target, "error": describe_error(e)})
                print(f"  translate {result['translate'][-1].get('seconds', result['translate'][-1].get('error'))}",
                      flush=True)
        finally:
            print(f"  {m.stop()}", flush=True)
            (d / "result.json").write_text(json.dumps(result, ensure_ascii=False, indent=1))
            time.sleep(15)


if __name__ == "__main__":
    main()
