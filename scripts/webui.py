"""Qwen-Image-2.1 の簡易 Web UI（Gradio）。

起動中のサーバー（``scripts/serve.sh``）へ ``cli.py`` と同じ OpenAI 互換 API でリクエストを送る。
UI 側ではモデルを読み込まない。複数枚は ``n=1`` で 1 枚ずつ送り、できた順にギャラリーへ足す。
画像は ``outputs/<日時>_webui/`` に ``<連番>_seed<シード>.png`` で保存し、条件を ``history.jsonl`` に追記する。

待ち受けは既定で ``127.0.0.1`` のみ。サーバーにも UI にも認証がないので、別マシンからは ``ssh -L`` で転送する::

    .venv/bin/python scripts/webui.py            # http://127.0.0.1:7860
    ssh -L 7860:127.0.0.1:7860 <サーバー>        # 別マシンから使うとき

Gradio web UI for a running vLLM-Omni text-to-image server.
"""

from __future__ import annotations

import argparse
import re
import sys
import threading
import urllib.error
from collections.abc import Iterator
from pathlib import Path

import gradio as gr

from imagegen import (
    DEFAULT_URL,
    SEED_MAX,
    describe_error,
    history_count,
    new_output_dir,
    parse_size,
    pick_seed,
    request_image,
    save_image,
    server_problem,
)

SIZE_PRESETS = {
    "1024x1024（1:1）": (1024, 1024),
    "1152x896（4:3 横）": (1152, 896),
    "896x1152（3:4 縦）": (896, 1152),
    "1344x768（16:9 横）": (1344, 768),
    "768x1344（9:16 縦）": (768, 1344),
    "768x768（1:1 小）": (768, 768),
    "512x512（試し用）": (512, 512),
}
CUSTOM = "カスタム"
MAX_COUNT = 10
STOPPED_MSG = "⏹️ 中止しました。サーバー側で生成中だった 1 枚は、できあがると保存先に保存される（ギャラリーには出ない）"
CANCEL_NOTE = "中止してもサーバー側で生成中の 1 枚は止まらず、終わるまで次の生成は始まりません。"

GalleryItem = tuple[str, str]
Update = tuple[list[GalleryItem], str]


def parse_args() -> argparse.Namespace:
    """起動時の引数を解釈する。

    Returns:
        argparse.Namespace: 解釈済みの引数。

    Raises:
        SystemExit: 引数が不正な場合（argparse の既定動作）。
    """
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--host", default="127.0.0.1", help="UI の待ち受けアドレス。認証がないので変えるときは注意")
    p.add_argument("--port", type=int, default=7860, help="UI の待ち受けポート")
    p.add_argument("--url", default=DEFAULT_URL, help="画像生成サーバーの URL")
    p.add_argument("--timeout", type=int, default=1800, help="1 リクエストのタイムアウト秒数")
    p.add_argument("-o", "--output-dir", type=Path, default=None, help="保存先。既定は outputs/<日時>_webui/")
    return p.parse_args()


class Session:
    """UI プロセスで共有する保存先と連番。

    保存先は最初の 1 枚を保存するときに作る。連番は ``history.jsonl`` の行数の続きから振る。
    """

    def __init__(self, url: str, timeout: int, out_dir: Path | None) -> None:
        """
        Args:
            url: 画像生成サーバーの URL。
            timeout: 1 リクエストのタイムアウト秒数。
            out_dir: 保存先。None なら ``outputs/<日時>_webui/``。
        """
        self.url = url
        self.timeout = timeout
        self.out_dir = out_dir or new_output_dir("webui")
        self.index = history_count(self.out_dir)
        self._lock = threading.Lock()

    def next_index(self) -> int:
        """次のファイル連番を払い出す。

        Returns:
            int: 1 始まりの連番。
        """
        with self._lock:
            self.index += 1
            return self.index


def server_status_md(url: str) -> str:
    """サーバーの状態を Markdown 1 行にする。

    Args:
        url: 画像生成サーバーの URL。

    Returns:
        str: 状態表示。
    """
    problem = server_problem(url)
    if problem:
        return problem_md(problem)
    return f"🟢 サーバーに接続できます: `{url}`"


