"""Qwen-Image-2.1 の簡易 Web UI（Gradio）。

UI は vLLM-Omni サーバーとは別のプロセスとして単独で起動し、サーバーの起動・停止も画面から行える
（``--start-server`` を付けると、UI の起動と同時にサーバーも起動する）。
端末で ``scripts/serve.sh`` を起動したサーバーにも、そのままつながる。
生成は ``cli.py`` と同じ OpenAI 互換 API でサーバーへ送り、UI 側ではモデルを読み込まない。
複数枚は ``n=1`` で 1 枚ずつ送り、できた順にギャラリーへ足す。
参考画像（最大 4 枚）を入れると ``POST /v1/images/edits`` へ送り、参考画像とプロンプトから生成する。
参考画像は 1 枚ずつ追加し、画面に並んだ順（1 枚目＝プロンプトで指す「the first image」）でサーバーへ渡す。
「画像の説明」タブでは、画像（最大 4 枚）の説明文をサーバーの text encoder（Qwen3-VL）に作らせる（``POST /v1/images/describe``）。
同じサーバーのまま、モデルを読み込み直さずに使える。できた説明文は生成のプロンプトに入れられる。
「編集」タブでは、生成した画像（「生成」「履歴」タブから送るか、アップロード）を指示で編集する。編集する場所は、
全体か、赤いブラシで囲んだ範囲で指定し、``POST /v1/images/edits`` へ送る（送る画像とプロンプトは ``imageedit.py`` で作る）。
生成・説明・編集はどれも同じサーバーのまま使え、サーバーの再起動は要らない。
「生成」タブのプロンプトと「編集」タブの指示は、ボタンで日本語↔英語に翻訳できる（``POST /v1/text/translate``。
訳文もサーバーの text encoder が作る）。「翻訳前に戻す」で翻訳する前の文に戻す。
「履歴」タブでは ``outputs/`` の下の過去の生成画像を一覧し、条件（``history.jsonl``）を見たり、生成フォームへ読み込んだりできる
（読み取り専用。``--no-history`` で無効にできる）。
画像は ``outputs/<日時>_webui/`` に ``<連番>_seed<シード>.png`` で保存し、条件を ``history.jsonl`` に追記する。

待ち受けは既定で ``0.0.0.0``（同じネットワークの別ホストから開ける）。起動時に LAN から開く URL を表示する。
UI には既定で認証がないので、``--auth-file`` で Gradio のユーザー名・パスワードを付けられる。
この端末の中だけで使うときは ``--host 127.0.0.1`` を付ける。vLLM サーバー（8091）は今までどおり ``127.0.0.1`` だけで待ち受ける::

    .venv/bin/python scripts/webui.py                          # http://<この端末の IP>:7860
    .venv/bin/python scripts/webui.py --auth-file ~/.config/qwen-webui-auth   # 中身は「ユーザー名:パスワード」の 1 行
    .venv/bin/python scripts/webui.py --host 127.0.0.1         # この端末の中だけ

Gradio web UI for a vLLM-Omni text-to-image / image-conditioned server, with start/stop management of the server.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import signal
import socket
import stat
import subprocess
import sys
import threading
import urllib.error
from collections.abc import Iterator
from pathlib import Path

import gradio as gr
from PIL import Image

import autoconfig

from imagegen import (
    AUTO_SIZE,
    PROJECT_ROOT,
    DEFAULT_URL,
    MAX_REF_IMAGES,
    SEED_MAX,
    describe_error,
    history_count,
    load_ref_images,
    new_output_dir,
    parse_size,
    pick_seed,
    request_description,
    request_translation,
    request_image,
    resolve_size,
    save_image,
    save_ref_images,
    server_problem,
)
import imageedit
import outputs_browser as ob
from server_manager import ServerManager

QUANT_CHOICES = ["auto", *autoconfig.QUANT_NAMES]
# モデルの選択肢（表示名, 値）
MODEL_CHOICES = [(f"{m.label}（推奨 {m.steps} ステップ・CFG {m.cfg_scale}）", m.key) for m in autoconfig.MODELS.values()]
OFFLOAD_CHOICES = ["auto", "none", "te-layer", "full-layer"]
LOG_LINES = 14
# LAN の URL に出さない仮想インターフェース（Docker・libvirt）
VIRTUAL_IFACE_PREFIXES = ("docker", "br-", "veth", "virbr")
STATE_ICONS = {
    "ready": "🟢",
    "loading": "🟡",
    "busy": "🟡",
    "external": "🔵",
    "stopped": "⚪",
    "exited": "🔴",
    "unmanaged": "🔵",
}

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
AUTO_PRESET = "参考画像に合わせる（auto）"
DEFAULT_PRESET = "1024x1024（1:1）"
MAX_COUNT = 100
# 状態表示に出す 1 枚ごとの結果の行数（多いときは古い行を省く）
STATUS_LINES = 10
STOPPED_MSG = "⏹️ 中止しました。サーバー側で生成中だった 1 枚は、できあがると保存先に保存される（ギャラリーには出ない）"
CANCEL_NOTE = "中止してもサーバー側で生成中の 1 枚は止まらず、終わるまで次の生成は始まりません。"

GalleryItem = tuple[str, str]
# 「履歴」タブで 1 ページに出す枚数（画像は縮小せずに送るので、多すぎると重くなる）
HISTORY_PAGE = 24
# 参考画像の番号に添える、プロンプトでの呼び方（doc/how-it-works.md「プロンプトで参考画像を指す書き方」）
ORDINALS = ["the first image", "the second image", "the third image", "the fourth image"]
REF_NOTE = (
    "<small>1 枚ずつ追加する。iPhone の HEIC も使える（JPEG に変換して送る）。並んだ順にモデルへ渡し、プロンプトでは番号の横の呼び方（the first image など）で指す。"
    "サイズを「参考画像に合わせる（auto）」にすると、出力の縦横比は最後の 1 枚で決まる。"
    "VRAM 16 GB の既定のサーバー（Q5_K_M・full-layer・QWEN_PREFIX_KV=fp8_v）では、CFG 1.0 なら 3 枚まで収まった。"
    "CFG 4.0 では 2 枚まで（3 枚使うときはサーバーを QWEN_PREFIX_KV=fp8 で起動する）</small>"
)
Update = tuple[list[GalleryItem], str]
DESCRIBE_PROMPT = "この画像を詳しく説明してください。"
DESCRIBE_NOTE = (
    "<small>サーバーの text encoder（Qwen3-VL 8B）が説明文を作る。画像生成と同じサーバーのまま使え、モデルの読み込み直しは要らない。"
    "text encoder を 1 層ずつ GPU へ送りながら動かすので遅い。空いている VRAM に置ける層は置いたままにして速くする。"
    "RTX 4090 Laptop で、既定のサーバー（full-layer）は 1 秒に 3 トークンほど、te-layer は 1.5 トークンほど。説明文を作っている間は画像の生成も待たされる。"
    "画像は 1024×1024 相当より大きければ縮めてから渡す</small>"
)


def parse_args() -> argparse.Namespace:
    """起動時の引数を解釈する。

    Returns:
        argparse.Namespace: 解釈済みの引数。

    Raises:
        SystemExit: 引数が不正な場合（argparse の既定動作）。
    """
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument(
        "--host",
        default="0.0.0.0",
        help="UI の待ち受けアドレス。既定は 0.0.0.0（同じネットワークから開ける）。この端末だけなら 127.0.0.1",
    )
    p.add_argument("--port", type=int, default=7860, help="UI の待ち受けポート")
    p.add_argument("--url", default=DEFAULT_URL, help="画像生成サーバーの URL")
    p.add_argument("--timeout", type=int, default=1800, help="1 リクエストのタイムアウト秒数")
    p.add_argument("-o", "--output-dir", type=Path, default=None, help="保存先。既定は outputs/<日時>_webui/")
    p.add_argument("--start-server", action="store_true", help="UI の起動と同時に vLLM サーバーも起動する")
    p.add_argument(
        "--model",
        default=os.environ.get("QWEN_MODEL") or autoconfig.DEFAULT_MODEL,
        choices=list(autoconfig.MODELS),
        help="UI から起動するサーバーのモデルの初期値。ステップ数・CFG の初期値もこれに合わせる"
        f"（既定は QWEN_MODEL、無ければ {autoconfig.DEFAULT_MODEL}）",
    )
    p.add_argument("--quant", default="auto", choices=QUANT_CHOICES, help="UI から起動するサーバーの量子化の初期値")
    p.add_argument(
        "--offload", default="auto", choices=OFFLOAD_CHOICES, help="UI から起動するサーバーのオフロード方式の初期値"
    )
    p.add_argument(
        "--keep-server",
        action="store_true",
        help="UI を終了しても、UI から起動したサーバーを止めない（次に UI を起動したとき引き継ぐ）",
    )
    p.add_argument(
        "--no-history",
        action="store_true",
        help="「履歴」タブ（outputs/ の過去の生成画像の閲覧）を出さない",
    )
    p.add_argument(
        "--auth-file",
        type=Path,
        default=None,
        help="「ユーザー名:パスワード」を 1 行書いたファイル。指定すると UI にログインを求める",
    )
    args = p.parse_args()
    if args.auth_file is not None:
        try:
            args.auth = read_auth_file(args.auth_file)
        except ValueError as e:
            p.error(str(e))
    else:
        args.auth = None
    problem = quant_problem(args.quant, args.model)
    if problem:
        p.error(problem.replace("`", ""))
    return args


class Session:
    """UI プロセスで共有する保存先と連番。

    保存先は最初の 1 枚を保存するときに作る。連番は ``history.jsonl`` の行数の続きから振る。
    """

    def __init__(
        self,
        url: str,
        timeout: int,
        out_dir: Path | None,
        manager: ServerManager,
        quant: str = "auto",
        offload: str = "auto",
        model: str = autoconfig.DEFAULT_MODEL,
    ) -> None:
        """
        Args:
            url: 画像生成サーバーの URL。
            timeout: 1 リクエストのタイムアウト秒数。
            out_dir: 保存先。None なら ``outputs/<日時>_webui/``。
            manager: vLLM サーバーの起動管理。
            quant: 画面の量子化の初期値。
            offload: 画面のオフロード方式の初期値。
            model: 画面のモデルの初期値。
        """
        self.url = url
        self.manager = manager
        self.quant = quant
        self.offload = offload
        self.model = model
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


def read_auth_file(path: Path) -> tuple[str, str]:
    """``--auth-file`` からユーザー名とパスワードを読む。

    パスワードを引数や環境変数で渡すと ``ps``・``systemctl show`` から見えるので、ファイルで受け取る。
    ほかのユーザーが読める権限なら警告を出す（止めはしない）。

    Args:
        path: 「ユーザー名:パスワード」を 1 行書いたファイル。空行と ``#`` で始まる行は飛ばす。

    Returns:
        tuple[str, str]: ユーザー名とパスワード。

    Raises:
        ValueError: ファイルが読めない、または書式が違う場合。
    """
    try:
        text = path.expanduser().read_text(encoding="utf-8")
        mode = path.expanduser().stat().st_mode
    except OSError as e:
        raise ValueError(f"--auth-file を読めません: {path}（{e.strerror}）") from e
    lines = [ln.strip() for ln in text.splitlines() if ln.strip() and not ln.strip().startswith("#")]
    if len(lines) != 1 or ":" not in lines[0]:
        raise ValueError(f"--auth-file には「ユーザー名:パスワード」を 1 行だけ書いてください: {path}")
    user, password = lines[0].split(":", 1)
    if not user or not password:
        raise ValueError(f"--auth-file のユーザー名かパスワードが空です: {path}")
    if mode & (stat.S_IRWXG | stat.S_IRWXO):
        print(f"警告: {path} をほかのユーザーも読めます。chmod 600 にしてください", file=sys.stderr, flush=True)
    return user, password


def lan_addresses() -> list[str]:
    """この端末の LAN 側 IPv4 アドレスを返す（見つからなければ空）。

    ``ip -j -4 addr show up`` から、リンクが上がっている（operstate が UP）インターフェースのアドレスを集める。
    有線と無線の両方が同じ LAN にある場合も、どちらからでも開けるので両方返す。
    ループバックと、Docker などの仮想ブリッジ（``docker``・``br-``・``veth``・``virbr``）は除く。
    ``ip`` が使えないときは、既定経路に使うアドレスを UDP ソケットの ``connect``（パケットは送らない）で調べる。

    Returns:
        list[str]: アドレス。重複なし。
    """
    found: list[str] = []
    try:
        out = subprocess.run(
            ["ip", "-j", "-4", "addr", "show", "up"], capture_output=True, text=True, timeout=5, check=True
        ).stdout
        for iface in json.loads(out):
            name = iface.get("ifname", "")
            if iface.get("operstate") != "UP" or name.startswith(VIRTUAL_IFACE_PREFIXES):
                continue
            found += [a["local"] for a in iface.get("addr_info", []) if a.get("family") == "inet"]
    except (OSError, subprocess.SubprocessError, ValueError, KeyError):
        pass
    if not found:
        try:
            with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
                s.connect(("192.0.2.1", 9))  # TEST-NET-1。経路を引くだけで送信はしない
                found.append(s.getsockname()[0])
        except OSError:
            pass
    return [a for a in dict.fromkeys(found) if not a.startswith("127.")]


def access_notes(host: str, port: int, auth: bool) -> list[str]:
    """起動時に表示する、UI を開く URL と注意を返す。

    Args:
        host: 待ち受けアドレス（``--host``）。
        port: 待ち受けポート。
        auth: ``--auth-file`` でログインを求めるか。

    Returns:
        list[str]: 表示する行。
    """
    if host in ("127.0.0.1", "localhost", "::1"):
        return [f"UI: http://127.0.0.1:{port}（この端末の中だけ）"]
    addrs = lan_addresses() if host in ("0.0.0.0", "") else [host]
    lines = [f"UI（LAN から）: http://{a}:{port}" for a in addrs] or [
        f"UI: {host}:{port} で待ち受けます（LAN 側のアドレスは見つかりませんでした）"
    ]
    if auth:
        lines.append("ログインを求めます（--auth-file）")
    else:
        lines.append(
            "警告: LAN に公開中で、認証はありません。同じネットワークの誰でも生成とサーバーの起動・停止、"
            "「履歴」タブでの outputs/ の画像の閲覧ができます"
            "（--auth-file でログインを付けるか、--host 127.0.0.1 でこの端末だけにする）"
        )
    return lines


def server_panel(manager: ServerManager) -> tuple[str, str, dict, dict]:
    """「vLLM サーバー」欄の表示を作る。

    Args:
        manager: vLLM サーバーの起動管理。

    Returns:
        tuple: 状態の Markdown、ログの末尾、起動ボタン・停止ボタンの更新。
    """
    st = manager.status()
    head = f"{STATE_ICONS.get(st.state, '')} **vLLM サーバー**: {st.message}　`{manager.url}`"
    log = manager.log_tail(LOG_LINES)
    if manager.log_path:
        head += f"  \n<small>ログ: `{manager.log_path}`</small>"
    can_start = st.state in ("stopped", "exited")
    can_stop = st.managed and st.state != "busy"
    return head, log, gr.update(interactive=can_start), gr.update(interactive=can_stop)


def local_quant_choices(model: str | None = None) -> list[str]:
    """量子化の選択肢（``auto`` と、そのモデルの取得済みの量子化）を返す。"""
    return ["auto", *autoconfig.local_quants(model)]


def quant_problem(quant: str, model: str | None = None) -> str | None:
    """そのモデル・量子化でサーバーを起動できなければ理由を返す。

    Args:
        quant: 量子化（``auto`` で自動）。
        model: ``autoconfig.MODELS`` の名前（None で既定）。

    Returns:
        str | None: 起動できるなら None。そうでなければ利用者向けの理由。
    """
    if quant in autoconfig.UNSUPPORTED:
        return f"{quant} はこの環境では使えません: {autoconfig.UNSUPPORTED[quant]}"
    m = autoconfig.get_model(model)
    have = autoconfig.local_quants(m.key)
    if not have:
        return (
            f"{m.label}の GGUF がキャッシュに 1 つもありません（`{autoconfig.gguf_snapshot(m.key)}`）。"
            f"`QWEN_MODEL={m.key} scripts/download.sh` で取得してください"
        )
    if quant not in ("auto", *have):
        return f"{m.label}の {quant} の GGUF は取得していません。`{autoconfig.download_hint(quant, m.key)}`"
    return None


def problem_md(problem: str) -> str:
    """``server_problem`` の理由を Markdown にする（URL が自動リンクにならないようコードにする）。

    Args:
        problem: ``server_problem`` の戻り値。

    Returns:
        str: 状態表示。
    """
    return "🔴 " + re.sub(r"(https?://[^\s（]+)", r"`\1`", problem).replace("\n", "  \n")


def ref_captions(files: list[str]) -> list[GalleryItem]:
    """参考画像の一覧を、番号とプロンプトでの呼び方を添えたギャラリーの項目にする。

    Args:
        files: 参考画像のパス（渡す順）。

    Returns:
        list[GalleryItem]: （画像パス, キャプション）。最後の 1 枚には、出力の縦横比を決めることを添える。
    """
    items = []
    for i, f in enumerate(files):
        caption = f"{i + 1}: {ORDINALS[i] if i < len(ORDINALS) else f'image {i + 1}'}（{Path(f).name}）"
        if i == len(files) - 1:
            caption += " ※auto の縦横比はこの画像"
        items.append((f, caption))
    return items


def add_ref(files: list[str], new: str | None) -> tuple[list[str], str | None]:
    """参考画像を末尾に 1 枚足す。

    Args:
        files: 今の参考画像（渡す順）。
        new: 追加する画像のパス。

    HEIC や EXIF に回転の指定がある写真は、ここで JPEG（透過があれば PNG）に変換したファイルを足す。
    ブラウザは HEIC を表示できないので、一覧のプレビューにも変換後の画像を使うため。
    変換後のファイルは、アップロードされたファイルと同じディレクトリ（Gradio のアップロード先）に、拡張子を変えて書く。

    Returns:
        tuple: 新しい一覧と、利用者向けの表示（無ければ None）。上限を超える・画像として読めない場合は足さず、⚠️ で返す。
    """
    files = list(files or [])
    if not new:
        return files, None
    if len(files) >= MAX_REF_IMAGES:
        return files, f"⚠️ 参考画像は {MAX_REF_IMAGES} 枚までです"
    try:
        ref = load_ref_images([new])[0]
    except ValueError as e:
        return files, f"⚠️ {e}"
    if not ref.converted:
        return [*files, new], None
    src = Path(new)
    dest = src.with_name(f"{src.stem}_converted{ref.ext}")
    try:
        dest.write_bytes(ref.data)
    except OSError as e:
        return files, f"⚠️ 変換した画像を保存できません: {e}"
    return [*files, str(dest)], f"ℹ️ {src.name} を {ref.converted} に変換して追加しました"


def move_ref(files: list[str], index: int | None, step: int) -> tuple[list[str], int | None]:
    """選んだ参考画像を前後へ動かす。

    Args:
        files: 今の参考画像（渡す順）。
        index: 動かす画像の位置（0 始まり）。None なら何もしない。
        step: -1 で前へ、+1 で後へ。

    Returns:
        tuple: 新しい一覧と、動かしたあとの位置（選択を追従させる）。端なら動かさない。
    """
    files = list(files or [])
    if index is None or not 0 <= index < len(files):
        return files, None
    to = index + step
    if not 0 <= to < len(files):
        return files, index
    files[index], files[to] = files[to], files[index]
    return files, to


def remove_ref(files: list[str], index: int | None) -> list[str]:
    """選んだ参考画像を外す。

    Args:
        files: 今の参考画像（渡す順）。
        index: 外す画像の位置（0 始まり）。None や範囲外なら何もしない。

    Returns:
        list[str]: 新しい一覧。
    """
    files = list(files or [])
    if index is not None and 0 <= index < len(files):
        del files[index]
    return files


def make_generate(session: Session):
    """``Session`` を閉じ込めた生成関数（Gradio の generator）を作る。

    Args:
        session: 保存先と連番。

    Returns:
        Callable: Gradio のイベントに渡す関数。
    """

    def generate(
        prompt: str,
        ref_files: list[str] | None,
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
            ref_files: 参考画像のパス（最大 ``MAX_REF_IMAGES`` 枚、画面に並んだ順）。空なら text-to-image。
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
        refs = []
        try:
            refs = load_ref_images(list(ref_files or []))
        except ValueError as e:
            problems.append(str(e))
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
            st = session.manager.status()
            if st.state in ("loading", "busy"):
                yield gallery, f"🟡 サーバーはまだ準備中です（{st.message}）。🟢 になってから押してください"
            elif st.state in ("stopped", "exited"):
                yield gallery, "🔴 サーバーが起動していません。「サーバー」タブから起動してください"
            else:
                yield gallery, problem_md(problem)
            return

        lines: list[str] = []
        total = 0.0
        ref_records = None
        if refs:
            order = "、".join(f"{i + 1}: {r.path.name}" for i, r in enumerate(refs))
            notes.append(f"参考画像 {len(refs)} 枚から生成します（/v1/images/edits。渡す順 {order}）")

        def status(head: str) -> str:
            shown = lines[-STATUS_LINES:]
            if len(lines) > len(shown):
                shown = [f"…（前の {len(lines) - len(shown)} 枚の結果は省略）", *shown]
            return "  \n".join([head, *shown, *(f"ℹ️ {n}" for n in notes)])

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
                    images=refs,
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
                if refs:
                    if ref_records is None:
                        ref_records = save_ref_images(session.out_dir, refs)
                    record["images"] = ref_records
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


EDIT_METHODS = [
    ("全体を編集", "whole"),
    ("赤い印で囲んだ場所だけ編集", "mark"),
]
# 「編集」タブの元画像と編集結果の高さ（2 つを同じ大きさで並べる）
EDIT_AREA_HEIGHT = 640
LICENSE_NOTE = (
    "<small>モデル（Qwen-Image-2.1）は Qwen Research License で、非商用（研究・評価目的）に限る。"
    "生成画像・編集画像・説明文・訳文も商用目的では作れない・使えない（LICENSE-MODEL.md）。このリポジトリのコードは Apache License 2.0</small>"
)
EDIT_NOTE = (
    "<small>生成した画像を指示で編集する（サーバーの再起動は要らない）。元画像は「生成」「履歴」タブの「この画像を編集」で送るか、ここにアップロードする。"
    "場所を指定するときは、画像の上に赤いブラシで編集したい場所を丸く囲み、「赤い印で囲んだ場所だけ編集」を選ぶ（印を描き込んだ画像を送る）。"
    "指示は英語で書く。印のときは、編集する物を円で指して書く（例: Change the color of the circled mug to green.）。"
    "「the mug」だけだと、ほかの目立つ物が変わることがある。送るときは指示の後ろに「円を消し、ほかは変えない」を足す。"
    "ステップ数・CFG・シード・枚数は、左のサイドバー（生成のオプション）の値を使う。"
    "シードによっては画像全体がざらついて失敗することがあるので、そのときはシードを変えるか、枚数を 2 枚以上にする</small>"
)


def editor_parts(value: dict | None) -> tuple:
    """``gr.ImageEditor`` の値から、元画像・描いたレイヤー・合成結果を取り出す。

    Args:
        value: エディタの値（``background``・``layers``・``composite``）。

    Returns:
        tuple: (元画像, レイヤーの一覧, 合成結果)。元画像が無ければ (None, [], None)。
    """
    if not value or value.get("background") is None:
        return None, [], None
    return value["background"], list(value.get("layers") or []), value.get("composite")


def make_edit(session: Session):
    """``Session`` を閉じ込めた編集関数（Gradio の generator）を作る。

    Args:
        session: 保存先と連番。

    Returns:
        Callable: Gradio のイベントに渡す関数。
    """

    def edit(
        editor: dict | None,
        source_path: str | None,
        method: str,
        instruction: str,
        steps: float | None,
        cfg_scale: float | None,
        seed: str | None,
        count: float,
    ) -> Iterator[Update]:
        """1 枚ずつ編集し、できるたびにギャラリーと状態表示を更新する。

        Args:
            editor: エディタの値（元画像と描いた印）。
            source_path: 元画像のパス（「生成」「履歴」タブから送ったとき。アップロードなら None）。
            method: ``whole`` / ``mark``。
            instruction: 編集の指示。
            steps: ステップ数。
            cfg_scale: true_cfg_scale。
            seed: 最初のシード（文字列）。空ならランダム、指定時は 1 枚ごとに +1。
            count: 枚数。

        Yields:
            Update: ギャラリーの項目と、状態表示の Markdown。
        """
        gallery: list[GalleryItem] = []
        problems = []
        source, layers, composite = editor_parts(editor)
        # 「この画像を編集」で送った画像なら、元のファイルの画素を使う（エディタの画像はブラウザを経由して ±1 ほどずれる）。
        # 送ったあとに別の画像をアップロードしていれば、送った画像は元画像ではないので記録しない
        source_file = imageedit.resolve_source(source, source_path, session.out_dir) if source is not None else None
        if source_file is not None:
            with Image.open(source_file) as f:
                source = f.convert("RGB")
        source_path = str(source_file) if source_file else None
        inputs = None
        if source is None:
            problems.append("元画像を入れてください（「生成」「履歴」タブの「この画像を編集」か、アップロード）")
        else:
            try:
                inputs = imageedit.prepare_edit(source, layers, composite, method, instruction or "")
            except ValueError as e:
                problems.append(str(e))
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
        problem = server_problem(session.url)
        if problem:
            yield gallery, problem_md(problem)
            return

        steps, count, cfg_scale = int(steps), int(count), float(cfg_scale)
        refs = imageedit.to_refs(inputs)
        label = dict((v, k) for k, v in EDIT_METHODS)[method]
        lines: list[str] = []
        total = 0.0
        ref_records = None
        notes = [f"{label}・出力 {inputs.size}・送るプロンプト: `{inputs.prompt}`"]
        hint = imageedit.mark_hint(method, instruction or "")
        if hint:
            notes.append(hint)
        if method == "whole" and imageedit.strokes_alpha(layers, source.size).getbbox() is not None:
            notes.append("赤い印を描いていますが「全体を編集」なので印は使っていません（場所を指定するときは「赤い印で囲んだ場所だけ編集」を選ぶ）")

        def status(head: str) -> str:
            shown = lines[-STATUS_LINES:]
            if len(lines) > len(shown):
                shown = [f"…（前の {len(lines) - len(shown)} 枚の結果は省略）", *shown]
            return "  \n".join([head, *shown, *(f"ℹ️ {n}" for n in notes)])

        for i in range(count):
            seed_i = pick_seed(base_seed, i)
            yield gallery, status(f"⏳ {i + 1}/{count} 枚目を編集中（seed={seed_i}）… {CANCEL_NOTE}")
            try:
                png, sec = request_image(
                    session.url,
                    inputs.prompt,
                    size=inputs.size,
                    seed=seed_i,
                    steps=steps,
                    cfg_scale=cfg_scale,
                    negative_prompt=None,
                    timeout=session.timeout,
                    images=refs,
                )
            except (urllib.error.URLError, OSError, ValueError, KeyError, IndexError) as e:
                lines.append(f"❌ {i + 1}/{count} 枚目: {describe_error(e)}")
                yield gallery, status(f"🔴 エラーで止めました（{len(gallery)} 枚保存）")
                return
            record = {
                "prompt": inputs.prompt,
                "seed": seed_i,
                "size": inputs.size,
                "steps": steps,
                "cfg_scale": cfg_scale,
                "cfg_range": None,
                "negative_prompt": None,
                "seconds": round(sec, 2),
                "edit": {"method": method, "instruction": instruction.strip(), "source": source_path},
            }
            try:
                if ref_records is None:
                    ref_records = save_ref_images(session.out_dir, refs)
                record["images"] = ref_records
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

    return edit


TRANSLATE_NOTE = (
    "<small>日本語のプロンプトは英語にすると指示に従いやすい（3 つ並べる・真ん中だけ緑、などが守られやすい）。"
    "訳文はサーバーの text encoder が作り、引用符（「」『』\"\"）の中は画像に描く文字として訳さない。1 件 10〜20 秒ほど</small>"
)


def make_translate(session: Session):
    """プロンプトを翻訳する関数（Gradio のイベント）を作る。

    Args:
        session: サーバーの URL などを持つ。

    Returns:
        Callable: ``(文, 翻訳先) -> (訳文, 翻訳前の文, 状態表示)``。失敗したら文はそのまま。
    """

    def translate(text: str, target: str) -> tuple:
        text = text or ""
        if not text.strip():
            return gr.skip(), gr.skip(), "⚠️ 翻訳する文を入れてください"
        problem = server_problem(session.url)
        if problem:
            return gr.skip(), gr.skip(), problem_md(problem)
        try:
            r = request_translation(session.url, text, target, timeout=session.timeout)
        except Exception as e:  # noqa: BLE001  通信・サーバーのエラーは画面に出す
            return gr.skip(), gr.skip(), f"⚠️ {describe_error(e)}"
        label = "日本語→英語" if target == "en" else "英語→日本語"
        return r.get("text", ""), text, f"<small>✅ {label}に翻訳しました（{r.get('seconds', 0):.1f} 秒）。「翻訳前に戻す」で元の文に戻せます</small>"

    return translate


def gallery_pick(items: list | None, index: int | None) -> str | None:
    """ギャラリーの値と選んだ位置から、画像のパスを返す。

    何も選んでいなければ、最後（いちばん新しい）の画像を返す。画像が 1 枚だけのとき、ギャラリーは最初から
    拡大表示になり、クリックしないと選択のイベントが起きないため。

    Args:
        items: ギャラリーの値。
        index: 選んだ位置。None なら最後の画像。

    Returns:
        str | None: 画像のパス。ギャラリーが空なら None。
    """
    if not items:
        return None
    if index is None or not 0 <= index < len(items):
        index = len(items) - 1
    item = items[index]
    path = item[0] if isinstance(item, (list, tuple)) else item
    if isinstance(path, dict):  # Gradio のバージョンによっては {"image": {"path": ...}} の形で来る
        path = (path.get("image") or path).get("path")
    return str(path) if path else None


def make_describe(session: Session):
    """画像の説明文を作る関数（Gradio のイベント）を作る。

    Args:
        session: サーバーの URL などを持つ。

    Returns:
        Callable: Gradio のイベントに渡す関数。
    """

    def describe(files: list[str] | None, instruction: str, max_tokens: float, temperature: float) -> tuple[str, str]:
        """説明文を作らせて、説明文と状態表示を返す。

        Args:
            files: 画像のパス（最大 ``MAX_REF_IMAGES`` 枚）。
            instruction: 指示文。空なら既定（``DESCRIBE_PROMPT``）。
            max_tokens: 生成する最大トークン数。
            temperature: 0 なら毎回同じ文、正なら揺らぎのある文になる。

        Returns:
            tuple[str, str]: 説明文（失敗時は空）と、状態表示の Markdown。
        """
        try:
            images = load_ref_images(list(files or []))
        except ValueError as e:
            return "", f"⚠️ {e}"
        if not images:
            return "", "⚠️ 画像を入れてください"
        problem = server_problem(session.url)
        if problem:
            return "", problem_md(problem)
        try:
            r = request_description(
                session.url,
                images,
                (instruction or "").strip() or DESCRIBE_PROMPT,
                max_tokens=int(max_tokens),
                temperature=float(temperature),
                timeout=session.timeout,
            )
        except Exception as e:  # noqa: BLE001  通信・サーバーのエラーは画面に出す
            return "", f"⚠️ {describe_error(e)}"
        usage = r.get("usage", {})
        out = usage.get("completion_tokens", 0)
        sec = r.get("seconds", 0.0)
        rate = f"、{out / sec:.1f} トークン/秒" if sec else ""
        cut = "。上限に達したので途中で切れている可能性がある" if out >= int(max_tokens) else ""
        return r.get("text", ""), f"✅ {sec:.1f} 秒（入力 {usage.get('prompt_tokens', 0)}・出力 {out} トークン{rate}）{cut}"

    return describe


def ref_size(files: list[str] | None) -> tuple:
    """参考画像に合わせた幅・高さを返す（読めない画像があれば変えない）。

    Args:
        files: 参考画像のパス。

    Returns:
        tuple: 幅と高さ。参考画像が無ければ 1024×1024。
    """
    try:
        refs = load_ref_images(list(files or []))
    except ValueError:
        return gr.skip(), gr.skip()
    return parse_size(resolve_size(AUTO_SIZE, refs))


def build_ui(session: Session, history_root: Path | None = None) -> gr.Blocks:
    """画面を組み立てる。

    Args:
        session: 保存先と連番。
        history_root: 「履歴」タブで見せるディレクトリ（``outputs/``）。None ならタブを出さない。

    Returns:
        gr.Blocks: 組み立てた画面。
    """
    init = autoconfig.MODELS[session.model]
    with gr.Blocks(title="Atelier-with-Qwen") as demo:
        manager = session.manager
        # 生成の条件（サイズ・ステップ数など）はサイドバーにまとめる。どのタブからでも開ける
        with gr.Sidebar(label="生成のオプション", open=False, elem_id="options-sidebar"):
            gr.Markdown("### 生成のオプション")
            preset = gr.Dropdown(
                [AUTO_PRESET, *SIZE_PRESETS, CUSTOM],
                value=DEFAULT_PRESET,
                label="サイズ",
                info="参考画像に合わせると、最後の参考画像の縦横比で面積を約 1024×1024 にする",
            )
            with gr.Row():
                width = gr.Number(1024, label="幅", precision=0, step=32, minimum=32, min_width=80)
                height = gr.Number(1024, label="高さ", precision=0, step=32, minimum=32, min_width=80)
            steps = gr.Slider(1, 100, value=init.steps, step=1, label="ステップ数", elem_id="steps")
            cfg = gr.Slider(
                1.0,
                10.0,
                value=init.cfg_scale,
                step=0.1,
                label="CFG（true_cfg_scale）",
                info="1.0 で CFG なし（ネガティブプロンプトは効かない）",
                elem_id="cfg",
            )
            seed = gr.Textbox(label="シード", placeholder="ランダム", info="空ならランダム。指定時は 1 枚ごとに +1")
            count = gr.Slider(1, MAX_COUNT, value=1, step=1, label="枚数")
        gr.Markdown("# Atelier-with-Qwen")
        gr.Markdown(LICENSE_NOTE, elem_id="license-note")
        server_md = gr.Markdown(elem_id="server-md")
        with gr.Tabs() as tabs:
            with gr.Tab("生成", id="generate"):
                gr.Markdown("<small>サイズ・ステップ数・CFG・シード・枚数は、左のサイドバー（生成のオプション）で設定する</small>")
                with gr.Row():
                    with gr.Column(scale=2):
                        prompt = gr.Textbox(label="プロンプト", lines=4, placeholder="A ceramic teapot on a wooden table")
                        with gr.Row():
                            gen_to_en = gr.Button("英語に翻訳", size="sm", min_width=80, elem_id="gen-to-en")
                            gen_to_ja = gr.Button("日本語に翻訳", size="sm", min_width=80, elem_id="gen-to-ja")
                            gen_undo = gr.Button("翻訳前に戻す", size="sm", min_width=80, elem_id="gen-undo")
                        gen_tr_msg = gr.Markdown(TRANSLATE_NOTE, elem_id="gen-tr-msg")
                        gen_prev = gr.State(None)  # 翻訳する前のプロンプト
                        refs = gr.State([])  # 参考画像のパス（渡す順）
                        ref_index = gr.State(None)  # ギャラリーで選んでいる位置
                        ref_add = gr.File(
                            label=f"参考画像を追加（任意、1 枚ずつ。最大 {MAX_REF_IMAGES} 枚）",
                            file_count="single",
                            file_types=["image", ".heic", ".heif"],
                            type="filepath",
                            height=110,
                            elem_id="ref-add",
                        )
                        gr.Markdown(REF_NOTE)
                        with gr.Group(visible=False) as ref_box:
                            refs_preview = gr.Gallery(
                                label="参考画像（この順でモデルに渡す。クリックで選ぶ）",
                                columns=MAX_REF_IMAGES,
                                height=200,
                                object_fit="contain",
                                interactive=False,
                                allow_preview=False,
                                elem_id="ref-gallery",
                            )
                            with gr.Row():
                                ref_up = gr.Button("◀ 前へ", size="sm", elem_id="ref-up")
                                ref_down = gr.Button("後へ ▶", size="sm", elem_id="ref-down")
                                ref_del = gr.Button("選んだ画像を外す", size="sm", elem_id="ref-del")
                                ref_clear = gr.Button("すべて外す", size="sm", elem_id="ref-clear")
                        ref_msg = gr.Markdown(elem_id="ref-msg")
                        negative = gr.Textbox(
                            label="ネガティブプロンプト（任意）",
                            lines=2,
                            info="CFG はネガティブプロンプトがあるときだけ効く。避けたい要素が無ければ空白 1 文字でよい",
                        )
                        with gr.Row():
                            run = gr.Button("生成", variant="primary", elem_id="run-btn")
                            stop = gr.Button("中止", variant="stop", elem_id="stop-btn")
                        gr.Markdown(f"<small>{CANCEL_NOTE}</small>")
                    with gr.Column(scale=3):
                        gallery = gr.Gallery(label="生成画像", columns=2, height=640, object_fit="contain", elem_id="gen-gallery")
                        status = gr.Markdown(elem_id="status-md")
                        gen_to_edit = gr.Button("選んだ画像を編集する（選ばなければ最新の 1 枚）", elem_id="gen-to-edit")
            with gr.Tab("編集", id="edit"):
                gr.Markdown(EDIT_NOTE)
                edit_source = gr.State(None)  # 元画像のパス（送ってきたとき）
                # 指示と設定を上に置き、その下に元画像と編集結果を同じ大きさで横に並べる
                with gr.Row(equal_height=True):
                    with gr.Column(scale=1, min_width=240):
                        edit_method = gr.Radio(EDIT_METHODS, value="whole", label="編集する場所", elem_id="edit-method")
                    with gr.Column(scale=3):
                        edit_prompt = gr.Textbox(
                            label="編集の指示（英語）",
                            lines=3,
                            placeholder="Change the color of the circled mug to green.",
                            elem_id="edit-prompt",
                        )
                        with gr.Row():
                            edit_to_en = gr.Button("英語に翻訳", size="sm", min_width=80, elem_id="edit-to-en")
                            edit_to_ja = gr.Button("日本語に翻訳", size="sm", min_width=80, elem_id="edit-to-ja")
                            edit_undo = gr.Button("翻訳前に戻す", size="sm", min_width=80, elem_id="edit-undo")
                        edit_prev = gr.State(None)  # 翻訳する前の指示
                edit_preview = gr.Markdown(elem_id="edit-preview")
                edit_tr_msg = gr.Markdown(elem_id="edit-tr-msg")
                with gr.Row():
                    edit_run = gr.Button("編集", variant="primary", elem_id="edit-run")
                    edit_stop = gr.Button("中止", variant="stop", elem_id="edit-stop")
                with gr.Row(equal_height=True):
                    with gr.Column(scale=1, min_width=320):
                        edit_canvas = gr.ImageEditor(
                            label="元画像（赤いブラシで編集したい場所を描く）",
                            type="pil",
                            image_mode="RGBA",
                            format="png",  # 既定の webp は非可逆で、編集に送る元画像が劣化する
                            sources=["upload", "clipboard"],
                            brush=gr.Brush(colors=[imageedit.MARK_COLOR], default_color=imageedit.MARK_COLOR, color_mode="fixed", default_size=12),
                            eraser=gr.Eraser(default_size=24),
                            transforms=(),
                            layers=False,
                            height=EDIT_AREA_HEIGHT,
                            elem_id="edit-canvas",
                        )
                    with gr.Column(scale=1, min_width=320):
                        edit_gallery = gr.Gallery(
                            label="編集結果",
                            columns=2,
                            height=EDIT_AREA_HEIGHT,
                            object_fit="contain",
                            interactive=False,  # 結果の表示専用（アップロードの欄にしない）
                            elem_id="edit-gallery",
                        )
                with gr.Row():
                    with gr.Column(scale=1, min_width=320):
                        pass
                    with gr.Column(scale=1, min_width=320):
                        edit_status = gr.Markdown(elem_id="edit-status")
                        edit_again = gr.Button("選んだ結果（選ばなければ最新）を元画像にして続けて編集する", elem_id="edit-again")
            with gr.Tab("画像の説明", id="describe"):
                gr.Markdown(DESCRIBE_NOTE)
                with gr.Row():
                    with gr.Column(scale=2):
                        desc_files = gr.File(
                            label=f"画像（最大 {MAX_REF_IMAGES} 枚）",
                            file_count="multiple",
                            file_types=["image", ".heic", ".heif"],
                            type="filepath",
                            elem_id="desc-files",
                        )
                        desc_preview = gr.Gallery(
                            columns=MAX_REF_IMAGES,
                            height=200,
                            object_fit="contain",
                            interactive=False,
                            allow_preview=False,
                            show_label=False,
                            visible=False,
                        )
                        desc_prompt = gr.Textbox(
                            label="指示（任意）",
                            lines=2,
                            placeholder=DESCRIBE_PROMPT,
                            info="空なら「この画像を詳しく説明してください。」。英語の生成プロンプトにしたいときは、例えば "
                            "「Describe this image as a detailed English prompt for an image generation model.」",
                            elem_id="desc-prompt",
                        )
                        with gr.Row():
                            desc_max = gr.Slider(16, 2048, value=512, step=16, label="最大トークン数")
                            desc_temp = gr.Slider(
                                0.0, 1.5, value=0.0, step=0.05, label="temperature", info="0 で毎回同じ文"
                            )
                        desc_run = gr.Button("説明させる", variant="primary", elem_id="desc-run")
                    with gr.Column(scale=3):
                        desc_text = gr.Textbox(
                            label="説明文", lines=16, max_lines=40, buttons=["copy"], elem_id="desc-text"
                        )
                        desc_status = gr.Markdown(elem_id="desc-status")
                        desc_to_prompt = gr.Button("この説明文を生成のプロンプトに入れる", elem_id="desc-to-prompt")
            if history_root is not None:
                with gr.Tab("履歴", id="history"):
                    gr.Markdown(
                        f"<small>`{history_root}` の下の過去の生成画像を見る（読み取り専用）。"
                        "画像を選ぶと条件（`history.jsonl`）が出る</small>"
                    )
                    with gr.Row():
                        hist_dir = gr.Dropdown([], label="ディレクトリ（新しい順）", scale=4, elem_id="hist-dir")
                        hist_refresh = gr.Button("一覧を更新", scale=1, elem_id="hist-refresh")
                    with gr.Row():
                        hist_prev = gr.Button("◀ 前のページ", size="sm", elem_id="hist-prev")
                        hist_page_md = gr.Markdown(elem_id="hist-page")
                        hist_next = gr.Button("次のページ ▶", size="sm", elem_id="hist-next")
                    with gr.Row():
                        with gr.Column(scale=3):
                            hist_gallery = gr.Gallery(
                                label="画像", columns=4, height=640, object_fit="contain", elem_id="hist-gallery"
                            )
                        with gr.Column(scale=2):
                            hist_info = gr.Markdown(elem_id="hist-info")
                            hist_refs = gr.Gallery(
                                label="この画像の参考画像（渡した順）",
                                columns=4,
                                height=160,
                                object_fit="contain",
                                visible=False,
                                allow_preview=False,
                                elem_id="hist-refs",
                            )
                            hist_load = gr.Button(
                                "この条件を生成フォームに読み込む", interactive=False, elem_id="hist-load"
                            )
                            hist_to_edit = gr.Button("この画像を編集する", interactive=False, elem_id="hist-to-edit")
            with gr.Tab("サーバー", id="server"):
                with gr.Row():
                    model = gr.Dropdown(
                        MODEL_CHOICES,
                        value=session.model,
                        label="モデル",
                        info="切り替えると、生成のステップ数・CFG もそのモデルの推奨値にする。起動中のサーバーには「再起動」で反映",
                        elem_id="srv-model",
                    )
                    quant = gr.Dropdown(
                        local_quant_choices(session.model),
                        value=session.quant,
                        label="量子化",
                        info="取得済み（HF キャッシュにある）ものだけを表示。auto は Q5_K_M・full-layer（参考画像向けの既定）、収まらなければ端末の VRAM・RAM に合わせて選ぶ",
                    )
                    offload = gr.Dropdown(OFFLOAD_CHOICES, value=session.offload, label="オフロード方式")
                with gr.Row():
                    srv_start = gr.Button("起動", variant="primary")
                    srv_stop = gr.Button("停止")
                    srv_restart = gr.Button("再起動（設定を変えて起動し直す）")
                srv_msg = gr.Markdown()
                srv_log = gr.Textbox(label="サーバーのログ（末尾）", lines=LOG_LINES, max_lines=LOG_LINES, autoscroll=True)

        def preset_size(name: str, files: list[str] | None) -> tuple:
            if name == AUTO_PRESET:
                return ref_size(files)
            return SIZE_PRESETS.get(name, (gr.skip(), gr.skip()))

        preset.change(preset_size, inputs=[preset, refs], outputs=[width, height])

        def refs_changed(files: list[str] | None, name: str, index: int | None) -> tuple:
            """一覧の表示を更新し、参考画像を入れたらサイズを auto に、外したら既定に戻す（カスタムのときは触らない）。"""
            files = list(files or [])
            preview = gr.update(value=ref_captions(files), selected_index=index)
            box = gr.update(visible=bool(files))
            adder = gr.update(interactive=len(files) < MAX_REF_IMAGES)
            if files and name != CUSTOM:
                return preview, box, adder, AUTO_PRESET, *ref_size(files)
            if not files and name == AUTO_PRESET:
                return preview, box, adder, DEFAULT_PRESET, *SIZE_PRESETS[DEFAULT_PRESET]
            return preview, box, adder, gr.skip(), gr.skip(), gr.skip()

        refs.change(
            refs_changed,
            inputs=[refs, preset, ref_index],
            outputs=[refs_preview, ref_box, ref_add, preset, width, height],
        )

        def on_add(files: list[str], new: str | None) -> tuple:
            files, msg = add_ref(files, new)
            return files, None, msg or ""

        # 追加したら入力欄を空にし、次の 1 枚を受け付ける
        ref_add.upload(on_add, inputs=[refs, ref_add], outputs=[refs, ref_add, ref_msg])

        def on_select(evt: gr.SelectData) -> int:
            return evt.index

        refs_preview.select(on_select, outputs=ref_index)
        ref_up.click(lambda f, i: move_ref(f, i, -1), inputs=[refs, ref_index], outputs=[refs, ref_index])
        ref_down.click(lambda f, i: move_ref(f, i, +1), inputs=[refs, ref_index], outputs=[refs, ref_index])
        ref_del.click(lambda f, i: (remove_ref(f, i), None, ""), inputs=[refs, ref_index], outputs=[refs, ref_index, ref_msg])
        ref_clear.click(lambda: ([], None, ""), outputs=[refs, ref_index, ref_msg])

        def match_preset(w: float | None, h: float | None) -> str:
            return next((k for k, v in SIZE_PRESETS.items() if v == (w, h)), CUSTOM)

        for box in (width, height):
            box.input(match_preset, inputs=[width, height], outputs=preset)
        event = run.click(
            make_generate(session),
            inputs=[prompt, refs, negative, width, height, steps, cfg, seed, count],
            outputs=[gallery, status],
            concurrency_id="generate",
            concurrency_limit=1,
        )
        stop.click(
            lambda: STOPPED_MSG,
            outputs=status,
            cancels=[event],
        )

        desc_files.change(
            lambda f: gr.update(value=list(f or []), visible=bool(f)), inputs=desc_files, outputs=desc_preview
        )
        # 画像の生成と同じ枠で順に動かす（サーバーも 1 件ずつしか処理しない）
        desc_run.click(
            make_describe(session),
            inputs=[desc_files, desc_prompt, desc_max, desc_temp],
            outputs=[desc_text, desc_status],
            concurrency_id="generate",
            concurrency_limit=1,
        )
        desc_to_prompt.click(
            lambda t: (t, gr.Tabs(selected="generate")) if t else (gr.skip(), gr.skip()),
            inputs=desc_text,
            outputs=[prompt, tabs],
        )

        gen_pick = gr.State(None)  # 「生成」タブのギャラリーで選んだ位置
        edit_pick = gr.State(None)  # 「編集」タブのギャラリーで選んだ位置
        gallery.select(on_select, outputs=gen_pick)
        edit_gallery.select(on_select, outputs=edit_pick)
        # 生成し直したら選択を外す（前の回の位置のまま、別の画像を送らないように）
        run.click(lambda: None, outputs=gen_pick)
        edit_run.click(lambda: None, outputs=edit_pick)

        def send_to_edit(path: str | None) -> tuple:
            """画像を「編集」タブの元画像にし、タブを切り替える。"""
            if not path:
                return gr.skip(), gr.skip(), gr.skip(), "⚠️ 送る画像がありません（先に生成するか、画像を選んでください）"
            return path, path, gr.Tabs(selected="edit"), ""

        gen_to_edit.click(
            lambda items, i: send_to_edit(gallery_pick(items, i)),
            inputs=[gallery, gen_pick],
            outputs=[edit_canvas, edit_source, tabs, status],
        )
        edit_again.click(
            lambda items, i: send_to_edit(gallery_pick(items, i)),
            inputs=[edit_gallery, edit_pick],
            outputs=[edit_canvas, edit_source, tabs, edit_status],
        )

        def preview_prompt(method: str, instruction: str) -> str:
            if not (instruction or "").strip():
                return ""
            text = f"<small>送るプロンプト: `{imageedit.build_prompt(method, instruction)}`</small>"
            hint = imageedit.mark_hint(method, instruction)
            return f"{text}  \n<small>⚠️ {hint}</small>" if hint else text

        for comp in (edit_method, edit_prompt):
            comp.change(preview_prompt, inputs=[edit_method, edit_prompt], outputs=edit_preview)

        edit_event = edit_run.click(
            make_edit(session),
            inputs=[edit_canvas, edit_source, edit_method, edit_prompt, steps, cfg, seed, count],
            outputs=[edit_gallery, edit_status],
            concurrency_id="generate",
            concurrency_limit=1,
        )
        edit_stop.click(lambda: STOPPED_MSG, outputs=edit_status, cancels=[edit_event])

        translate = make_translate(session)
        for box, prev, msg, to_en, to_ja, undo in (
            (prompt, gen_prev, gen_tr_msg, gen_to_en, gen_to_ja, gen_undo),
            (edit_prompt, edit_prev, edit_tr_msg, edit_to_en, edit_to_ja, edit_undo),
        ):
            # 翻訳もサーバーで 1 件ずつ処理するので、生成・編集と同じ枠で順に動かす
            to_en.click(lambda t: translate(t, "en"), inputs=box, outputs=[box, prev, msg], concurrency_id="generate")
            to_ja.click(lambda t: translate(t, "ja"), inputs=box, outputs=[box, prev, msg], concurrency_id="generate")
            undo.click(
                lambda p: (p, None, "<small>翻訳前の文に戻しました</small>") if p is not None
                else (gr.skip(), gr.skip(), "<small>戻す文がありません（まだ翻訳していません）</small>"),
                inputs=prev,
                outputs=[box, prev, msg],
            )

        panel = [server_md, srv_log, srv_start, srv_stop]

        def do_start(m: str, q: str, o: str) -> str:
            problem = quant_problem(q, m)
            return problem or manager.start(q, o, model=m)

        def do_stop() -> str:
            return manager.stop()

        def do_restart(m: str, q: str, o: str) -> str:
            problem = quant_problem(q, m)
            if problem:
                return problem  # 起動できない設定なら、動いているサーバーは止めない
            stopped = manager.stop()
            return f"{stopped}。{manager.start(q, o, model=m)}"

        def on_model(m: str, q: str) -> tuple[dict, int, float]:
            # 量子化はそのモデルで取得済みのものに絞り、無い量子化を選んでいたら auto に戻す
            choices = local_quant_choices(m)
            spec = autoconfig.MODELS[m]
            return gr.update(choices=choices, value=q if q in choices else "auto"), spec.steps, spec.cfg_scale

        model.input(on_model, inputs=[model, quant], outputs=[quant, steps, cfg])

        # 起動・停止は生成と別の枠で動かす（生成中でも止められるように）
        srv_start.click(do_start, inputs=[model, quant, offload], outputs=srv_msg, concurrency_id="server").then(
            lambda: server_panel(manager), outputs=panel
        )
        srv_stop.click(do_stop, outputs=srv_msg, concurrency_id="server").then(
            lambda: server_panel(manager), outputs=panel
        )
        srv_restart.click(do_restart, inputs=[model, quant, offload], outputs=srv_msg, concurrency_id="server").then(
            lambda: server_panel(manager), outputs=panel
        )
        timer = gr.Timer(2.0)
        timer.tick(lambda: server_panel(manager), outputs=panel, show_progress="hidden", concurrency_limit=None)
        demo.load(lambda: server_panel(manager), outputs=panel)
        # 画面を開き直したときに、UI の起動後に取得した量子化も選べるようにする
        demo.load(lambda m: gr.update(choices=local_quant_choices(m)), inputs=model, outputs=quant)

        if history_root is not None:
            hist_paths = gr.State([])  # 今のページの画像のパス（ギャラリーの並び）
            hist_page = gr.State(0)
            hist_pick = gr.State(None)  # 選んでいる画像のパス

            def dir_choices(current: str | None = None) -> dict:
                dirs = ob.list_output_dirs(history_root)
                choices = [(d.label, d.rel) for d in dirs]
                value = current if current in {d.rel for d in dirs} else (dirs[0].rel if dirs else None)
                return gr.update(choices=choices, value=value)

            def show_page(rel: str | None, page: int) -> tuple:
                entries = ob.list_images(history_root, rel)
                pages = max(1, -(-len(entries) // HISTORY_PAGE))
                page = min(max(0, page), pages - 1)
                shown = entries[page * HISTORY_PAGE : (page + 1) * HISTORY_PAGE]
                items = [(str(e.path), f"{e.path.name}  seed={e.record.get('seed', '?')}") for e in shown]
                head = f"{page + 1} / {pages} ページ（{len(entries)} 枚）" if entries else "画像がありません"
                return (
                    items,
                    [str(e.path) for e in shown],
                    page,
                    head,
                    "",
                    gr.update(value=[], visible=False),
                    gr.update(interactive=False),
                    None,
                )

            page_outputs = [
                hist_gallery, hist_paths, hist_page, hist_page_md, hist_info, hist_refs, hist_load, hist_pick
            ]
            hist_refresh.click(dir_choices, inputs=hist_dir, outputs=hist_dir)
            demo.load(dir_choices, outputs=hist_dir)
            hist_dir.change(lambda rel: show_page(rel, 0), inputs=hist_dir, outputs=page_outputs)
            hist_prev.click(lambda rel, pg: show_page(rel, pg - 1), inputs=[hist_dir, hist_page], outputs=page_outputs)
            hist_next.click(lambda rel, pg: show_page(rel, pg + 1), inputs=[hist_dir, hist_page], outputs=page_outputs)

            def on_hist_select(rel: str | None, paths: list[str], evt: gr.SelectData) -> tuple:
                d = ob.resolve_dir(history_root, rel)
                if d is None or not 0 <= evt.index < len(paths):
                    return "", gr.update(visible=False), gr.update(interactive=False), None
                path = Path(paths[evt.index])
                entry = next((e for e in ob.list_images(history_root, rel) if e.path == path), None)
                if entry is None:
                    return "画像が見つかりません（一覧を更新してください）", gr.update(visible=False), gr.update(interactive=False), None
                refs_ = ob.ref_paths(d, history_root, entry.record)
                return (
                    ob.describe(entry),
                    gr.update(value=[str(r) for r in refs_], visible=bool(refs_)),
                    gr.update(interactive=bool(entry.record)),
                    str(path),
                )

            hist_gallery.select(
                on_hist_select, inputs=[hist_dir, hist_paths], outputs=[hist_info, hist_refs, hist_load, hist_pick]
            ).then(lambda p: gr.update(interactive=bool(p)), inputs=hist_pick, outputs=hist_to_edit)
            hist_to_edit.click(send_to_edit, inputs=hist_pick, outputs=[edit_canvas, edit_source, tabs, hist_info])

            def load_to_form(rel: str | None, picked: str | None) -> tuple:
                """選んだ画像の条件を生成フォームへ入れ、「生成」タブに切り替える（シードはそのまま入れる）。"""
                d = ob.resolve_dir(history_root, rel)
                entry = next((e for e in ob.list_images(history_root, rel) if str(e.path) == picked), None)
                if d is None or entry is None or not entry.record:
                    return (gr.skip(),) * 12
                r = entry.record
                try:
                    w, h = parse_size(str(r.get("size", "")))
                except ValueError:
                    w, h = gr.skip(), gr.skip()
                refs_ = [str(p) for p in ob.ref_paths(d, history_root, r)][:MAX_REF_IMAGES]
                missing = len(r.get("images") or []) - len(refs_)
                msg = f"⚠️ 参考画像のうち {missing} 枚はコピーが残っていないため読み込めませんでした" if missing > 0 else ""
                return (
                    r.get("prompt", ""),
                    r.get("negative_prompt") or "",
                    CUSTOM,  # 記録したサイズを保つ（参考画像を入れても auto に切り替えない）
                    w,
                    h,
                    r.get("steps", gr.skip()),
                    r.get("cfg_scale", gr.skip()),
                    str(r["seed"]) if r.get("seed") is not None else "",
                    refs_,
                    None,
                    msg,
                    gr.Tabs(selected="generate"),
                )

            hist_load.click(
                load_to_form,
                inputs=[hist_dir, hist_pick],
                outputs=[prompt, negative, preset, width, height, steps, cfg, seed, refs, ref_index, ref_msg, tabs],
            )
    return demo


def _raise_interrupt(signum: int, frame: object) -> None:
    """SIGTERM を Ctrl-C と同じ扱いにする。"""
    raise KeyboardInterrupt


def main() -> None:
    """引数を解釈して UI を起動する。終了時は、UI から起動したサーバーも止める（``--keep-server`` を除く）。"""
    args = parse_args()
    manager = ServerManager(args.url)
    session = Session(args.url, args.timeout, args.output_dir, manager, args.quant, args.offload, args.model)
    st = manager.status()
    print(f"vLLM サーバー: {st.message}", flush=True)
    if args.start_server:
        if st.state in ("stopped", "exited"):
            print(manager.start(args.quant, args.offload, model=args.model), flush=True)
        else:
            print("--start-server: サーバーを起動できる状態ではないので、起動しませんでした", file=sys.stderr)
    print(f"保存先: {session.out_dir}", flush=True)
    for line in access_notes(args.host, args.port, args.auth is not None):
        print(line, file=sys.stderr if line.startswith("警告") else sys.stdout, flush=True)

    # SIGTERM（systemctl stop・kill）でも後片付けを通す
    signal.signal(signal.SIGTERM, _raise_interrupt)
    history_root = None if args.no_history else PROJECT_ROOT / "outputs"
    demo = build_ui(session, history_root)
    demo.queue(default_concurrency_limit=1)
    try:
        demo.launch(
            server_name=args.host,
            server_port=args.port,
            share=False,
            auth=args.auth,
            allowed_paths=[str(session.out_dir), *([str(history_root)] if history_root else [])],
        )
    except KeyboardInterrupt:
        pass
    finally:
        if args.keep_server:
            if manager.status().managed:
                print("vLLM サーバーは動かしたままにします（次に UI を起動すると引き継ぎます）", flush=True)
        elif manager.status().managed:
            print("vLLM サーバーを停止します…", flush=True)
            print(manager.stop(), flush=True)


if __name__ == "__main__":
    main()
