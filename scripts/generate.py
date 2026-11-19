"""Qwen-Image-2.1 (Q8_0 GGUF) のオフライン画像生成スクリプト。

vLLM-Omni の ``Omni`` エンジンでテキストから画像を生成し、``outputs/<実行ID>/`` に
PNG と生成条件（JSON）を保存する。transformer の重みだけを GGUF から読み、
text encoder・VAE・scheduler・tokenizer はベースモデル ``Qwen/Qwen-Image-2.1`` から読む。
どちらも HuggingFace のデフォルトキャッシュ（``~/.cache/huggingface/hub``）を使う。

Offline text-to-image generation for Qwen-Image-2.1 with a Q8_0 GGUF transformer.
"""

from __future__ import annotations

import argparse
import os
import sys
import json
import platform
import time
from datetime import datetime
from pathlib import Path
from typing import Any

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_BASE_MODEL = "Qwen/Qwen-Image-2.1"

sys.path.insert(0, str(Path(__file__).resolve().parent))
import autoconfig  # noqa: E402  同じディレクトリの自動選択モジュール


def parse_args() -> argparse.Namespace:
    """コマンドライン引数を解釈する。

    Returns:
        argparse.Namespace: 解釈済みの引数。

    Raises:
        SystemExit: 引数が不正な場合（argparse の既定動作）。
    """
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--prompt", help="生成プロンプト。--prompt-file と排他")
    p.add_argument("--prompt-file", type=Path, help="1 行 1 プロンプトのテキストファイル（# 始まりと空行は無視）")
    p.add_argument("--negative-prompt", default=None)
    p.add_argument("--base-model", default=None,
                   help="パイプラインのディレクトリかリポジトリ名。既定はモデル種別のベースモデルの設定類と GGUF のリポジトリの VAE を"
                   f"並べたもの（autoconfig.pipeline_dir。qwen は {DEFAULT_BASE_MODEL}）")
    p.add_argument(
        "--model-type",
        default=None,
        choices=list(autoconfig.MODEL_TYPES),
        help="モデル種別（qwen: Qwen-Image-2.1、minimax: MiniMax-H3-Image。既定は環境変数 ATELIER_MODEL_TYPE、無ければ qwen。#136）",
    )
    p.add_argument(
        "--model",
        default=None,
        choices=list(autoconfig.MODELS),
        help="モデル種別の中の版（qwen は turbo / uc）。既定は qwen なら QWEN_MODEL、無ければモデル種別の既定の版。"
        "--steps・--cfg-scale の既定値もこれに合わせる（turbo: 8・1.0、uc: 50・4.0、h3: 6・1.0）",
    )
    p.add_argument(
        "--quant",
        default=os.environ.get("QWEN_QUANT", "auto"),
        help="GGUF の量子化（auto / BF16 / Q8_0 / Q6_K / Q5_K_M / Q4_K_M / IQ4_XS / IQ3_S など。UC 版は Q4_0 も）。既定は端末に合わせて自動",
    )
    p.add_argument(
        "--gguf",
        default=None,
        help="GGUF を直接指定する（ローカル .gguf / repo/file.gguf）。--quant より優先。"
        "既定は取得済みの量子化から選び、キャッシュ内のパスを渡す",
    )
    p.add_argument("--height", type=int, default=1024)
    p.add_argument("--width", type=int, default=1024)
    p.add_argument("--steps", type=int, default=None, help="既定はモデルに合わせる")
    p.add_argument("--cfg-scale", type=float, default=None, help="true_cfg_scale。1.0 で CFG なし。既定はモデルに合わせる")
    p.add_argument("--seed", type=int, default=42)
    p.add_argument("--num-images", type=int, default=1, help="プロンプトごとの生成枚数")
    p.add_argument(
        "--offload",
        choices=["auto", *autoconfig.MODES],
        default=os.environ.get("QWEN_OFFLOAD", "auto"),
        help="オフロード方式。none=全部 GPU、te-layer=text encoder を層単位で CPU から流す、"
        "full-layer=DiT も層単位で流す（VRAM 8 GB 級向け。遅い）。既定は端末に合わせて自動",
    )
    p.add_argument("--no-vae-tiling", action="store_true", help="VAE のタイル分割デコードを無効化する（qwen のみ）")
    p.add_argument("--enforce-eager", action="store_true", help="torch.compile と CUDA Graph を無効化する")
    p.add_argument("--run-name", default=None, help="出力ディレクトリ名に付ける任意のラベル")
    p.add_argument("--output-root", type=Path, default=PROJECT_ROOT / "outputs")
    args = p.parse_args()
    if bool(args.prompt) == bool(args.prompt_file):
        p.error("--prompt と --prompt-file のどちらか一方を指定してください")
    if args.height % 32 or args.width % 32:
        p.error("--height / --width は 32 の倍数にしてください")
    # --gguf が無ければ取得済みの量子化から選ぶ。repo/file.gguf で渡すと配布元の main を見にいき、
    # Turbo 版への差し替え（#5）で失敗するので、固定リビジョンのキャッシュ内のパスを渡す
    model = autoconfig.get_model(args.model, args.model_type)
    args.model = model.key
    mt = autoconfig.MODEL_TYPES[model.model_type]
    args.model_type = mt.key
    if mt.serve_note:
        sys.exit(mt.serve_note)
    if mt.output != "image":
        sys.exit(f"{mt.label}は動画のモデルです。このスクリプトは画像だけを作ります（動画は Web アプリから。#160）")
    args.base_model = args.base_model or mt.base_repo
    args.steps = model.steps if args.steps is None else args.steps
    args.cfg_scale = model.cfg_scale if args.cfg_scale is None else args.cfg_scale
    if mt.key == "minimax":
        # PDD（6 本の出力ヘッド）と CFG の蒸留のため、ステップ数・CFG・ネガティブプロンプト・枚数は変えられない
        if (args.steps, args.cfg_scale) != (model.steps, model.cfg_scale):
            sys.exit(f"MiniMax-H3-Image は {model.steps} ステップ・CFG なし（--cfg-scale 1.0）だけで動きます")
        if args.negative_prompt:
            sys.exit("MiniMax-H3-Image はネガティブプロンプトを使えません")
        if args.num_images != 1:
            sys.exit("MiniMax-H3-Image は 1 回に 1 枚だけ作ります（--num-images 1）")
    # 量子化（DiT・TE）とオフロード方式は、QWEN_MODE（既定 balance）の予算の中から選ぶ（#103）
    pick = autoconfig.choose(
        autoconfig.detect_or_exit(), args.quant, args.offload, local_only=args.gguf is None, model=args.model
    )
    args.quant, args.offload = pick.quant, pick.offload
    args.gguf = args.gguf or str(autoconfig.local_gguf(pick.gguf_file, args.model))
    # TE を GGUF にする組み合わせなら、plugin が見る QWEN_TE_GGUF に渡す（直接指定があればそちらが優先）
    te = autoconfig.pick_te(pick, model)
    if te and not os.environ.get("QWEN_TE_GGUF"):
        te_path = autoconfig.local_gguf(te[1], args.model)
        if te_path is None:
            sys.exit(f"text encoder の {te[0]} の GGUF がキャッシュにありません。{autoconfig.te_download_hint(te[0], args.model)}")
        os.environ["QWEN_TE_GGUF"] = str(te_path)
    te_note = f" text_encoder={os.environ['QWEN_TE_GGUF']}" if os.environ.get("QWEN_TE_GGUF") else ""
    print(f"[config] model_type={args.model_type} model={args.model} quant={args.quant} offload={args.offload} gguf={args.gguf}{te_note}")
    return args


