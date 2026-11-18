"""モデル種別（#92）: MiniMax-H3-Image が動いているときの状態・受付・送る値・記録。"""

import json
import os
import uuid

from sqlalchemy import select

from app.db.enums import JobKind, JobStatus
from app.db.models import Image, Job
from app.service.edit import H3_EDIT_PREFIX
from app.worker.queue import JobWorker
from app.worker.vllm_client import VllmError
from tests.jobs.test_edit import post_edit, source_png, upload
from tests.jobs.test_generate import post_generate
from tests.mock_vllm import MockVllm


def write_info(
    settings, mock_vllm: MockVllm, model: str, model_type: str | None, **extra
) -> None:
    info = {
        "pid": os.getpid(),
        "port": mock_vllm.port,
        "model": model,
        "quant": "Q4_K_M",
        "offload": "te-layer",
    }
    if model_type is not None:
        info["model_type"] = model_type
    info.update(extra)
    settings.VLLM_INFO_FILE.write_text(json.dumps(info))


async def test_status_minimax(client, user, mock_vllm: MockVllm, settings) -> None:
    write_info(settings, mock_vllm, "h3", "minimax")
    st = (await client.get("/api/server/status")).json()
    assert (st["model_type"], st["model"], st["model_label"]) == (
        "minimax",
        "h3",
        "MiniMax-H3-Image",
    )
    assert st["defaults"] == {"steps": 6, "cfg_scale": 1.0}
    caps = st["capabilities"]
    assert caps["served_model"] == "MiniMaxAI/MiniMax-H3-Image"
    assert caps["text_generation"] is False and caps["negative_prompt"] is False
    assert caps["adjustable_sampling"] is False and caps["ref_style"] == "picture"


async def test_status_qwen_and_old_server_json(client, user, mock_vllm: MockVllm, settings) -> None:
    # server.json が無ければ、/v1/models のモデル名から決める（コンテナ起動。#141）
    st = (await client.get("/api/server/status")).json()
    assert st["model_type"] == "qwen" and st["model"] is None
    assert st["capabilities"]["model_type"] == "qwen"
    assert st["capabilities"]["text_generation"] is True
    # model_type の無い古い server.json は、版から決める
    write_info(settings, mock_vllm, "uc", None)
    st = (await client.get("/api/server/status")).json()
    assert st["model_type"] == "qwen" and st["capabilities"]["ref_style"] == "ordinal"


async def test_generate_minimax_request(
    client, user, worker, mock_vllm: MockVllm, settings, wait_job, db
) -> None:
    write_info(settings, mock_vllm, "h3", "minimax")
    res = await post_generate(client, seed=7, size="1024x1024")
    assert res.status_code == 201, res.text
    params = res.json()["job"]["params"]
    assert (params["steps"], params["cfg_scale"], params["model"], params["model_type"]) == (
        6,
        1.0,
        "h3",
        "minimax",
    )
    job = await wait_job(res.json()["job"]["id"], JobStatus.DONE)
    (req,) = mock_vllm.state.paths("/v1/images/generations")
    body = req["json"]
    assert body["model"] == "MiniMaxAI/MiniMax-H3-Image"
    assert body["num_inference_steps"] == 6
    # CFG は蒸留済みなので送らない
    assert "true_cfg_scale" not in body and "negative_prompt" not in body
    img = await db.scalar(select(Image).where(Image.job_id == job.id))
    assert (img.model, img.model_type) == ("h3", "minimax")
    out = (await client.get(f"/api/images/{img.id}")).json()
    assert (out["model"], out["model_label"]) == ("h3", "MiniMax-H3-Image")


async def test_generate_minimax_rejects_qwen_options(
    client, user, mock_vllm: MockVllm, settings
) -> None:
    write_info(settings, mock_vllm, "h3", "minimax")
    res = await post_generate(client, negative_prompt="blurry")
    assert res.status_code == 422 and "ネガティブプロンプト" in res.text
    res = await post_generate(client, steps=8)
    assert res.status_code == 422 and "6 で固定" in res.text
    res = await post_generate(client, cfg_scale=4.0)
    assert res.status_code == 422 and "CFG" in res.text
    # 既定値と同じ値なら受け付ける
    assert (await post_generate(client, steps=6, cfg_scale=1.0)).status_code == 201


