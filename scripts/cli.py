"""Qwen-Image-2.1 の対話 CLI（1 プロンプト入力 → 1 枚出力）。

起動中のサーバー（``scripts/serve.sh``）へ OpenAI 互換 API でリクエストを送る。
出力先と生成パラメータは起動時の引数で決め、あとはプロンプトを 1 行入力するたびに画像を保存する。
1 回の入力で生成する枚数は ``-n`` で決める（既定 1 枚。0 なら Ctrl-C を押すまで生成し続ける）。
1 枚ごとに別のシードを使う（``--seed`` 省略時はランダム）。何も入力せずに Enter を押すと、
直前のプロンプトを新しいシードでもう一度生成する。``--image <パス>``（最大 4 回）で参考画像を渡すと、
参考画像とプロンプトから画像を作る（``POST /v1/images/edits``）。対話中は ``:image <パス>...`` で差し替え、
``:image clear`` で外し、``:image`` で今の参考画像を表示する。``--cfg-range 2.0-6.0`` を付けると、
1 枚ごとに CFG の値もその範囲から一様乱数で選ぶ。各生成の条件は出力先の ``history.jsonl`` に 1 行ずつ追記する。

終了は ``exit`` / ``quit`` / Ctrl-D。

プロンプトを引数で渡すと対話せずに実行し、``-n`` 枚生成して終了する（``-n 0`` なら Ctrl-C まで）::

    .venv/bin/python scripts/cli.py "A ceramic teapot" -n 4
    .venv/bin/python scripts/cli.py --image photo.png "Make it a watercolor painting"

Interactive (or one-shot) text-to-image / image-conditioned CLI for a running vLLM-Omni server.
"""

from __future__ import annotations

import argparse
import random
import re
import shlex
import sys
import urllib.error
from pathlib import Path

import autoconfig
from imagegen import (
    AUTO_SIZE,
    DEFAULT_SIZE,
    DEFAULT_URL,
    MAX_REF_IMAGES,
    RefImage,
    describe_error,
    history_count,
    load_ref_images,
    new_output_dir,
    parse_size,
    pick_seed,
    request_image,
    resolve_size,
    save_image,
    save_ref_images,
    server_problem,
)

EXIT_WORDS = {"exit", "quit", ":q"}


def parse_args() -> argparse.Namespace:
    """起動時の引数を解釈する。

    Returns:
        argparse.Namespace: 解釈済みの引数。

    Raises:
        SystemExit: 引数が不正な場合（argparse の既定動作）。
    """
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("prompt", nargs="?", default=None, help="指定すると対話せずにこのプロンプトで生成して終了する")
    p.add_argument("-o", "--output-dir", type=Path, default=None, help="保存先。既定は outputs/<日時>_cli/")
    p.add_argument(
        "--size",
        default=None,
        help="幅x高さ（32 の倍数）か auto（最後の参考画像の縦横比で、面積を約 1024x1024 にする）。"
        "既定は参考画像があれば auto、無ければ 1024x1024",
    )
    p.add_argument(
        "--image",
        action="append",
        default=[],
        metavar="PATH",
        help=f"参考画像。複数回指定で最大 {MAX_REF_IMAGES} 枚。指定するとプロンプトと参考画像から生成する",
    )
    p.add_argument(
        "--model-type",
        default=None,
        choices=list(autoconfig.MODEL_TYPES),
        help="サーバーで動かしているモデル種別（qwen / minimax。既定は環境変数 ATELIER_MODEL_TYPE、無ければ qwen。#136）",
    )
    p.add_argument(
        "--model",
        default=None,
        choices=list(autoconfig.MODELS),
        help="サーバーで動かしているモデル（モデル種別の中の版）。--steps・--cfg-scale の既定値をこれに合わせる"
        "（turbo: 8・1.0、uc: 50・4.0、h3: 6・1.0。既定は qwen なら QWEN_MODEL、無ければモデル種別の既定の版）",
    )
    p.add_argument("--steps", type=int, default=None, help="ステップ数（既定はモデルに合わせる）")
    p.add_argument(
        "--cfg-scale",
        type=float,
        default=None,
        help="true_cfg_scale。1.0 で CFG なし（速い）。既定はモデルに合わせる",
    )
    p.add_argument(
        "--cfg-range",
        default=None,
        metavar="MIN-MAX",
        help="1 枚ごとに CFG をこの範囲（例: 2.0-6.0）から一様乱数で選ぶ。指定すると --cfg-scale は使わない",
    )
    p.add_argument("--negative-prompt", default=None)
    p.add_argument(
        "--seed",
        type=int,
        default=None,
        help="最初のシード。指定すると 1 枚ごとに +1 する。省略時は毎回ランダム",
    )
    p.add_argument(
        "-n",
        "--count",
        type=int,
        default=1,
        help="1 回の入力で生成する枚数（1 枚ごとに別シード）。0 で Ctrl-C を押すまで生成し続ける",
    )
    p.add_argument("--url", default=DEFAULT_URL, help="サーバーの URL")
    p.add_argument("--timeout", type=int, default=1800, help="1 リクエストのタイムアウト秒数")
    args = p.parse_args()
    model = autoconfig.get_model(args.model, args.model_type)
    args.model = model.key
    args.steps = model.steps if args.steps is None else args.steps
    args.cfg_scale = model.cfg_scale if args.cfg_scale is None else args.cfg_scale
    mt = autoconfig.MODEL_TYPES[model.model_type]
    if mt.output != "image":
        p.error(f"{mt.label}は動画のモデルです。この CLI は画像だけを作ります（動画は Web アプリから。#160）")
    # サーバーのモデル名（serve.sh の --served-model-name）。MiniMax-H3-Image は CFG・ネガティブプロンプトを使わない（#92）
    args.served_model = mt.base_repo
    args.fixed_sampling = mt.key == "minimax"
    if args.fixed_sampling:
        if (args.steps, args.cfg_scale) != (model.steps, model.cfg_scale) or args.cfg_range:
            p.error(f"MiniMax-H3-Image は {model.steps} ステップ・CFG なしだけで動きます（--steps・--cfg-scale・--cfg-range は使えません）")
        if args.negative_prompt:
            p.error("MiniMax-H3-Image はネガティブプロンプトを使えません")
    if args.size is None:
        args.size = AUTO_SIZE if args.image else DEFAULT_SIZE
    if args.size.lower() != AUTO_SIZE:
        try:
            parse_size(args.size)
        except ValueError as e:
            p.error(f"--size: {e}")
    try:
        args.refs = load_ref_images(args.image)
    except ValueError as e:
        p.error(f"--image: {e}")
    if args.count < 0:
        p.error("--count は 0 以上にしてください")
    args.cfg_min = args.cfg_max = None
    if args.cfg_range is not None:
        m = re.fullmatch(r"\s*(\d+(?:\.\d+)?)\s*[-:,]\s*(\d+(?:\.\d+)?)\s*", args.cfg_range)
        if not m:
            p.error("--cfg-range は 2.0-6.0 の形式で指定してください")
        args.cfg_min, args.cfg_max = float(m.group(1)), float(m.group(2))
        if args.cfg_min > args.cfg_max:
            p.error("--cfg-range は 小さい値-大きい値 の順で指定してください")
        if args.cfg_max <= 1.0:
            p.error("--cfg-range の上限は 1.0 より大きくしてください（1.0 以下は CFG なしと同じ）")
    if (args.cfg_range is not None or args.cfg_scale > 1.0) and not args.negative_prompt:
        print(
            "注意: --negative-prompt が無いと CFG は無効になり、CFG の値は画像に影響しません。"
            "特に避けたい要素が無ければ --negative-prompt \" \" を付けてください",
            file=sys.stderr,
        )
    return args


