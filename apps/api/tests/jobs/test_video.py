"""動画（MiniMax-H3。#160）: 受付・送る値・取り消し・保存・ライブラリ。"""

import uuid

import pytest
from sqlalchemy import select

from app.db.enums import ImageKind, JobErrorKind, JobKind, JobStatus
from app.db.models import Image, ImageRef, Job
from app.files.store import inspect_video
from app.service.video_prompt import VideoPrompt
from app.service.video import extend_frames, fit_first_frame, frames_for, nearest_aspect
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
    # できた動画は、続きを作れるよう vLLM 側に残し、id を結果に持つ（#163）
    assert list(mock_vllm.state.videos) == [done.result["vllm_video_id"]]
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


# ---------------------------------------------------------------- 延長（#163）


async def make_video(client, wait_job, db, **fields) -> tuple[str, Image]:
    done = await wait_job((await post_video(client, **fields)).json()["job"]["id"], JobStatus.DONE)
    img = await db.scalar(select(Image).where(Image.job_id == done.id))
    return done.result["vllm_video_id"], img


async def post_extend(client, source_id, **fields):
    data = {"source_id": str(source_id), "prompt": "the cat keeps walking", **{k: str(v) for k, v in fields.items()}}
    return await client.post("/api/jobs/video/extend", data=data)


def test_extend_frames() -> None:
    # 新しい部分は 17 の倍数。重なり（22）を足しても 15 秒（345 フレーム）以下
    for s in range(4, 14):
        f = extend_frames(s)
        assert f % 17 == 0 and abs(f / 24 - s) <= 17 / 24 / 2 + 1e-9 and f + 22 <= 345
    assert extend_frames(5) == 119


async def test_extend_continues_from_source(client, user, worker, mock_vllm: MockVllm, settings, wait_job, db) -> None:
    video_server(settings, mock_vllm)
    src_vid, src = await make_video(client, wait_job, db, aspect="9:16", seconds=4)
    res = await post_extend(client, src.id, seconds=5, seed=9, prompt_ja="猫が歩き続ける")
    assert res.status_code == 201, res.text
    job = res.json()["job"]
    assert job["kind"] == "video" and job["source_image_id"] == str(src.id)
    p = job["params"]
    assert (p["size"], p["aspect"], p["frames"], p["extend"]) == ("480x864", "9:16", 119, True)
    done = await wait_job(job["id"], JobStatus.DONE)
    req = mock_vllm.state.paths("/v1/videos")[-1]
    extra = req["form"]["extra_params"]
    assert f'"continue_from": "{src_vid}"' in extra and '"aspect_ratio": "9:16"' in extra
    assert (req["form"]["num_frames"], req["form"]["seed"], req["images"]) == ("119", "9", [])
    assert done.result["extend_method"] == "continue"
    # 元の動画の後ろに続きをつないだ新しい動画。元の動画は残る
    img = await db.scalar(select(Image).where(Image.job_id == done.id))
    assert img.kind == ImageKind.VIDEO and img.parent_image_id == src.id and img.id != src.id
    assert (img.width, img.height, img.size) == (src.width, src.height, "480x864")
    assert img.duration == pytest.approx(src.duration + done.result["added_seconds"], abs=0.05)
    assert img.prompt_ja == "猫が歩き続ける"
    data = await client.get(f"/api/images/{img.id}/file")
    assert inspect_video(data.content).duration == img.duration
    assert (await client.get(f"/api/images/{src.id}/file")).status_code == 200
    # 続きの続きは、延長した動画の新しい部分（vLLM の id）から
    res = await post_extend(client, img.id)
    done2 = await wait_job(res.json()["job"]["id"], JobStatus.DONE)
    assert f'"continue_from": "{done.result["vllm_video_id"]}"' in mock_vllm.state.paths("/v1/videos")[-1]["form"]["extra_params"]
    img2 = await db.scalar(select(Image).where(Image.job_id == done2.id))
    assert img2.parent_image_id == img.id and img2.duration > img.duration


async def test_extend_falls_back_to_last_frame(client, user, worker, mock_vllm: MockVllm, settings, wait_job, db) -> None:
    video_server(settings, mock_vllm)
    _, src = await make_video(client, wait_job, db)
    # vLLM を起動し直した（続きの情報が消えた）
    mock_vllm.state.videos.clear()
    res = await post_extend(client, src.id, seconds=4)
    done = await wait_job(res.json()["job"]["id"], JobStatus.DONE)
    assert done.result["extend_method"] == "last_frame"
    *_, rejected, sent = mock_vllm.state.paths("/v1/videos")
    assert "continue_from" in rejected["form"]["extra_params"]
    # 最後のフレームを先頭のフレームにして、17n+5 のフレーム数で作り直す
    assert "continue_from" not in sent["form"]["extra_params"]
    assert sent["form"]["num_frames"] == str(frames_for(4))
    (first,) = sent["images"]
    assert first["field"] == "input_reference" and (first["width"], first["height"]) == (864, 480)
    img = await db.scalar(select(Image).where(Image.job_id == done.id))
    assert img.parent_image_id == src.id and img.duration > src.duration