def problem_md(problem: str) -> str:
    """``server_problem`` の理由を Markdown にする（URL が自動リンクにならないようコードにする）。

    Args:
        problem: ``server_problem`` の戻り値。

    Returns:
        str: 状態表示。
    """
    return "🔴 " + re.sub(r"(https?://[^\s（]+)", r"`\1`", problem).replace("\n", "  \n")


def make_generate(session: Session):
    """``Session`` を閉じ込めた生成関数（Gradio の generator）を作る。

    Args:
        session: 保存先と連番。

    Returns:
        Callable: Gradio のイベントに渡す関数。
    """

    def generate(
        prompt: str,
        negative_prompt: str,
        width: float | None,
        height: float | None,
        steps: float | None,
        cfg_scale: float | None,
        seed: str | None,
        count: float,
    ) -> Iterator[Update]:
        """1 枚ずつ生成し、できるたびにギャラリーと状態表示を更新する。

        Args:
            prompt: 生成プロンプト。
            negative_prompt: ネガティブプロンプト（空なら送らない）。
            width: 幅。
            height: 高さ。
            steps: ステップ数。
            cfg_scale: true_cfg_scale。
            seed: 最初のシード（文字列）。空ならランダム、指定時は 1 枚ごとに +1。
            count: 枚数。

        Yields:
            Update: ギャラリーの項目（画像パス, キャプション）の一覧と、状態表示の Markdown。

        Raises:
            なし。入力の誤り・通信エラーは状態表示に出して終える。
        """
        gallery: list[GalleryItem] = []
        prompt = (prompt or "").strip()
        # 空白だけでも送る（CFG を効かせるために空白 1 文字を入れる使い方があるため。cli.py と同じ）
        negative = negative_prompt or None

        problems = []
        if not prompt:
            problems.append("プロンプトを入力してください")
        size = f"{int(width or 0)}x{int(height or 0)}"
        try:
            parse_size(size)
        except ValueError as e:
            problems.append(f"{e}（いま {size}）")
        if not steps or steps < 1:
            problems.append("ステップ数は 1 以上にしてください")
        if cfg_scale is None or cfg_scale < 1.0:
            problems.append("CFG は 1.0 以上にしてください")
        seed = (seed or "").strip()
        base_seed = None
        if seed:
            try:
                base_seed = int(seed)
            except ValueError:
                problems.append(f"シードは整数で指定してください（いま {seed!r}）")
            else:
                if not 0 <= base_seed <= SEED_MAX - (int(count) - 1):
                    problems.append(f"シードは 0〜{SEED_MAX - (int(count) - 1)} にしてください（枚数ぶん +1 するため）")
        if problems:
            yield gallery, "⚠️ " + "  \n⚠️ ".join(problems)
            return

        steps, count, cfg_scale = int(steps), int(count), float(cfg_scale)
        notes = []
        if cfg_scale > 1.0 and not negative:
            notes.append("ネガティブプロンプトが空なので CFG は無効です（効かせたいときは空白 1 文字を入れる）")

        problem = server_problem(session.url)
        if problem:
            yield gallery, problem_md(problem)
            return

        lines: list[str] = []
        total = 0.0

        def status(head: str) -> str:
            return "  \n".join([head, *lines, *(f"ℹ️ {n}" for n in notes)])

        for i in range(count):
            seed_i = pick_seed(base_seed, i)
            yield gallery, status(f"⏳ {i + 1}/{count} 枚目を生成中（seed={seed_i}）… {CANCEL_NOTE}")
            try:
                png, sec = request_image(
                    session.url,
                    prompt,
                    size=size,
                    seed=seed_i,
                    steps=steps,
                    cfg_scale=cfg_scale,
                    negative_prompt=negative,
                    timeout=session.timeout,
                )
            except (urllib.error.URLError, OSError, ValueError, KeyError, IndexError) as e:
                # ValueError・KeyError・IndexError は応答が想定の形でない場合（JSON が壊れている、data が無いなど）
                lines.append(f"❌ {i + 1}/{count} 枚目: {describe_error(e)}")
                yield gallery, status(f"🔴 エラーで止めました（{len(gallery)} 枚保存）")
                return
            record = {
                "prompt": prompt,
                "seed": seed_i,
                "size": size,
                "steps": steps,
                "cfg_scale": cfg_scale,
                "cfg_range": None,
                "negative_prompt": negative,
                "seconds": round(sec, 2),
            }
            try:
                path = save_image(session.out_dir, session.next_index(), png, record)
            except OSError as e:
                lines.append(f"❌ {i + 1}/{count} 枚目の保存に失敗: {e}")
                yield gallery, status(f"🔴 エラーで止めました（{len(gallery)} 枚保存）")
                return
            total += sec
            gallery.append((str(path), f"seed={seed_i}"))
            lines.append(f"✅ {i + 1}/{count} 枚目 seed={seed_i} {sec:.1f}s → `{path.name}`")
            yield gallery, status(f"⏳ {i + 1}/{count} 枚完了")

        yield gallery, status(f"🟢 {count} 枚完了（計 {total:.1f}s）保存先: `{session.out_dir}`")

    return generate