def cfg_desc(args: argparse.Namespace) -> str:
    """表示用に CFG の設定を文字列にする。

    Args:
        args: ``parse_args`` の戻り値。

    Returns:
        str: 固定値なら ``4.0``、範囲指定なら ``2.0〜6.0 でランダム``。
    """
    if args.cfg_min is None:
        return str(args.cfg_scale)
    return f"{args.cfg_min}〜{args.cfg_max} でランダム"


def refs_desc(refs: list[RefImage]) -> str:
    """表示用に参考画像を 1 行にする。

    Args:
        refs: 参考画像。

    Returns:
        str: ``a.png (1024x768), b.jpg (800x800)`` の形式。無ければ ``なし``。
    """
    return ", ".join(f"{r.path} ({r.width}x{r.height})" for r in refs) or "なし"


def image_command(line: str, state: dict) -> None:
    """対話モードの ``:image`` コマンドを処理する。

    ``:image`` で表示、``:image clear`` で外す、``:image <パス>...`` で差し替える（空白を含むパスは引用符で囲む）。

    Args:
        line: 入力された 1 行。
        state: ``run_batch`` と共有する状態。``refs`` を更新する。
    """
    try:
        words = shlex.split(line)[1:]
    except ValueError as e:
        print(f"  :image の解釈に失敗しました: {e}")
        return
    if not words:
        print(f"  参考画像: {refs_desc(state['refs'])}")
        return
    if words == ["clear"]:
        state["refs"] = []
        print("  参考画像を外しました（text-to-image に戻ります）")
        return
    try:
        state["refs"] = load_ref_images(words)
    except ValueError as e:
        print(f"  {e}（参考画像は変えていません）")
        return
    print(f"  参考画像: {refs_desc(state['refs'])}")