def load_prompts(args: argparse.Namespace) -> list[str]:
    """引数からプロンプトの一覧を作る。

    Args:
        args: ``parse_args`` の戻り値。

    Returns:
        list[str]: 生成に使うプロンプト。

    Raises:
        ValueError: プロンプトファイルに有効な行が 1 つもない場合。
    """
    if args.prompt:
        return [args.prompt]
    lines = [ln.strip() for ln in args.prompt_file.read_text(encoding="utf-8").splitlines()]
    prompts = [ln for ln in lines if ln and not ln.startswith("#")]
    if not prompts:
        raise ValueError(f"有効なプロンプトがありません: {args.prompt_file}")
    return prompts


def resolve_base_model(repo_or_path: str, model: str) -> str:
    """パイプラインのディレクトリ（ローカルのパス）に解決する。

    vLLM-Omni はリポジトリ名を渡されるとリポジトリ全体を取得しようとし、使わない BF16 の
    transformer（約 14GB）までダウンロードする（オフライン時は不足としてエラーになる）。
    ローカルパスを渡すとこの処理が飛ばされるので、``download.sh`` で取得したファイルを並べたディレクトリを返す。

    Args:
        repo_or_path: HF リポジトリ名またはローカルパス。既定のベースモデルなら ``autoconfig.pipeline_dir``。
        model: ``autoconfig.MODELS`` の名前。

    Returns:
        str: ローカルのディレクトリ。

    Raises:
        SystemExit: キャッシュに必要なファイルが無い場合。
    """
    if Path(repo_or_path).exists():
        return repo_or_path
    repo, _ = autoconfig.base_repo(model)
    if repo_or_path == repo:
        return str(autoconfig.pipeline_dir(model))
    from huggingface_hub import snapshot_download

    return snapshot_download(repo_or_path, ignore_patterns=autoconfig.base_ignore(model), local_files_only=True)


