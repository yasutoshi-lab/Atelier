"""GET /api/server/status の ready / loading / stopped。"""

import json
import os

from app.main import create_app
from tests.mock_vllm import MockVllm


async def test_ready_without_server_json(client, user, mock_vllm: MockVllm) -> None:
    res = await client.get("/api/server/status")
    assert res.status_code == 200
    st = res.json()
    assert st["state"] == "ready"
    assert st["served_models"] == ["Qwen/Qwen-Image-2.1"]
    assert st["model"] is None and st["quant"] is None
    assert st["defaults"] == {"steps": 8, "cfg_scale": 1.0}
    assert st["queue_length"] == 0


async def test_ready_with_server_json(client, user, mock_vllm: MockVllm, settings) -> None:
    settings.VLLM_INFO_FILE.write_text(
        json.dumps(
            {
                "pid": os.getpid(),
                "port": mock_vllm.port,
                "model": "uc",
                "quant": "Q5_K_M",
                "offload": "full-layer",
                "started": "2026-11-09 10:00:00",
            }
        )
    )
    await client.post("/api/jobs/generate", data={"prompt": "p"})
    st = (await client.get("/api/server/status")).json()
    assert st["state"] == "ready"
    assert (st["model"], st["model_label"], st["quant"], st["offload"]) == (
        "uc",
        "UC 版",
        "Q5_K_M",
        "full-layer",
    )
    assert st["started"] == "2026-11-09 10:00:00"
    assert st["defaults"] == {"steps": 50, "cfg_scale": 4.0}
    assert st["queue_length"] == 1
    # 生成の既定値も UC 版のもの
    jobs = (await client.get("/api/jobs")).json()["items"]
    assert jobs[0]["params"]["steps"] == 50 and jobs[0]["params"]["cfg_scale"] == 4.0


async def test_loading_when_health_not_ok(client, user, mock_vllm: MockVllm) -> None:
    mock_vllm.state.health_status = 503
    st = (await client.get("/api/server/status")).json()
    assert st["state"] == "loading" and st["served_models"] is None


async def test_stopped_and_loading_by_server_json(
    user, client, settings, database, tmp_path
) -> None:
    import httpx

    from app.core.security import SESSION_COOKIE

    closed = "http://127.0.0.1:9"
    info = tmp_path / "info.json"

    async def status(**changes) -> dict:
        app = create_app(settings.model_copy(update=changes))
        app.state.db = database
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app), base_url="http://test"
        ) as c:
            c.cookies.set(SESSION_COOKIE, client.cookies[SESSION_COOKIE])
            return (await c.get("/api/server/status")).json()

    st = await status(VLLM_URL=closed, VLLM_INFO_FILE=info)
    assert st["state"] == "stopped"

    # server.json があり、ポートが同じで PID が生きていれば「読み込み中」
    info.write_text(json.dumps({"pid": os.getpid(), "port": 9, "model": "turbo"}))
    st = await status(VLLM_URL=closed, VLLM_INFO_FILE=info)
    assert st["state"] == "loading" and st["model"] == "turbo"

    # ポートが違う server.json は別のサーバーのもの
    info.write_text(json.dumps({"pid": os.getpid(), "port": 8091, "model": "turbo"}))
    st = await status(VLLM_URL=closed, VLLM_INFO_FILE=info)
    assert st["state"] == "stopped" and st["model"] is None
