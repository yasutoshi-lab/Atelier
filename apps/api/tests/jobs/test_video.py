"""動画（MiniMax-H3。#160）: 受付・送る値・取り消し・保存・ライブラリ。"""

import uuid

from sqlalchemy import select

from app.db.enums import ImageKind, JobErrorKind, JobKind, JobStatus
from app.db.models import Image, ImageRef
from app.service.video import fit_first_frame, frames_for, nearest_aspect
from tests.jobs.conftest import wait_until
from tests.jobs.test_edit import source_png, upload
from tests.jobs.test_generate import post_generate
from tests.jobs.test_model_type import write_info
from tests.mock_vllm import MockVllm


async def post_video(client, files=None, **fields):
    data = {"prompt": "a cat walks on the beach", **{k: str(v) for k, v in fields.items() if v is not None}}
    return await client.post("/api/jobs/video", data=data, files=files)


def video_server(settings, mock_vllm: MockVllm) -> None:
    write_info(settings, mock_vllm, "h3v", "minimax-video", offload="full-layer", output="video")


def test_frames_and_aspects() -> None:
    # 17n+5 に揃い、4〜15 秒（vLLM-Omni の制限）に収まる
    assert frames_for(4) == 107 and frames_for(5) == 124
    assert frames_for(15) == 345 and frames_for(1) == 107
    for s in range(4, 16):
        f = frames_for(s)
        assert (f - 5) % 17 == 0 and 4 <= f / 24 <= 15
    assert nearest_aspect(1920, 1080) == "16:9"
    assert nearest_aspect(1000, 1000) == "1:1"
    assert nearest_aspect(600, 1000) == "9:16"


def test_fit_first_frame_crops_center() -> None:
    from PIL import Image as PILImage
    import io

    out = PILImage.open(io.BytesIO(fit_first_frame(source_png((300, 100)), (64, 64))))
    assert out.size == (64, 64)


async def test_status_video(client, user, mock_vllm: MockVllm, settings) -> None:
    video_server(settings, mock_vllm)
    st = (await client.get("/api/server/status")).json()
    assert (st["model_type"], st["model"]) == ("minimax-video", "h3v")
    assert st["defaults"] == {"steps": 20, "cfg_scale": 1.0}
    caps = st["capabilities"]
    assert caps["output"] == "video" and caps["served_model"] == "MiniMaxAI/MiniMax-H3"
    assert caps["text_generation"] is False


async def test_status_video_from_served_model(client, user, mock_vllm: MockVllm) -> None:
    # server.json もプラグインの応答も無ければ、モデル名から（MiniMax-H3-Image と取り違えない）
    mock_vllm.state.model_id = "MiniMaxAI/MiniMax-H3"
    st = (await client.get("/api/server/status")).json()
    assert (st["model_type"], st["model"]) == ("minimax-video", "h3v")


async def test_text_to_video(client, user, worker, mock_vllm: MockVllm, settings, wait_job, db) -> None:
    video_server(settings, mock_vllm)
    res = await post_video(client, seconds=5, aspect="9:16", seed=3, prompt_ja="猫が浜辺を歩く")
    assert res.status_code == 201, res.text
    job = res.json()["job"]
    assert job["kind"] == "video"
    p = job["params"]
    assert (p["size"], p["frames"], p["steps"], p["model_type"]) == ("480x864", 124, 20, "minimax-video")
    done = await wait_job(job["id"], JobStatus.DONE)
    (req,) = mock_vllm.state.paths("/v1/videos")
    form = req["form"]
    assert form["model"] == "MiniMaxAI/MiniMax-H3"
    assert (form["width"], form["height"], form["num_frames"], form["fps"]) == ("480", "864", "124", "24")
    assert (form["num_inference_steps"], form["seed"]) == ("20", "3")
    assert '"aspect_ratio": "9:16"' in form["extra_params"] and req["images"] == []
    # vLLM 側に残った分は消す
    assert mock_vllm.state.videos == {}
    img = await db.scalar(select(Image).where(Image.job_id == done.id))
    assert img.kind == ImageKind.VIDEO and img.format == "mp4" and img.duration and img.duration > 0
    assert (img.prompt_ja, img.model, img.model_type) == ("猫が浜辺を歩く", "h3v", "minimax-video")
    assert done.result["image_ids"] == [str(img.id)]
    # 実体（mp4）と縮小版（先頭のフレーム）
    f = await client.get(f"/api/images/{img.id}/file")
    assert f.status_code == 200 and f.headers["content-type"] == "video/mp4"
    assert f.headers.get("accept-ranges") == "bytes"
    t = await client.get(f"/api/images/{img.id}/thumb")
    assert t.status_code == 200 and t.headers["content-type"].startswith("image/")
    # ライブラリの一覧に出る
    items = (await client.get("/api/images")).json()["items"]
    assert [(i["id"], i["kind"]) for i in items] == [(str(img.id), "video")]
    assert items[0]["duration"] == img.duration


