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
    "turbo": {"label": "Turbo 版", "steps": 8, "cfg_scale": 1.0, "model_type": "qwen"},
    "uc": {"label": "UC 版", "steps": 50, "cfg_scale": 4.0, "model_type": "qwen"},
    "h3": {"label": "MiniMax-H3-Image", "steps": 6, "cfg_scale": 1.0, "model_type": "minimax"},
}
DEFAULT_MODEL = "turbo"

ModelType = Literal["qwen", "minimax"]
DEFAULT_MODEL_TYPE: ModelType = "qwen"


class ModelCapabilities(BaseModel):
    """モデル種別ごとにできること（#92。scripts/autoconfig.py の MODEL_TYPES と合わせる）。"""

    model_type: ModelType
    # 表示名（モデル種別の名前）と、vLLM に渡すモデル名（serve.sh の --served-model-name）
    name: str
    served_model: str
    # 説明文・翻訳（text encoder に文章を作らせる）。H3 の text encoder は文章を作れない
    text_generation: bool
    negative_prompt: bool
    # ステップ数・CFG を変えられるか。H3 は 6 ステップ・CFG なしで固定（PDD・CFG の蒸留）
    adjustable_sampling: bool
    # プロンプトで参考画像を指す書き方。ordinal: the first image、picture: <Picture 1>
    ref_style: Literal["ordinal", "picture"]
    # モデルのライセンス（画面の表示用）
    license_name: str
    license_url: str


MODEL_TYPE_CAPS: dict[str, ModelCapabilities] = {
    "qwen": ModelCapabilities(
        model_type="qwen",
        name="Qwen-Image-2.1",
        served_model="Qwen/Qwen-Image-2.1",
        text_generation=True,
        negative_prompt=True,
        adjustable_sampling=True,
        ref_style="ordinal",
        license_name="Qwen Research License",
        license_url="https://huggingface.co/Qwen/Qwen-Image-2.1-Turbo/blob/main/LICENSE",
    ),
    "minimax": ModelCapabilities(
        model_type="minimax",
        name="MiniMax-H3-Image",
        served_model="MiniMaxAI/MiniMax-H3-Image",
        text_generation=False,
        negative_prompt=False,
        adjustable_sampling=False,
        ref_style="picture",
        license_name="MiniMax-H3-Image Community License",
        license_url="https://huggingface.co/MiniMaxAI/MiniMax-H3-Image/blob/main/LICENSE",
    ),
}

ServerState = Literal["ready", "loading", "stopped"]


class GenerationDefaults(BaseModel):
    steps: int
    cfg_scale: float


class ServerStatus(BaseModel):
    state: ServerState
    # qwen / minimax（server.json が無ければ null。できることは capabilities）
    model_type: ModelType | None
    model: str | None  # turbo / uc / h3（server.json が無ければ null）
    model_label: str | None
    quant: str | None
    offload: str | None
    started: str | None
    # /v1/models の id（ready のときだけ）
    served_models: list[str] | None
    queue_length: int
    # 生成の既定値（モデルが分からなければ turbo の値）
    defaults: GenerationDefaults
    # モデル種別ごとにできること（モデルが分からなければ qwen）
    capabilities: ModelCapabilities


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


def model_type_of(info: dict[str, Any] | None) -> ModelType | None:
    """server.json のモデル種別。古い server.json（model_type が無い）は版から決める。"""
    if not info:
        return None
    t = info.get("model_type")
    if t in MODEL_TYPE_CAPS:
        return t  # type: ignore[return-value]
    model = info.get("model")
    return MODEL_DEFAULTS[model]["model_type"] if model in MODEL_DEFAULTS else None


def capabilities(model_type: str | None) -> ModelCapabilities:
    return MODEL_TYPE_CAPS.get(model_type or "", MODEL_TYPE_CAPS[DEFAULT_MODEL_TYPE])


def model_display(model: str | None, model_type: str | None) -> str | None:
    """画面に出すモデルの名前（「Qwen-Image-2.1（Turbo 版）」「MiniMax-H3-Image」など）。

    分からなければ None。
    """
    if model_type not in MODEL_TYPE_CAPS:
        return None
    name = MODEL_TYPE_CAPS[model_type].name
    label = MODEL_DEFAULTS.get(model or "", {}).get("label")
    return f"{name}（{label}）" if label and label != name else name


def current_model_type(info_file: Path, url: str) -> ModelType | None:
    return model_type_of(read_info(info_file, url))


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
    model_type = model_type_of(info)
    return ServerStatus(
        state=state,
        model_type=model_type,
        model=model,
        model_label=MODEL_DEFAULTS[known]["label"] if known else None,
        quant=info.get("quant") if info else None,
        offload=info.get("offload") if info else None,
        started=info.get("started") if info else None,
        served_models=served,
        queue_length=queue_length,
        defaults=model_defaults(known),
        capabilities=capabilities(model_type),
    )