def build_omni(args: argparse.Namespace) -> Any:
    """GGUF transformer を読み込んだ ``Omni`` エンジンを作る。

    Args:
        args: ``parse_args`` の戻り値。

    Returns:
        vllm_omni.Omni: 初期化済みのエンジン。

    Raises:
        ValueError: GGUF アダプタが対象モデルに一致しない場合（vLLM-Omni 側で送出）。
    """
    from vllm_omni import Omni

    kwargs: dict[str, Any] = {
        "model": resolve_base_model(args.base_model, args.model),
        "quantization_config": {"method": "gguf", "gguf_model": args.gguf},
    }
    if args.model_type == "qwen":
        kwargs["vae_use_tiling"] = not args.no_vae_tiling
    offload_config = autoconfig.MODE_OFFLOAD_CONFIG[args.offload]
    if offload_config is not None:
        kwargs["diffusion_offload_config"] = offload_config
    if args.enforce_eager:
        kwargs["enforce_eager"] = True
    return Omni(**kwargs)


def generate_one(omni: Any, prompt: str, args: argparse.Namespace, seed: int) -> tuple[list[Any], float]:
    """1 プロンプト分の画像を生成する。

    Args:
        omni: ``build_omni`` で作ったエンジン。
        prompt: 生成プロンプト。
        args: ``parse_args`` の戻り値。
        seed: この生成に使う乱数シード。

    Returns:
        tuple[list[PIL.Image.Image], float]: 生成画像と所要秒数。

    Raises:
        RuntimeError: 出力に画像が含まれていない場合。
    """
    import numpy as np
    from PIL import Image
    from vllm_omni.diffusion.utils.image_output import extract_images_from_outputs
    from vllm_omni.inputs.data import OmniDiffusionSamplingParams

    prompt_dict: dict[str, Any] = {"prompt": prompt}
    if args.negative_prompt:
        prompt_dict["negative_prompt"] = args.negative_prompt
    params = OmniDiffusionSamplingParams(
        height=args.height,
        width=args.width,
        seed=seed,
        true_cfg_scale=args.cfg_scale,
        num_inference_steps=args.steps,
        num_outputs_per_prompt=args.num_images,
    )
    t0 = time.perf_counter()
    outputs = omni.generate(prompt_dict, sampling_params_list=[params])
    elapsed = time.perf_counter() - t0
    images = extract_images_from_outputs(outputs)
    if not images:
        raise RuntimeError("出力に画像が含まれていません")
    pil = [Image.fromarray(np.asarray(im)) if not isinstance(im, Image.Image) else im for im in images]
    return pil, elapsed


def main() -> None:
    """プロンプトごとに画像を生成し、PNG とメタデータを保存する。

    Raises:
        Exception: エンジン初期化・生成で発生した例外をそのまま送出する。
    """
    args = parse_args()
    prompts = load_prompts(args)

    run_id = datetime.now().strftime("%Y%m%d-%H%M%S") + (f"_{args.run_name}" if args.run_name else "")
    out_dir = args.output_root / run_id
    out_dir.mkdir(parents=True, exist_ok=True)

    import torch
    import vllm
    import vllm_omni

    t_load = time.perf_counter()
    omni = build_omni(args)
    load_sec = time.perf_counter() - t_load
    print(f"[load] {load_sec:.1f}s")

    records = []
    for i, prompt in enumerate(prompts):
        seed = args.seed + i
        images, sec = generate_one(omni, prompt, args, seed)
        files = []
        for j, im in enumerate(images):
            name = f"{i:03d}_{j:02d}_seed{seed}.png"
            im.save(out_dir / name)
            files.append(name)
        print(f"[{i + 1}/{len(prompts)}] {sec:.1f}s -> {', '.join(files)}")
        records.append({"index": i, "prompt": prompt, "seed": seed, "seconds": round(sec, 2), "files": files})

    meta = {
        "run_id": run_id,
        "base_model": args.base_model,
        "model": args.model,
        "quant": args.quant,
        "gguf": args.gguf,
        "params": {
            "height": args.height,
            "width": args.width,
            "steps": args.steps,
            "cfg_scale": args.cfg_scale,
            "negative_prompt": args.negative_prompt,
            "num_images": args.num_images,
            "offload": args.offload,
            "vae_tiling": not args.no_vae_tiling,
            "enforce_eager": args.enforce_eager,
        },
        "load_seconds": round(load_sec, 2),
        "env": {
            "vllm": vllm.__version__,
            "vllm_omni": vllm_omni.__version__,
            "torch": torch.__version__,
            "cuda": torch.version.cuda,
            "gpu": torch.cuda.get_device_name(0) if torch.cuda.is_available() else None,
            "python": platform.python_version(),
        },
        "results": records,
    }
    (out_dir / "run.json").write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"[done] {out_dir}")


if __name__ == "__main__":
    main()
