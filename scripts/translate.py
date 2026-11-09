"""プロンプトを日本語↔英語に翻訳する CLI。

起動中のサーバー（``scripts/serve.sh``）の ``POST /v1/text/translate`` を呼ぶ。訳文はサーバーが読み込み済みの
text encoder（Qwen3-VL 8B）が作るので、画像の生成・編集・説明と同じサーバーのまま、読み込み直さずに使える。
翻訳の向きは ``--to`` で決める。省略すると、日本語（ひらがな・カタカナ・漢字）を含めば英語へ、含まなければ日本語へ訳す。
引数が無ければ標準入力を読む。訳文は標準出力に、所要時間は標準エラーに出す::

    .venv/bin/python scripts/translate.py "夕暮れの京都の路地、石畳と提灯"
    .venv/bin/python scripts/translate.py --to ja "A red paper kite hanging from a pine tree"
    cat prompt_ja.txt | .venv/bin/python scripts/translate.py > prompt_en.txt

引用符（「」『』""）の中は、画像に描かせる文字として訳さずに残す。

Japanese <-> English prompt translation CLI that reuses the running image-generation server's text encoder.
"""

from __future__ import annotations

import argparse
import sys

from imagegen import DEFAULT_URL, describe_error, has_japanese, request_translation, server_problem


def parse_args() -> argparse.Namespace:
    """コマンドライン引数を読む。

    Returns:
        argparse.Namespace: 解釈済みの引数。

    Raises:
        SystemExit: 引数が不正な場合（argparse の既定動作）。
    """
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("text", nargs="?", default=None, help="翻訳する文。省略すると標準入力を読む")
    p.add_argument("--to", choices=["en", "ja"], default=None, help="翻訳先（省略すると文から決める）")
    p.add_argument("--url", default=DEFAULT_URL, help="サーバーの URL")
    p.add_argument("--timeout", type=int, default=1800, help="タイムアウト秒数")
    return p.parse_args()


def main() -> None:
    """訳文を標準出力に出す。

    Raises:
        SystemExit: 文が空、サーバーに接続できない、サーバーがエラーを返した場合（終了コード 1）。
    """
    args = parse_args()
    text = args.text if args.text is not None else sys.stdin.read()
    if not text.strip():
        sys.exit("翻訳する文がありません")
    target = args.to or ("en" if has_japanese(text) else "ja")
    problem = server_problem(args.url)
    if problem:
        sys.exit(problem)
    try:
        r = request_translation(args.url, text, target, timeout=args.timeout)
    except Exception as e:  # noqa: BLE001  通信・サーバーのエラーは 1 行にして終える
        sys.exit(describe_error(e))
    print(r["text"])
    usage = r.get("usage", {})
    print(f"[{'日本語→英語' if target == 'en' else '英語→日本語'}・{r.get('seconds', 0):.1f} 秒・出力 {usage.get('completion_tokens')} トークン]",
          file=sys.stderr)


if __name__ == "__main__":
    main()
