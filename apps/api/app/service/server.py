"""vLLM サーバーの状態（設計 5.2 節。`scripts/serve.sh` が書く `logs/server.json` を読む）。

- `GET /health` が 200 → ready
- 200 以外の応答（起動中の 503 など）→ loading
- つながらない → `logs/server.json`（VLLM_INFO_FILE）がこのサーバーのもの（ポートが同じで
  PID が生きている）なら loading、そうでなければ stopped
- コンテナ起動では server.json が無いので、`/health` と `/v1/models` だけで判定する
  （model・quant・offload・started は null）
"""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any, Literal
from urllib.parse import urlparse

from pydantic import BaseModel

from app.worker.vllm_client import VllmClient

# scripts/autoconfig.py の MODELS と同じ既定値（scripts は import しない）
MODEL_DEFAULTS: dict[str, dict[str, Any]] = {
    "turbo": {"label": "Turbo 版", "steps": 8, "cfg_scale": 1.0},
    "uc": {"label": "UC 版", "steps": 50, "cfg_scale": 4.0},
}
DEFAULT_MODEL = "turbo"

ServerState = Literal["ready", "loading", "stopped"]


class GenerationDefaults(BaseModel):
    steps: int
    cfg_scale: float


class ServerStatus(BaseModel):
    state: ServerState
    model: str | None  # turbo / uc（server.json が無ければ null）
    model_label: str | None
    quant: str | None
    offload: str | None
    started: str | None
    # /v1/models の id（ready のときだけ）
    served_models: list[str] | None
    queue_length: int
    # 生成の既定値（モデルが分からなければ turbo の値）
    defaults: GenerationDefaults


def _pid_alive(pid: int) -> bool:
    if pid <= 0:
        return False
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:  # 別のユーザー（systemd-run など）で動いている
        return True
    return True


def read_info(path: Path, url: str) -> dict[str, Any] | None:
    """server.json を読み、`url` のポートで動いているサーバーのものなら返す。"""
    try:
        info = json.loads(path.read_text())
    except (OSError, ValueError):
        return None
    port = urlparse(url).port or 80
    if not isinstance(info, dict) or info.get("port") != port:
        return None
    try:
        pid = int(info.get("pid", 0))
    except (TypeError, ValueError):
        return None
    if not _pid_alive(pid):
        return None
    return info


def model_defaults(model: str | None) -> GenerationDefaults:
    d = MODEL_DEFAULTS.get(model or "", MODEL_DEFAULTS[DEFAULT_MODEL])
    return GenerationDefaults(steps=d["steps"], cfg_scale=d["cfg_scale"])


def current_model(info_file: Path, url: str) -> str | None:
    info = read_info(info_file, url)
    model = info.get("model") if info else None
    return model if model in MODEL_DEFAULTS else None


async def server_status(
    client: VllmClient, info_file: Path, url: str, *, queue_length: int
) -> ServerStatus:
    health = await client.health()
    info = read_info(info_file, url)
    if health == 200:
        state: ServerState = "ready"
    elif health is not None or info is not None:
        state = "loading"
    else:
        state = "stopped"
    served = await client.models() if state == "ready" else None
    model = info.get("model") if info else None
    known = model if model in MODEL_DEFAULTS else None
    return ServerStatus(
        state=state,
        model=model,
        model_label=MODEL_DEFAULTS[known]["label"] if known else None,
        quant=info.get("quant") if info else None,
        offload=info.get("offload") if info else None,
        started=info.get("started") if info else None,
        served_models=served,
        queue_length=queue_length,
        defaults=model_defaults(known),
    )
