"""生成のジョブ: 受付・1 枚ずつの実行・保存・取り消し・失敗・再起動（Phase 3 手順 6）。"""

import asyncio
import hashlib
import uuid

import httpx
import pytest
from sqlalchemy import select

from app.db.enums import ImageKind, JobErrorKind, JobKind, JobStatus
from app.db.models import Image, ImageRef, Job
from app.worker.queue import JobWorker
from tests.jobs.conftest import png_bytes, wait_until
from tests.mock_vllm import MockVllm, make_png


async def post_generate(client: httpx.AsyncClient, files=None, **fields) -> httpx.Response:
    data = {"prompt": "a red apple", **{k: str(v) for k, v in fields.items() if v is not None}}
    return await client.post("/api/jobs/generate", data=data, files=files)


async def test_two_images_progress_one_by_one(
    app, client, user, worker, mock_vllm: MockVllm, wait_job, db, settings
) -> None:
    mock_vllm.state.delay = 0.15
    sub = app.state.events.subscribe(user.id)

    res = await post_generate(client, n=2, seed=100, size="512x768", steps=4, cfg_scale=1.0)
    assert res.status_code == 201, res.text
    body = res.json()
    job_id = body["job"]["id"]
    assert body["job"]["status"] in ("queued", "running")
    assert body["job"]["progress"] == {"done": 0, "total": 2}
    assert body["queue"]["position"] == 0
    assert body["queue"]["eta_seconds"] > 0

    job = await wait_job(job_id, JobStatus.DONE)
    assert job.progress_done == 2

    # 1 枚ずつ（同時に 1 件だけ・前の 1 枚が終わってから次）
    reqs = mock_vllm.state.paths("/v1/images/generations")
    assert [r["json"]["seed"] for r in reqs] == [100, 101]
    assert mock_vllm.state.max_in_flight == 1
    assert reqs[1]["at"] >= reqs[0]["finished_at"]
    first = reqs[0]["json"]
    assert first == {
        "model": "Qwen/Qwen-Image-2.1",
        "prompt": "a red apple",
        "size": "512x768",
        "n": 1,
        "seed": 100,
        "num_inference_steps": 4,
        "true_cfg_scale": 1.0,
        "response_format": "b64_json",
        "output_format": "png",
    }

    # job イベントで 0/2 → 1/2 → 2/2（done）と進む
    # DB の done は通知より先に見えることがあるので、done のイベントが届くまで待って集める
    progress = []
    while not progress or progress[-1][0] != "done":
        ev = await asyncio.wait_for(sub.queue.get(), timeout=5)
        if ev and ev.event == "job" and ev.data["id"] == job_id:
            progress.append((ev.data["status"], ev.data["progress"]["done"]))
    assert ("running", 0) in progress
    assert ("running", 1) in progress
    assert progress[-1] == ("done", 2)
    assert [p[1] for p in progress] == sorted(p[1] for p in progress)

    # 結果は DATA_DIR と images に残る
    images = (
        await db.scalars(select(Image).where(Image.job_id == job.id).order_by(Image.index_in_job))
    ).all()
    assert [i.seed for i in images] == [100, 101]
    assert all(i.kind == ImageKind.GENERATED for i in images)
    for img in images:
        assert img.path.startswith("images/") and img.path.endswith(f"{img.id}.png")
        assert (settings.DATA_DIR / img.path).read_bytes() == make_png("512x768", img.seed)
        assert (settings.DATA_DIR / img.thumb_path).is_file()
        assert (img.width, img.height) == (8, 12)
        assert img.prompt == "a red apple" and img.size == "512x768" and img.steps == 4

    res = await client.get(f"/api/jobs/{job_id}")
    out = res.json()
    assert out["status"] == "done" and out["queue"] is None
    assert [i["seed"] for i in out["images"]] == [100, 101]
    assert out["result"]["seeds"] == [100, 101]
    assert out["seconds"] > 0

    res = await client.get(out["images"][0]["file_url"])
    assert res.status_code == 200
    assert res.headers["content-type"] == "image/png"
    assert hashlib.sha256(res.content).hexdigest() == images[0].sha256
    res = await client.get(out["images"][0]["thumb_url"])
    assert res.status_code == 200 and res.headers["content-type"].startswith("image/")