def build_ui(session: Session) -> gr.Blocks:
    """画面を組み立てる。

    Args:
        session: 保存先と連番。

    Returns:
        gr.Blocks: 組み立てた画面。
    """
    with gr.Blocks(title="Qwen-Image-2.1") as demo:
        gr.Markdown("# Qwen-Image-2.1")
        server_md = gr.Markdown(server_status_md(session.url))
        with gr.Row():
            with gr.Column(scale=2):
                prompt = gr.Textbox(label="プロンプト", lines=4, placeholder="A ceramic teapot on a wooden table")
                negative = gr.Textbox(
                    label="ネガティブプロンプト（任意）",
                    lines=2,
                    info="CFG はネガティブプロンプトがあるときだけ効く。避けたい要素が無ければ空白 1 文字でよい",
                )
                preset = gr.Dropdown([*SIZE_PRESETS, CUSTOM], value="1024x1024（1:1）", label="サイズ")
                with gr.Row():
                    width = gr.Number(1024, label="幅", precision=0, step=32, minimum=32)
                    height = gr.Number(1024, label="高さ", precision=0, step=32, minimum=32)
                with gr.Row():
                    steps = gr.Slider(1, 100, value=50, step=1, label="ステップ数")
                    cfg = gr.Slider(
                        1.0, 10.0, value=4.0, step=0.1, label="CFG（true_cfg_scale）", info="1.0 で CFG なし"
                    )
                with gr.Row():
                    seed = gr.Textbox(
                        label="シード", placeholder="ランダム", info="空ならランダム。指定時は 1 枚ごとに +1"
                    )
                    count = gr.Slider(1, MAX_COUNT, value=1, step=1, label="枚数")
                with gr.Row():
                    run = gr.Button("生成", variant="primary")
                    stop = gr.Button("中止")
                    recheck = gr.Button("サーバー再確認")
                gr.Markdown(f"<small>{CANCEL_NOTE}</small>")
            with gr.Column(scale=3):
                gallery = gr.Gallery(label="生成画像", columns=2, height=640, object_fit="contain")
                status = gr.Markdown()

        preset.change(
            lambda name: SIZE_PRESETS.get(name, (gr.skip(), gr.skip())),
            inputs=preset,
            outputs=[width, height],
        )

        def match_preset(w: float | None, h: float | None) -> str:
            return next((k for k, v in SIZE_PRESETS.items() if v == (w, h)), CUSTOM)

        for box in (width, height):
            box.input(match_preset, inputs=[width, height], outputs=preset)
        event = run.click(
            make_generate(session),
            inputs=[prompt, negative, width, height, steps, cfg, seed, count],
            outputs=[gallery, status],
            concurrency_id="generate",
            concurrency_limit=1,
        )
        stop.click(
            lambda: STOPPED_MSG,
            outputs=status,
            cancels=[event],
        )
        recheck.click(lambda: server_status_md(session.url), outputs=server_md)
        demo.load(lambda: server_status_md(session.url), outputs=server_md)
    return demo


def main() -> None:
    """引数を解釈し、サーバーの状態を表示して UI を起動する。"""
    args = parse_args()
    session = Session(args.url, args.timeout, args.output_dir)
    problem = server_problem(args.url)
    print(problem or f"サーバーに接続できます: {args.url}", file=sys.stderr if problem else sys.stdout)
    print(f"保存先: {session.out_dir}")
    demo = build_ui(session)
    demo.queue(default_concurrency_limit=1)
    demo.launch(
        server_name=args.host,
        server_port=args.port,
        share=False,
        allowed_paths=[str(session.out_dir)],
    )


if __name__ == "__main__":
    main()
