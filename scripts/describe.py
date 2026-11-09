"""画像の説明文を作る CLI（image-to-text）。

起動中のサーバー（``scripts/serve.sh``）の ``POST /v1/images/describe`` を呼ぶ。説明文はサーバーが読み込み済みの
text encoder（Qwen3-VL 8B）が作るので、画像の生成・編集と同じサーバーのまま、読み込み直さずに使える。
画像は最大 4 枚。2 枚以上渡すと、まとめて 1 つの指示で答えさせる（比較など）。説明文は標準出力に出す::

    .venv/bin/python scripts/describe.py photo.jpg
    .venv/bin/python scripts/describe.py photo.jpg -p "Describe this image as a detailed English prompt for an image generation model."
    .venv/bin/python scripts/describe.py a.png b.png -p "2 枚の違いを箇条書きで挙げてください。"

text encoder を 1 層ずつ GPU へ送りながら動かすので遅い（空き VRAM に置ける層は置いたままにする）。RTX 4090 Laptop で、
既定のサーバー（full-layer）は 1 秒に 3 トークンほど、te-layer は 1.5 トークンほど。

Image-to-text CLI that reuses the Qwen3-VL text encoder loaded by the running image-generation server.
"""

from __future__ import annotations

import argparse
import sys

from imagegen import DEFAULT_URL, MAX_REF_IMAGES, describe_error, load_ref_images, request_description, server_problem

DEFAULT_PROMPT = "この画像を詳しく説明してください。"


def parse_args() -> argparse.Namespace:
    """コマンドライン引数を読む。

    Returns:
        argparse.Namespace: 解釈済みの引数。

    Raises:
        SystemExit: 引数が不正な場合（argparse の既定動作）。
    """
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("images", nargs="+", help=f"画像のパス（最大 {MAX_REF_IMAGES} 枚）")
    p.add_argument("-p", "--prompt", default=DEFAULT_PROMPT, help=f"指示（既定「{DEFAULT_PROMPT}」）")
    p.add_argument("--max-tokens", type=int, default=512, help="生成する最大トークン数（既定 512）")
    p.add_argument("--temperature", type=float, default=0.0, help="0 で毎回同じ文（既定 0）")
    p.add_argument("--url", default=DEFAULT_URL, help="サーバーの URL")
    p.add_argument("--timeout", type=int, default=1800, help="タイムアウト秒数")
    return p.parse_args()


def main() -> None:
    """説明文を作らせて標準出力に出す。所要時間とトークン数は標準エラーに出す。

    Raises:
        SystemExit: 画像が読めない、サーバーに接続できない、サーバーがエラーを返した場合（終了コード 1）。
    """
    args = parse_args()
    try:
        images = load_ref_images(args.images)
    except ValueError as e:
        sys.exit(str(e))
    problem = server_problem(args.url)
    if problem:
        sys.exit(problem)
    try:
        r = request_description(
            args.url,
            images,
            args.prompt,
            max_tokens=args.max_tokens,
            temperature=args.temperature,
            timeout=args.timeout,
        )
    except Exception as e:  # noqa: BLE001  通信・サーバーのエラーは 1 行にして終える
        sys.exit(describe_error(e))
    print(r["text"])
    usage = r.get("usage", {})
    print(
        f"[{r.get('seconds', 0):.1f} 秒・入力 {usage.get('prompt_tokens')}・出力 {usage.get('completion_tokens')} トークン]",
        file=sys.stderr,
    )


if __name__ == "__main__":
    main()