async def test_random_seed_and_model_defaults(
    client, user, worker, mock_vllm, wait_job, settings
) -> None:
    # server.json が無ければ Turbo の既定値（8・1.0）
    res = await post_generate(client, n=2)
    assert res.status_code == 201
    params = res.json()["job"]["params"]
    assert params["steps"] == 8 and params["cfg_scale"] == 1.0 and params["seed"] is None
    assert params["size"] == "1024x1024"
    await wait_job(res.json()["job"]["id"], JobStatus.DONE)
    seeds = [r["json"]["seed"] for r in mock_vllm.state.image_requests]
    assert len(seeds) == 2 and all(isinstance(s, int) for s in seeds)


async def test_cancel_queued_is_immediate(client, user, app, database, settings) -> None:
    res = await post_generate(client, n=2)
    job_id = res.json()["job"]["id"]
    res = await client.post(f"/api/jobs/{job_id}/cancel")
    assert res.status_code == 200
    assert res.json()["status"] == "cancelled"
    assert res.json()["finished_at"] is not None

    # 後から実行係が起きても、取り消したジョブは処理しない
    w = JobWorker(database, settings, app.state.events)
    w.client = w._client_factory()
    try:
        assert await w.run_once() is False
    finally:
        await w.client.aclose()

    res = await client.post(f"/api/jobs/{job_id}/cancel")
    assert res.status_code == 409
    assert res.json()["error"]["kind"] == "not_cancellable"


async def test_cancel_running_stops_after_current_image(
    client, user, worker, mock_vllm: MockVllm, wait_job, db
) -> None:
    mock_vllm.state.delay = 0.4
    res = await post_generate(client, n=4, seed=1)
    job_id = res.json()["job"]["id"]

    # 2 枚目を vLLM に送っている最中に取り消す
    await wait_until(lambda: len(mock_vllm.state.image_requests) == 2)
    res = await client.post(f"/api/jobs/{job_id}/cancel")
    assert res.status_code == 200
    assert res.json()["status"] == "running"
    assert res.json()["cancel_requested"] is True

    job = await wait_job(job_id, JobStatus.CANCELLED)
    assert job.progress_done == 2  # 送っていた 2 枚目は最後まで終わり、保存される
    assert len(mock_vllm.state.image_requests) == 2
    count = len((await db.scalars(select(Image).where(Image.job_id == job.id))).all())
    assert count == 2


async def test_vram_failure(client, user, worker, mock_vllm: MockVllm, wait_job) -> None:
    mock_vllm.state.fail = 507
    res = await post_generate(client, n=2)
    job_id = res.json()["job"]["id"]
    job = await wait_job(job_id, JobStatus.FAILED)
    assert job.error_kind == JobErrorKind.VRAM
    assert "out of memory" in (job.error_message or "")
    assert job.progress_done == 0
    assert len(mock_vllm.state.image_requests) == 1  # 1 枚目で止める

    res = await client.get(f"/api/jobs/{job_id}")
    assert res.json()["error"]["kind"] == "vram"

    # やり直しは新しいジョブ
    mock_vllm.state.fail = None
    res = await client.post(f"/api/jobs/{job_id}/retry")
    assert res.status_code == 201
    new_id = res.json()["job"]["id"]
    assert new_id != job_id
    assert res.json()["job"]["params"] == (await client.get(f"/api/jobs/{job_id}")).json()["params"]
    await wait_job(new_id, JobStatus.DONE)

    res = await client.post(f"/api/jobs/{new_id}/retry")
    assert res.status_code == 409 and res.json()["error"]["kind"] == "not_retryable"


