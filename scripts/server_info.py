"""起動中の vLLM サーバーの状態と構成を読む（Web UI の状態表示用）。

サーバーの起動・停止は ``./setup.sh`` か ``scripts/serve.sh`` で行い、Web UI は行わない。
``serve.sh`` は起動時に ``logs/server.json`` へ構成（モデル・量子化・オフロード方式・PID・ポート）を書くので、
それと ``/health`` の応答から、受付中・読み込み中・停止中を判断する。

Reads the running server's state and configuration for the web UI.
"""

from __future__ import annotations

import json
import os
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import urlparse

import autoconfig
from imagegen import PROJECT_ROOT, server_problem

INFO_FILE = PROJECT_ROOT / "logs" / "server.json"
START_HINT = "`./setup.sh`（取得済みなら `scripts/serve.sh`）でサーバーを起動してください"
ICONS = {"ready": "🟢", "loading": "🟡", "stopped": "🔴"}


@dataclass
class ServerState:
    """サーバーの状態。

    Attributes:
        state: ``ready``（受付中）/ ``loading``（プロセスはあるが、まだ受け付けない）/ ``stopped``（つながらない）。
        info: ``logs/server.json`` の中身（このサーバーのものと確かめられたときだけ）。
        problem: つながらないときの理由。
    """

    state: str
    info: dict | None
    problem: str | None


def _pid_alive(pid: int) -> bool:
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:  # 別のユーザー（systemd-run など）で動いている
        return True
    return True


def read_info(url: str, path: Path = INFO_FILE) -> dict | None:
    """``logs/server.json`` を読み、``url`` のポートで動いているサーバーのものなら返す。

    Args:
        url: サーバーの URL。
        path: 構成を書いたファイル。

    Returns:
        dict | None: 構成。ファイルが無い、壊れている、ポートが違う、プロセスが終わっていれば None。
    """
    try:
        info = json.loads(path.read_text())
    except (OSError, ValueError):
        return None
    port = urlparse(url).port or 80
    if not isinstance(info, dict) or info.get("port") != port or not _pid_alive(int(info.get("pid", 0))):
        return None
    return info


def get_state(url: str) -> ServerState:
    """サーバーの状態を調べる。

    Args:
        url: サーバーの URL。

    Returns:
        ServerState: 状態と構成。
    """
    problem = server_problem(url, timeout=2)
    info = read_info(url)
    if problem is None:
        return ServerState("ready", info, None)
    return ServerState("loading" if info else "stopped", info, problem)


def describe_config(info: dict | None) -> str:
    """構成を 1 行にする（例: Turbo 版・Q5_K_M・full-layer）。"""
    if not info:
        return ""
    model = autoconfig.MODELS.get(info.get("model", ""))
    label = model.label if model else info.get("model", "?")
    return f"{label}・{info.get('quant', '?')}・{info.get('offload', '?')}"


def status_markdown(url: str) -> str:
    """画面上部に出す、サーバーの状態の Markdown。"""
    st = get_state(url)
    conf = describe_config(st.info)
    head = f"{ICONS[st.state]} **vLLM サーバー**: "
    if st.state == "ready":
        head += "受付中" + (f"（{conf}）" if conf else "（構成は不明。`scripts/serve.sh` 以外で起動したサーバー）")
    elif st.state == "loading":
        head += f"読み込み中（{conf}）。🟢 になるまで 1 分ほど待ってください"
    else:
        head += f"停止中。{START_HINT}"
    return f"{head}　`{url}`"


def model_key(url: str) -> str | None:
    """動いているサーバーのモデル（``autoconfig.MODELS`` の名前）。分からなければ None。"""
    info = read_info(url)
    key = info.get("model") if info else None
    return key if key in autoconfig.MODELS else None
