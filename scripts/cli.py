"""Qwen-Image-2.1 の対話 CLI（1 プロンプト入力 → 1 枚出力）。

起動中のサーバー（``scripts/serve.sh``）へ OpenAI 互換 API でリクエストを送る。
出力先と生成パラメータは起動時の引数で決め、あとはプロンプトを 1 行入力するたびに画像を保存する。
1 回の入力で生成する枚数は ``-n`` で決める（既定 1 枚。0 なら Ctrl-C を押すまで生成し続ける）。
1 枚ごとに別のシードを使う（``--seed`` 省略時はランダム）。何も入力せずに Enter を押すと、
直前のプロンプトを新しいシードでもう一度生成する。``--cfg-range 2.0-6.0`` を付けると、
1 枚ごとに CFG の値もその範囲から一様乱数で選ぶ。各生成の条件は出力先の ``history.jsonl`` に 1 行ずつ追記する。

終了は ``exit`` / ``quit`` / Ctrl-D。

プロンプトを引数で渡すと対話せずに実行し、``-n`` 枚生成して終了する（``-n 0`` なら Ctrl-C まで）::

    .venv/bin/python scripts/cli.py "A ceramic teapot" -n 4

Interactive (or one-shot) text-to-image CLI for a running vLLM-Omni server.
"""

from __future__ import annotations

import argparse
import base64
import json
import random
import re
import sys
import time
import urllib.error
import urllib.request
from datetime import datetime
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
MODEL = "Qwen/Qwen-Image-2.1"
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
    p.add_argument("--size", default="1024x1024", help="幅x高さ（32 の倍数）")
    p.add_argument("--steps", type=int, default=50, help="ステップ数")
    p.add_argument("--cfg-scale", type=float, default=4.0, help="true_cfg_scale。1.0 で CFG なし（速い）")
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
    p.add_argument("--url", default="http://127.0.0.1:8091", help="サーバーの URL")
    p.add_argument("--timeout", type=int, default=1800, help="1 リクエストのタイムアウト秒数")
    args = p.parse_args()
    try:
        w, h = (int(v) for v in args.size.lower().split("x"))
    except ValueError:
        p.error("--size は 1024x1024 の形式で指定してください")
    if w % 32 or h % 32:
        p.error("--size の幅・高さは 32 の倍数にしてください")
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


def check_server(url: str) -> None:
    """サーバーが受付可能か確かめる。

    Args:
        url: サーバーの URL。

    Raises:
        SystemExit: 接続できない場合（起動方法を表示して終了する）。
    """
    try:
        with urllib.request.urlopen(f"{url}/health", timeout=5) as r:
            if r.status == 200:
                return
    except (urllib.error.URLError, OSError):
        pass
    sys.exit(
        f"サーバーに接続できません: {url}\n"
        "先に起動してください: scripts/serve.sh 8091（ロードに約 50 秒かかる）"
    )


def generate(args: argparse.Namespace, prompt: str, seed: int, cfg: float) -> tuple[bytes, float]:
    """1 枚生成して PNG のバイト列を返す。

    Args:
        args: ``parse_args`` の戻り値。
        prompt: 生成プロンプト。
        seed: 乱数シード。
        cfg: この 1 枚の true_cfg_scale。

    Returns:
        tuple[bytes, float]: PNG データと所要秒数。

    Raises:
        urllib.error.HTTPError: サーバーがエラーを返した場合。
        urllib.error.URLError: 接続に失敗した場合。
    """
    body = {
        "model": MODEL,
        "prompt": prompt,
        "size": args.size,
        "n": 1,
        "seed": seed,
        "num_inference_steps": args.steps,
        "true_cfg_scale": cfg,
        "response_format": "b64_json",
        "output_format": "png",
    }
    if args.negative_prompt:
        body["negative_prompt"] = args.negative_prompt
    req = urllib.request.Request(
        f"{args.url}/v1/images/generations",
        data=json.dumps(body).encode(),
        headers={"Content-Type": "application/json"},
    )
    t0 = time.perf_counter()
    with urllib.request.urlopen(req, timeout=args.timeout) as r:
        resp = json.load(r)
    return base64.b64decode(resp["data"][0]["b64_json"]), time.perf_counter() - t0


