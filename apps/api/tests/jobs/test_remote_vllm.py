"""vLLM を別の端末で動かすとき（#141）。

この端末に server.json が無くても、つなぎ先から動いているモデルを読む。
"""

import json
import os

from app.db.enums import JobStatus
from tests.jobs.test_generate import post_generate
from tests.mock_vllm import MockVllm

H3_INFO = {
    "pid": 99999999,  # 別の端末の PID（この端末では確かめない）
    "port": 8091,  # 別の端末のポート（SSH で別のポートに転送していてもよい）
    "model_type": "minimax",
    "model": "h3",
    "quant": "Q8_0",
    "offload": "te-layer",
    "started": "2026-11-17 10:00:00",
}


async def test_status_from_remote_server_info(client, user, mock_vllm: MockVllm) -> None:
    mock_vllm.state.server_info = H3_INFO
    mock_vllm.state.model_id = "MiniMaxAI/MiniMax-H3-Image"
    st = (await client.get("/api/server/status")).json()
    assert (st["model_type"], st["model"], st["quant"], st["offload"]) == (
        "minimax",
        "h3",
        "Q8_0",
        "te-layer",
    )
    assert st["started"] == "2026-11-17 10:00:00"
    assert st["defaults"] == {"steps": 6, "cfg_scale": 1.0}
    assert st["capabilities"]["text_generation"] is False


async def test_model_type_from_models_without_plugin_route(
    client, user, mock_vllm: MockVllm
) -> None:
    """プラグインのエンドポイントが無い（古いプラグイン）ときは、/v1/models のモデル名で決める。"""
    mock_vllm.state.model_id = "MiniMaxAI/MiniMax-H3-Image"
    st = (await client.get("/api/server/status")).json()
    assert (st["model_type"], st["model"], st["quant"]) == ("minimax", "h3", None)
    assert st["defaults"] == {"steps": 6, "cfg_scale": 1.0}


async def test_generate_against_remote_h3(
    client, user, worker, mock_vllm: MockVllm, wait_job
) -> None:
    mock_vllm.state.server_info = H3_INFO
    res = await post_generate(client)
    assert res.status_code == 201, res.text
    assert res.json()["job"]["params"]["model_type"] == "minimax"
    await wait_job(res.json()["job"]["id"], JobStatus.DONE)
    (req,) = mock_vllm.state.paths("/v1/images/generations")
    assert req["json"]["model"] == "MiniMaxAI/MiniMax-H3-Image"
    assert "true_cfg_scale" not in req["json"]
    # 説明文・翻訳は断る
    res = await client.post("/api/jobs/translate", json={"text": "りんご", "target": "en"})
    assert res.status_code == 409


async def test_local_server_json_wins(client, user, mock_vllm: MockVllm, settings) -> None:
    """この端末の server.json がつなぎ先のもの（ポートが同じで PID が生きている）なら優先する。"""
    mock_vllm.state.server_info = H3_INFO
    settings.VLLM_INFO_FILE.write_text(
        json.dumps(
            {"pid": os.getpid(), "port": mock_vllm.port, "model_type": "qwen", "model": "uc"}
        )
    )
    st = (await client.get("/api/server/status")).json()
    assert (st["model_type"], st["model"]) == ("qwen", "uc")