def run_batch(args: argparse.Namespace, prompt: str, out_dir: Path, state: dict) -> int:
    """1 つのプロンプトで ``args.count`` 枚（0 なら Ctrl-C まで）生成して保存する。

    Args:
        args: ``parse_args`` の戻り値。
        prompt: 生成プロンプト。
        out_dir: 保存先。
        state: ``index``（ファイル連番）、``saved``（このセッションの保存枚数）、``cfg_rng``（CFG 用の乱数生成器）、
            ``refs``（今の参考画像）を持つ辞書。更新する。

    Returns:
        int: このプロンプトで保存した枚数。

    Raises:
        なし。通信エラーと Ctrl-C はここで処理して戻る。
    """
    made = 0
    refs: list[RefImage] = state["refs"]
    size = resolve_size(args.size, refs)
    ref_records = None
    try:
        while args.count == 0 or made < args.count:
            seed = pick_seed(args.seed, state["saved"])
            if args.cfg_min is None:
                cfg = args.cfg_scale
            else:
                cfg = round(state["cfg_rng"].uniform(args.cfg_min, args.cfg_max), 2)
            label = f"[{made + 1}/{args.count}]" if args.count != 1 else ""
            if args.count == 0:
                label = f"[{made + 1}]"
            try:
                png, sec = request_image(
                    args.url,
                    prompt,
                    size=size,
                    seed=seed,
                    steps=args.steps,
                    cfg_scale=None if args.fixed_sampling else cfg,
                    negative_prompt=args.negative_prompt,
                    timeout=args.timeout,
                    images=refs,
                    model=args.served_model,
                )
            except (urllib.error.URLError, OSError) as e:
                print(f"  エラー: {describe_error(e, autoconfig.model_type_of(args.model).key)}")
                break
            state["index"] += 1
            state["saved"] += 1
            made += 1
            record = {
                "prompt": prompt,
                "seed": seed,
                "size": size,
                "steps": args.steps,
                "cfg_scale": cfg,
                "cfg_range": args.cfg_range,
                "negative_prompt": args.negative_prompt,
                "seconds": round(sec, 2),
            }
            if refs:
                if ref_records is None:
                    ref_records = save_ref_images(out_dir, refs)
                record["images"] = ref_records
            cfg_tag = f"_cfg{cfg:.2f}" if args.cfg_min is not None else ""
            path = save_image(out_dir, state["index"], png, record, cfg_tag)
            cfg_note = f"cfg={cfg} " if args.cfg_min is not None else ""
            print(f"  {label + ' ' if label else ''}{cfg_note}{sec:.1f}s -> {path}")
    except KeyboardInterrupt:
        print(f"\n  中断しました（このプロンプトで {made} 枚。サーバー側の生成中の 1 枚は止まりません）")

    return made


def main() -> None:
    """プロンプトを引数で受け取れば 1 回だけ生成し、無ければ対話ループに入る。

    Raises:
        SystemExit: サーバーに接続できない場合、または引数指定で 1 枚も保存できなかった場合（終了コード 1）。
    """
    args = parse_args()
    problem = server_problem(args.url)
    if problem:
        sys.exit(problem)

    out_dir = args.output_dir or new_output_dir("cli")
    out_dir.mkdir(parents=True, exist_ok=True)
    state = {
        "index": history_count(out_dir),
        "saved": 0,
        # --seed を指定したときは CFG の並びも再現できるようにする
        "cfg_rng": random.Random(args.seed),
        "refs": args.refs,
    }

    if args.prompt is not None:
        prompt = args.prompt.strip()
        if not prompt:
            sys.exit("プロンプトが空です")
        print(f"出力先: {out_dir}")
        if state["refs"]:
            print(f"参考画像: {refs_desc(state['refs'])}")
        print(f"size={resolve_size(args.size, state['refs'])} steps={args.steps} cfg={cfg_desc(args)} "
              f"seed={'ランダム' if args.seed is None else args.seed} "
              f"枚数={'Ctrl-C まで連続' if args.count == 0 else args.count}")
        run_batch(args, prompt, out_dir, state)
        print(f"{state['saved']} 枚保存しました: {out_dir}")
        if state["saved"] == 0:
            sys.exit(1)
        return

    try:
        import readline  # noqa: F401  行編集と履歴（↑↓）を有効にする
    except ImportError:
        pass

    seed_desc = f"{args.seed} から +1" if args.seed is not None else "ランダム"
    count_desc = "Ctrl-C まで連続" if args.count == 0 else f"{args.count} 枚"
    print(f"出力先: {out_dir}")
    if state["refs"]:
        print(f"参考画像: {refs_desc(state['refs'])}")
    print(f"size={args.size} steps={args.steps} cfg={cfg_desc(args)} seed={seed_desc} 1 入力あたり={count_desc}"
          + (f" negative={args.negative_prompt!r}" if args.negative_prompt else ""))
    print("プロンプトを入力して Enter。空 Enter で直前のプロンプトを再生成（終了: exit / Ctrl-D）")
    print(":image <パス>... で参考画像を差し替え、:image clear で外す、:image で表示\n")

    last_prompt: str | None = None
    while True:
        try:
            prompt = input("prompt> ").strip()
        except (EOFError, KeyboardInterrupt):
            print()
            break
        if prompt.lower() in EXIT_WORDS:
            break
        if prompt == ":image" or prompt.startswith(":image "):
            image_command(prompt, state)
            continue
        if not prompt:
            if last_prompt is None:
                continue
            prompt = last_prompt
            print(f"  （再生成: {prompt}）")
        last_prompt = prompt

        run_batch(args, prompt, out_dir, state)

    print(f"{state['saved']} 枚保存しました: {out_dir}")


if __name__ == "__main__":
    main()