def run_batch(args: argparse.Namespace, prompt: str, out_dir: Path, state: dict) -> int:
    """1 つのプロンプトで ``args.count`` 枚（0 なら Ctrl-C まで）生成して保存する。

    Args:
        args: ``parse_args`` の戻り値。
        prompt: 生成プロンプト。
        out_dir: 保存先。
        state: ``index``（ファイル連番）、``saved``（このセッションの保存枚数）、``cfg_rng``（CFG 用の乱数生成器）を
            持つ辞書。更新する。

    Returns:
        int: このプロンプトで保存した枚数。

    Raises:
        なし。通信エラーと Ctrl-C はここで処理して戻る。
    """
    history = out_dir / "history.jsonl"
    made = 0
    try:
        while args.count == 0 or made < args.count:
            seed = args.seed + state["saved"] if args.seed is not None else random.randint(0, 2**31 - 1)
            if args.cfg_min is None:
                cfg = args.cfg_scale
            else:
                cfg = round(state["cfg_rng"].uniform(args.cfg_min, args.cfg_max), 2)
            label = f"[{made + 1}/{args.count}]" if args.count != 1 else ""
            if args.count == 0:
                label = f"[{made + 1}]"
            try:
                png, sec = generate(args, prompt, seed, cfg)
            except urllib.error.HTTPError as e:
                print(f"  エラー: HTTP {e.code} {e.read().decode(errors='replace')[:300]}")
                break
            except (urllib.error.URLError, OSError) as e:
                print(f"  エラー: {e}")
                break
            state["index"] += 1
            state["saved"] += 1
            made += 1
            cfg_tag = f"_cfg{cfg:.2f}" if args.cfg_min is not None else ""
            path = out_dir / f"{state['index']:03d}_seed{seed}{cfg_tag}.png"
            path.write_bytes(png)
            record = {
                "file": path.name,
                "prompt": prompt,
                "seed": seed,
                "size": args.size,
                "steps": args.steps,
                "cfg_scale": cfg,
                "cfg_range": args.cfg_range,
                "negative_prompt": args.negative_prompt,
                "seconds": round(sec, 2),
                "created": datetime.now().isoformat(timespec="seconds"),
            }
            with history.open("a", encoding="utf-8") as f:
                f.write(json.dumps(record, ensure_ascii=False) + "\n")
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
    check_server(args.url)

    out_dir = args.output_dir or PROJECT_ROOT / "outputs" / (datetime.now().strftime("%Y%m%d-%H%M%S") + "_cli")
    out_dir.mkdir(parents=True, exist_ok=True)
    history = out_dir / "history.jsonl"
    state = {
        "index": sum(1 for _ in history.open(encoding="utf-8")) if history.exists() else 0,
        "saved": 0,
        # --seed を指定したときは CFG の並びも再現できるようにする
        "cfg_rng": random.Random(args.seed),
    }

    if args.prompt is not None:
        prompt = args.prompt.strip()
        if not prompt:
            sys.exit("プロンプトが空です")
        print(f"出力先: {out_dir}")
        print(f"size={args.size} steps={args.steps} cfg={cfg_desc(args)} "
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
    print(f"size={args.size} steps={args.steps} cfg={cfg_desc(args)} seed={seed_desc} 1 入力あたり={count_desc}"
          + (f" negative={args.negative_prompt!r}" if args.negative_prompt else ""))
    print("プロンプトを入力して Enter。空 Enter で直前のプロンプトを再生成（終了: exit / Ctrl-D）\n")

    last_prompt: str | None = None
    while True:
        try:
            prompt = input("prompt> ").strip()
        except (EOFError, KeyboardInterrupt):
            print()
            break
        if prompt.lower() in EXIT_WORDS:
            break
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
