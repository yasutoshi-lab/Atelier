"""起動の構成（``scripts/serve.sh`` が書く ``logs/server.json``）を返す API（``GET /v1/atelier/server``。#141）。

アプリ（Web・API）を vLLM とは別の端末で動かすと、アプリの端末からは ``logs/server.json`` が読めない。
そこで vLLM のサーバー自身が、その中身（モデル種別・版・量子化・オフロード方式・起動の日時など）を返す。

ファイルの場所は環境変数 ``ATELIER_SERVER_INFO``（``serve.sh`` が渡す）。無い・読めないときは 404 を返す
（アプリは ``/v1/models`` のモデル名からモデル種別だけを決める）。返すのは ``server.json`` の決まった項目だけ。
"""

from __future__ import annotations

import json
import logging
import os
import sys

logger = logging.getLogger(__name__)

ROUTE = "/v1/atelier/server"
ENV_INFO = "ATELIER_SERVER_INFO"
# 返す項目（server.json の中身。パスなど端末の中の情報は返さない）
FIELDS = ("pid", "port", "model_type", "model", "quant", "offload", "te_quant", "mode", "gpu", "text_generation", "started")


def read_server_info(path: str | None = None) -> dict | None:
    """``server.json`` を読んで、返す項目だけにする。無い・読めない・形が違うときは None。"""
    path = path if path is not None else os.environ.get(ENV_INFO, "").strip()
    if not path:
        return None
    try:
        with open(path, encoding="utf-8") as f:
            info = json.load(f)
    except (OSError, ValueError):
        return None
    if not isinstance(info, dict):
        return None
    return {k: info[k] for k in FIELDS if k in info}


def _patch_api_router() -> None:
    """OpenAI 互換サーバーのルーターに ``GET /v1/atelier/server`` を足す（冪等。API サーバーのプロセスだけ）。"""
    mod = sys.modules.get("vllm_omni.entrypoints.openai.api_server")
    if mod is None or any(getattr(r, "path", None) == ROUTE for r in mod.router.routes):
        return
    from fastapi.responses import JSONResponse

    async def atelier_server():
        info = read_server_info()
        if info is None:
            return JSONResponse({"error": {"message": "server.json がありません", "type": "not_found"}}, status_code=404)
        return JSONResponse(info)

    mod.router.add_api_route(ROUTE, atelier_server, methods=["GET"], name="atelier_server_info")
    logger.info("qwen21_gguf_patch: added GET %s", ROUTE)


def register() -> None:
    _patch_api_router()