async def test_server_stopped_and_timeout(
    app, client, user, database, settings, mock_vllm: MockVllm, wait_job
) -> None:
    from app.worker.vllm_client import VllmClient

    # つながらない → server_stopped
    w = JobWorker(
        database,
        settings,
        app.state.events,
        client_factory=lambda: VllmClient("http://127.0.0.1:9"),
    )
    w.client = w._client_factory()
    res = await post_generate(client)
    job_id = res.json()["job"]["id"]
    assert await w.run_once() is True
    await w.client.aclose()
    job = await wait_job(job_id, JobStatus.FAILED)
    assert job.error_kind == JobErrorKind.SERVER_STOPPED

    # 時間内に返らない → timeout
    mock_vllm.state.delay = 1.0
    w = JobWorker(
        database,
        settings,
        app.state.events,
        client_factory=lambda: VllmClient(mock_vllm.url, image_timeout=0.2),
    )
    w.client = w._client_factory()
    res = await post_generate(client)
    job_id = res.json()["job"]["id"]
    assert await w.run_once() is True
    await w.client.aclose()
    job = await wait_job(job_id, JobStatus.FAILED)
    assert job.error_kind == JobErrorKind.TIMEOUT


async def test_restart_marks_running_failed(
    app, db, make_user, database, settings, mock_vllm, wait_job
) -> None:
    owner = await make_user()
    params = {"prompt": "x", "size": "64x64", "n": 1, "steps": 1, "cfg_scale": 1.0, "seed": 5}
    running = Job(
        user_id=owner.id,
        kind=JobKind.GENERATE,
        status=JobStatus.RUNNING,
        params=params,
        progress_total=1,
    )
    db.add(running)
    await db.commit()
    queued = Job(user_id=owner.id, kind=JobKind.GENERATE, params=params, progress_total=1)
    db.add(queued)
    await db.commit()

    w = JobWorker(database, settings, app.state.events, poll_seconds=0.1)
    await w.start()
    try:
        failed = await wait_job(running.id, JobStatus.FAILED)
        assert failed.error_kind == JobErrorKind.SERVER_RESTART
        assert failed.finished_at is not None
        # queued はそのまま続ける
        await wait_job(queued.id, JobStatus.DONE)
    finally:
        await w.stop()


async def test_jobs_run_in_created_order(
    client, other_client, user, other, worker, mock_vllm: MockVllm, wait_job
) -> None:
    mock_vllm.state.delay = 0.1
    ids = []
    for i, c in enumerate([client, other_client, client]):
        res = await post_generate(c, seed=10 * i)
        ids.append(res.json()["job"]["id"])
    for jid in ids:
        await wait_job(jid, JobStatus.DONE)
    assert [r["json"]["seed"] for r in mock_vllm.state.image_requests] == [0, 10, 20]
    assert mock_vllm.state.max_in_flight == 1


# ---------------------------------------------------------------- 参考画像


async def test_ref_images_order_matches_image_array(
    client, user, worker, mock_vllm: MockVllm, wait_job, db, settings
) -> None:
    a, b, c = png_bytes((255, 0, 0)), png_bytes((0, 255, 0)), png_bytes((0, 0, 255), (96, 64))
    res = await client.post(
        "/api/images/upload",
        files=[("images[]", ("a.png", a, "image/png")), ("images[]", ("b.png", b, "image/png"))],
    )
    assert res.status_code == 201, res.text
    up = res.json()["images"]
    assert [i["kind"] for i in up] == ["uploaded", "uploaded"]
    id_a, id_b = up[0]["id"], up[1]["id"]

    # ids は B → A、ファイル C を足す。並びは B, A, C
    res = await client.post(
        "/api/jobs/generate",
        data={"prompt": "combine", "ref_image_ids[]": [id_b, id_a], "seed": "3"},
        files=[("ref_images[]", ("c.png", c, "image/png"))],
    )
    assert res.status_code == 201, res.text
    job = res.json()["job"]
    assert job["ref_image_ids"][:2] == [id_b, id_a] and len(job["ref_image_ids"]) == 3
    # size=auto は最後の参考画像（96x64 = 3:2）の縦横比で約 1024²
    assert job["params"]["size"] == "1248x832"
    await wait_job(job["id"], JobStatus.DONE)

    (req,) = mock_vllm.state.paths("/v1/images/edits")
    sha = lambda d: hashlib.sha256(d).hexdigest()  # noqa: E731
    assert [i["sha256"] for i in req["images"]] == [sha(b), sha(a), sha(c)]
    assert [i["filename"] for i in req["images"]] == ["image0.png", "image1.png", "image2.png"]
    assert [i["content_type"] for i in req["images"]] == ["image/png"] * 3
    assert req["form"]["seed"] == "3" and req["form"]["n"] == "1"
    assert req["form"]["true_cfg_scale"] == "1.0"

    # ファイルの参考画像は images（uploaded）として保存されている
    id_c = uuid.UUID(job["ref_image_ids"][2])
    img_c = await db.get(Image, id_c)
    assert img_c.kind == ImageKind.UPLOADED and img_c.sha256 == sha(c)
    assert (settings.DATA_DIR / img_c.path).read_bytes() == c
    assert img_c.path == f"uploads/{sha(c)}.png"

    # 結果の画像に参考画像の順番が残る
    out = await db.scalar(select(Image).where(Image.job_id == uuid.UUID(job["id"])))
    refs = (
        await db.scalars(
            select(ImageRef).where(ImageRef.image_id == out.id).order_by(ImageRef.position)
        )
    ).all()
    assert [str(r.ref_image_id) for r in refs] == [id_b, id_a, str(id_c)]