async def test_old_videos_are_released(client, user, worker, mock_vllm: MockVllm, settings, wait_job, db, monkeypatch) -> None:
    import app.worker.queue as queue

    monkeypatch.setattr(queue, "LATENT_CACHE_CLIPS", 2)
    video_server(settings, mock_vllm)
    first_vid, first = await make_video(client, wait_job, db)
    second_vid, _ = await make_video(client, wait_job, db)
    third_vid, _ = await make_video(client, wait_job, db)
    # 新しい 2 本だけ vLLM に残し、古いものは消して印を付ける
    assert set(mock_vllm.state.videos) == {second_vid, third_vid}
    assert f"DELETE /v1/videos/{first_vid}" in [r["path"] for r in mock_vllm.state.requests]
    old_job = await db.scalar(select(Job).where(Job.id == first.job_id))
    await db.refresh(old_job)
    assert old_job.result["vllm_released"] is True
    # 消した動画の延長は、continue_from を送らずに最後のフレームから
    n = len(mock_vllm.state.paths("/v1/videos"))
    done = await wait_job((await post_extend(client, first.id)).json()["job"]["id"], JobStatus.DONE)
    sent = mock_vllm.state.paths("/v1/videos")[n:]
    assert len(sent) == 1 and "continue_from" not in sent[0]["form"]["extra_params"]
    assert done.result["extend_method"] == "last_frame"


async def test_cancel_extension_drops_vllm_video(client, user, worker, mock_vllm: MockVllm, settings, wait_job, db) -> None:
    video_server(settings, mock_vllm)
    src_vid, src = await make_video(client, wait_job, db)
    mock_vllm.state.delay = 30
    jid = (await post_extend(client, src.id)).json()["job"]["id"]
    await wait_until(lambda: len(mock_vllm.state.videos) == 2)
    assert (await client.post(f"/api/jobs/{jid}/cancel")).status_code == 200
    await wait_job(jid, JobStatus.CANCELLED)
    # 取り消した分だけ消し、元の動画は続きに使えるよう残す
    assert list(mock_vllm.state.videos) == [src_vid]


async def test_extend_validation(client, user, worker, mock_vllm: MockVllm, settings, wait_job, db) -> None:
    video_server(settings, mock_vllm)
    _, src = await make_video(client, wait_job, db)
    assert (await post_extend(client, src.id, seconds=3)).status_code == 422
    assert (await post_extend(client, src.id, seconds=14)).status_code == 422
    assert (await post_extend(client, src.id, prompt=" ")).status_code == 422
    assert (await post_extend(client, uuid.uuid4())).status_code == 404
    # 画像は延長できない
    pic = await upload(client, source_png((64, 64)))
    res = await post_extend(client, pic)
    assert res.status_code == 422 and "動画だけ" in res.text
    # つないだ全体は 300 秒まで
    src.duration = 295.0
    await db.commit()
    res = await post_extend(client, src.id, seconds=6)
    assert res.status_code == 422 and "300 秒" in res.text
    assert (await post_extend(client, src.id, seconds=5)).status_code == 201
    # 画像のモデルでは受け付けない
    write_info(settings, mock_vllm, "q8_0", "qwen")
    assert (await post_extend(client, src.id)).status_code == 409


# ---------------------------------------------------------------- 音声（#165）


def test_video_prompt_is_structured() -> None:
    p = VideoPrompt("夜の街をバイクで走る", sound="エンジンの音", music="").build()
    assert p == (
        "integrated_multimodal_description: [Shot 1] 夜の街をバイクで走る\n\n"
        "overall_soundscape: エンジンの音\n\n"
        "non_diegetic_music: N/A"
    )
    # 環境音を省けば場面に合う音、台詞は話す人と言語の印を付けて映像の説明に入れる
    p = VideoPrompt("A man waves", dialogue="こんにちは\nHello", speaker="笑顔の男性", music="静かなピアノ").build()
    assert "overall_soundscape: Natural ambient sounds that match the scene." in p
    assert "笑顔の男性 (S1) says: <d>[Japanese] こんにちは</d>" in p
    assert "笑顔の男性 (S1) says: <d>[English] Hello</d>" in p
    assert p.endswith("non_diegetic_music: 静かなピアノ")
    # 公式の形をすでに書いた文はそのまま
    raw = "integrated_multimodal_description: [Shot 1] x\n\noverall_soundscape: y\n\nnon_diegetic_music: N/A"
    assert VideoPrompt(raw, sound="z").build() == raw