async def test_qwen_records_model(
    client, user, worker, mock_vllm: MockVllm, settings, wait_job, db
) -> None:
    write_info(settings, mock_vllm, "turbo", "qwen")
    res = await post_generate(client, negative_prompt="blurry", steps=8, cfg_scale=1.0)
    assert res.status_code == 201, res.text
    job = await wait_job(res.json()["job"]["id"], JobStatus.DONE)
    (req,) = mock_vllm.state.paths("/v1/images/generations")
    assert req["json"]["model"] == "Qwen/Qwen-Image-2.1"
    assert req["json"]["true_cfg_scale"] == 1.0 and req["json"]["negative_prompt"] == "blurry"
    img = await db.scalar(select(Image).where(Image.job_id == job.id))
    out = (await client.get(f"/api/images/{img.id}")).json()
    assert (out["model_type"], out["model_label"]) == ("qwen", "Qwen-Image-2.1（Turbo 版）")


async def test_edit_minimax_prompt(
    client, user, worker, mock_vllm: MockVllm, settings, wait_job
) -> None:
    write_info(settings, mock_vllm, "h3", "minimax")
    source_id = await upload(client, source_png())
    res = await post_edit(client, source_id, instruction="Make it snowy.")
    assert res.status_code == 201, res.text
    assert res.json()["job"]["params"]["prompt"] == H3_EDIT_PREFIX + "Make it snowy."
    await wait_job(res.json()["job"]["id"], JobStatus.DONE)
    (req,) = mock_vllm.state.paths("/v1/images/edits")
    assert req["form"]["prompt"] == "Edit <Picture 1>. Make it snowy."
    assert req["form"]["model"] == "MiniMaxAI/MiniMax-H3-Image"
    assert "true_cfg_scale" not in req["form"]


async def test_text_features_unavailable_on_minimax(
    client, user, mock_vllm: MockVllm, settings
) -> None:
    write_info(settings, mock_vllm, "h3", "minimax")
    res = await client.post("/api/jobs/translate", json={"text": "りんご", "target": "en"})
    assert res.status_code == 409 and res.json()["error"]["kind"] == "unsupported_by_model"
    source_id = await upload(client, source_png())
    res = await client.post("/api/jobs/describe", data={"image_ids[]": source_id})
    assert res.status_code == 409 and res.json()["error"]["kind"] == "unsupported_by_model"
    assert "TE の残層" in res.json()["error"]["message"]


async def test_text_features_on_minimax_with_tail(
    client, user, worker, mock_vllm: MockVllm, settings, wait_job
) -> None:
    """TE の残層を読んだ H3（server.json の text_generation が true）では、説明文・翻訳を受け付ける（#153）。"""
    write_info(settings, mock_vllm, "h3", "minimax", text_generation=True)
    st = (await client.get("/api/server/status")).json()
    assert st["capabilities"]["text_generation"] is True
    res = await client.post("/api/jobs/translate", json={"text": "りんご", "target": "en"})
    assert res.status_code == 201, res.text
    await wait_job(res.json()["job"]["id"], JobStatus.DONE)
    # サーバーが text_generation: false を知らせれば、Qwen でも説明文・翻訳を出さない
    write_info(settings, mock_vllm, "turbo", "qwen", text_generation=False)
    st = (await client.get("/api/server/status")).json()
    assert st["capabilities"]["text_generation"] is False


async def test_model_changed_after_accept(settings, mock_vllm: MockVllm, database) -> None:
    """受け付けた後にサーバーのモデル種別が替わったら、送らずに失敗にする。"""
    write_info(settings, mock_vllm, "h3", "minimax")
    worker = JobWorker(database, settings, events=None)  # type: ignore[arg-type]
    job = Job(
        id=uuid.uuid4(), kind=JobKind.GENERATE, params={"model": "turbo", "model_type": "qwen"}
    )
    try:
        await worker._job_capabilities(job)
    except VllmError as e:
        assert "MiniMax-H3-Image に替わりました" in e.message
    else:
        raise AssertionError("VllmError にならなかった")
    job.params = {"model": "h3", "model_type": "minimax"}
    assert (await worker._job_capabilities(job)).served_model == "MiniMaxAI/MiniMax-H3-Image"


async def test_retry_across_model_types(client, user, mock_vllm: MockVllm, settings, db) -> None:
    write_info(settings, mock_vllm, "turbo", "qwen")
    res = await post_generate(client)
    job_id = res.json()["job"]["id"]
    assert (await client.post(f"/api/jobs/{job_id}/cancel")).status_code == 200
    write_info(settings, mock_vllm, "h3", "minimax")
    res = await client.post(f"/api/jobs/{job_id}/retry")
    assert res.status_code == 409 and res.json()["error"]["kind"] == "model_changed"