async def test_same_upload_returns_same_image(client, user) -> None:
    a = png_bytes((1, 2, 3))
    r1 = await client.post("/api/images/upload", files=[("images[]", ("a.png", a, "image/png"))])
    r2 = await client.post("/api/images/upload", files=[("images[]", ("x.png", a, "image/png"))])
    assert r1.json()["images"][0]["id"] == r2.json()["images"][0]["id"]


async def test_upload_rejects_non_images(client, user) -> None:
    res = await client.post(
        "/api/images/upload", files=[("images[]", ("a.png", b"not an image", "image/png"))]
    )
    assert res.status_code == 422
    assert res.json()["error"]["kind"] == "invalid_image"
    files = [("images[]", (f"{i}.png", png_bytes((i, 0, 0)), "image/png")) for i in range(5)]
    res = await client.post("/api/images/upload", files=files)
    assert res.status_code == 422 and res.json()["error"]["kind"] == "too_many_images"


# ---------------------------------------------------------------- 受付の検証


async def test_queue_full_429(client, user, settings) -> None:
    assert settings.MAX_QUEUED_PER_USER == 5
    for _ in range(5):
        assert (await post_generate(client)).status_code == 201
    res = await post_generate(client)
    assert res.status_code == 429
    assert res.json()["error"]["kind"] == "queue_full"
    res = await client.post("/api/jobs/translate", json={"text": "猫", "target": "en"})
    assert res.status_code == 429

    # 1 件取り消せば出せる
    jobs = (await client.get("/api/jobs")).json()["items"]
    await client.post(f"/api/jobs/{jobs[0]['id']}/cancel")
    assert (await post_generate(client)).status_code == 201


@pytest.mark.parametrize(
    ("fields", "loc"),
    [
        ({"prompt": "   "}, "prompt"),
        ({"size": "1000x1000"}, "size"),
        ({"size": "abc"}, "size"),
        ({"n": "0"}, "n"),
        ({"steps": "0"}, "steps"),
        ({"seed": "-1"}, "seed"),
    ],
)
async def test_generate_validation(client, user, fields, loc) -> None:
    res = await client.post("/api/jobs/generate", data={"prompt": "ok", **fields})
    assert res.status_code == 422, res.text
    assert res.json()["error"]["kind"] == "invalid"
    assert [loc] in [f["loc"] for f in res.json()["error"]["fields"]]


async def test_empty_optional_fields_are_ignored(client, user) -> None:
    res = await client.post(
        "/api/jobs/generate",
        data={"prompt": "ok", "seed": "", "steps": "", "cfg_scale": "", "negative_prompt": ""},
    )
    assert res.status_code == 201, res.text
    assert res.json()["job"]["params"]["seed"] is None


async def test_requires_login(client) -> None:
    assert (await client.get("/api/jobs")).status_code == 401
    assert (await post_generate(client)).status_code == 401
    assert (await client.get("/api/jobs/queue")).status_code == 401
    assert (await client.get("/api/server/status")).status_code == 401