async def test_video_sends_structured_prompt(client, user, worker, mock_vllm: MockVllm, settings, wait_job, db) -> None:
    video_server(settings, mock_vllm)
    res = await post_video(client, prompt="夜の街をバイクで走る", sound="バイクの走行音だけ")
    assert res.status_code == 201, res.text
    p = res.json()["job"]["params"]
    assert p["video_prompt"] == {
        "visual": "夜の街をバイクで走る", "sound": "バイクの走行音だけ", "music": "", "dialogue": "", "speaker": ""
    }
    done = await wait_job(res.json()["job"]["id"], JobStatus.DONE)
    sent = mock_vllm.state.paths("/v1/videos")[-1]["form"]["prompt"]
    assert sent.startswith("integrated_multimodal_description: [Shot 1] 夜の街をバイクで走る")
    assert "overall_soundscape: バイクの走行音だけ" in sent and sent.endswith("non_diegetic_music: N/A")
    img = await db.scalar(select(Image).where(Image.job_id == done.id))
    assert img.prompt == sent
    # 延長も同じ形
    res = await post_extend(client, img.id, prompt="さらに加速する", music="速いテンポの電子音楽")
    await wait_job(res.json()["job"]["id"], JobStatus.DONE)
    sent = mock_vllm.state.paths("/v1/videos")[-1]["form"]["prompt"]
    assert "[Shot 1] さらに加速する" in sent and sent.endswith("non_diegetic_music: 速いテンポの電子音楽")
    assert (await post_video(client, sound="x" * 2001)).status_code == 422


async def test_redo_audio(client, user, worker, mock_vllm: MockVllm, settings, wait_job, db) -> None:
    video_server(settings, mock_vllm)
    res = await post_video(client, prompt="夜の街をバイクで走る", sound="", aspect="9:16")
    done = await wait_job(res.json()["job"]["id"], JobStatus.DONE)
    src = await db.scalar(select(Image).where(Image.job_id == done.id))
    res = await client.post(
        "/api/jobs/video/audio", data={"source_id": str(src.id), "sound": "エンジン音だけ", "seed": "4"}
    )
    assert res.status_code == 201, res.text
    job = res.json()["job"]
    assert job["params"]["audio_redo"] is True and job["source_image_id"] == str(src.id)
    redo = await wait_job(job["id"], JobStatus.DONE)
    form = mock_vllm.state.paths("/v1/videos")[-1]["form"]
    # 映像は元のまま（0）、音声だけ作り直す（1）。映像の説明は元の動画のもの
    assert (form["video_noise_mask"], form["audio_noise_mask"]) == ("0.0", "1.0")
    assert form["source_video"].endswith("bytes>")
    assert form["prompt"].startswith("integrated_multimodal_description: [Shot 1] 夜の街をバイクで走る")
    assert "overall_soundscape: エンジン音だけ" in form["prompt"]
    assert (form["width"], form["height"], form["seed"]) == ("480", "864", "4")
    with __import__("av").open(__import__("io").BytesIO((await client.get(f"/api/images/{src.id}/file")).content)) as c:
        assert form["num_frames"] == str(c.streams.video[0].frames)
    img = await db.scalar(select(Image).where(Image.job_id == redo.id))
    assert img.parent_image_id == src.id and img.kind == ImageKind.VIDEO and redo.result["audio_redo"] is True
    # 15 秒を超える動画・画像は作り直せない
    src.duration = 15.0
    await db.commit()
    res = await client.post("/api/jobs/video/audio", data={"source_id": str(src.id)})
    assert res.status_code == 422 and "14.4 秒" in res.text
    pic = await upload(client, source_png((64, 64)))
    assert (await client.post("/api/jobs/video/audio", data={"source_id": pic})).status_code == 422


async def test_download_without_audio(client, user, worker, mock_vllm: MockVllm, settings, wait_job, db) -> None:
    import io

    import av

    video_server(settings, mock_vllm)
    _, src = await make_video(client, wait_job, db)
    full = await client.get(f"/api/images/{src.id}/file")
    with av.open(io.BytesIO(full.content)) as c:
        assert len(c.streams.audio) == 1
    res = await client.get(f"/api/images/{src.id}/file?audio=0&download=1")
    assert res.status_code == 200 and res.headers["content-type"] == "video/mp4"
    assert "attachment" in res.headers["content-disposition"] and "noaudio" in res.headers["content-disposition"]
    with av.open(io.BytesIO(res.content)) as c:
        assert len(c.streams.audio) == 0 and len(c.streams.video) == 1
        assert sum(1 for _ in c.decode(video=0)) == sum(1 for _ in av.open(io.BytesIO(full.content)).decode(video=0))