async def test_first_frame_video(client, user, worker, mock_vllm: MockVllm, settings, wait_job, db) -> None:
    video_server(settings, mock_vllm)
    src = await upload(client, source_png((300, 200)))
    res = await post_video(client, first_frame_id=src)
    assert res.status_code == 201, res.text
    # 向きは画像に近いもの（3:2 → 4:3）
    assert res.json()["job"]["params"]["aspect"] == "4:3"
    done = await wait_job(res.json()["job"]["id"], JobStatus.DONE)
    (req,) = mock_vllm.state.paths("/v1/videos")
    (sent,) = req["images"]
    assert sent["field"] == "input_reference" and (sent["width"], sent["height"]) == (736, 544)
    assert "aspect_ratio" not in req["form"]["extra_params"]
    img = await db.scalar(select(Image).where(Image.job_id == done.id))
    ref = await db.scalar(select(ImageRef).where(ImageRef.image_id == img.id))
    assert str(ref.ref_image_id) == src


async def test_cancel_running_video(client, user, worker, mock_vllm: MockVllm, settings, wait_job) -> None:
    video_server(settings, mock_vllm)
    mock_vllm.state.delay = 30
    res = await post_video(client)
    jid = res.json()["job"]["id"]
    await wait_until(lambda: bool(mock_vllm.state.videos))
    assert (await client.post(f"/api/jobs/{jid}/cancel")).status_code == 200
    await wait_job(jid, JobStatus.CANCELLED)
    # vLLM 側も止める
    assert any(r["path"].startswith("DELETE /v1/videos/") for r in mock_vllm.state.requests)
    assert mock_vllm.state.videos == {}


async def test_video_failure_is_classified(client, user, worker, mock_vllm: MockVllm, settings, wait_job) -> None:
    video_server(settings, mock_vllm)
    mock_vllm.state.fail = 507
    res = await post_video(client)
    job = await wait_job(res.json()["job"]["id"], JobStatus.FAILED)
    assert job.error_kind == JobErrorKind.VRAM


async def test_video_and_image_need_matching_model(client, user, mock_vllm: MockVllm, settings) -> None:
    # 画像のモデルでは動画を受け付けない
    res = await post_video(client)
    assert res.status_code == 409 and res.json()["error"]["kind"] == "unsupported_by_model"
    # 動画のモデルでは、画像の生成・説明文を受け付けない
    video_server(settings, mock_vllm)
    assert (await post_generate(client)).status_code == 409
    res = await client.post("/api/jobs/translate", json={"text": "猫", "target": "en"})
    assert res.status_code == 409


async def test_video_input_validation(client, user, mock_vllm: MockVllm, settings) -> None:
    video_server(settings, mock_vllm)
    assert (await post_video(client, seconds=3)).status_code == 422
    assert (await post_video(client, seconds=16)).status_code == 422
    assert (await post_video(client, aspect="2:1")).status_code == 422
    assert (await post_video(client, resolution="1080p")).status_code == 422
    assert (await post_video(client, prompt=" ")).status_code == 422
    assert (await post_video(client, first_frame_id=str(uuid.uuid4()))).status_code == 404
    res = await post_video(client, resolution="768p", aspect="16:9")
    assert res.status_code == 201 and res.json()["job"]["params"]["size"] == "1344x768"


async def test_video_is_not_a_reference(client, user, worker, mock_vllm: MockVllm, settings, wait_job, db) -> None:
    video_server(settings, mock_vllm)
    done = await wait_job((await post_video(client)).json()["job"]["id"], JobStatus.DONE)
    vid = str(await db.scalar(select(Image.id).where(Image.job_id == done.id)))
    assert (await post_video(client, first_frame_id=vid)).status_code == 422
    assert (await client.post("/api/jobs/video", data={"prompt": "x", "first_frame_id": vid})).status_code == 422
    assert JobKind.VIDEO.value == "video"
