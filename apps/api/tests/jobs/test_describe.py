"""説明文のジョブ（Phase 4）: 受付・縮小・descriptions・truncated・権限・途中の文・文の修正。"""

import hashlib
import uuid

from sqlalchemy import select

from app.db.enums import JobStatus
from app.db.models import Description
from tests.jobs.conftest import png_bytes
from tests.mock_vllm import MockVllm


async def upload(client, *datas: bytes) -> list[str]:
    files = [("images[]", (f"{i}.png", d, "image/png")) for i, d in enumerate(datas)]
    res = await client.post("/api/images/upload", files=files)
    assert res.status_code == 201, res.text
    return [i["id"] for i in res.json()["images"]]


async def test_describe_two_images_one_text(
    client, user, worker, mock_vllm: MockVllm, wait_job, db
) -> None:
    small = png_bytes((10, 20, 30), (64, 48))
    big = png_bytes((200, 100, 0), (2048, 1536))  # 3.1 MP → 1024² 相当に縮める
    (id_small,) = await upload(client, small)
    mock_vllm.state.describe_text = "二枚の違い"
    res = await client.post(
        "/api/jobs/describe",
        data={
            "image_ids[]": [id_small],
            "prompt": "2 枚の違いを挙げてください。",
            "max_tokens": "300",
            "temperature": "0.5",
        },
        files=[("images[]", ("big.png", big, "image/png"))],
    )
    assert res.status_code == 201, res.text
    job = res.json()["job"]
    assert job["kind"] == "describe" and len(job["ref_image_ids"]) == 2
    assert job["ref_image_ids"][0] == id_small
    assert job["params"] == {
        "prompt": "2 枚の違いを挙げてください。",
        "max_tokens": 300,
        "temperature": 0.5,
    }

    done = await wait_job(job["id"], JobStatus.DONE)
    (req,) = mock_vllm.state.paths("/v1/images/describe")
    assert req["form"] == {
        "prompt": "2 枚の違いを挙げてください。",
        "max_tokens": "300",
        "temperature": "0.5",
        "stream": "true",
    }
    first, second = req["images"]
    assert first["sha256"] == hashlib.sha256(small).hexdigest()  # 小さい画像はそのまま
    assert (second["width"], second["height"]) == (1182, 887)  # 縦横比を保って約 1024²
    assert second["width"] * second["height"] <= 1024 * 1024

    assert done.result["text"] == "二枚の違い"
    assert done.result["truncated"] is False
    assert done.result["usage"]["completion_tokens"] == 5

    # 説明文は画像ごとに 1 行（同じ文）
    rows = (await db.scalars(select(Description).where(Description.job_id == done.id))).all()
    assert sorted(str(r.image_id) for r in rows) == sorted(job["ref_image_ids"])
    assert {r.text for r in rows} == {"二枚の違い"}
    assert set(done.result["description_ids"]) == {str(r.id) for r in rows}

    # ライブラリの詳細と一覧（アップロードの一覧）で見える
    detail = (await client.get(f"/api/images/{id_small}")).json()
    (d,) = detail["descriptions"]
    assert d["text"] == "二枚の違い" and d["image_ids"] == job["ref_image_ids"]
    assert d["max_tokens"] == 300 and d["temperature"] == 0.5 and d["truncated"] is False
    items = (await client.get("/api/images", params={"kind": "uploaded"})).json()["items"]
    by_id = {i["id"]: i for i in items}
    assert by_id[id_small]["description_count"] == 1
    assert by_id[id_small]["description_excerpt"] == "二枚の違い"


async def test_describe_truncated(client, user, worker, mock_vllm: MockVllm, wait_job, db) -> None:
    (iid,) = await upload(client, png_bytes((1, 1, 1)))
    mock_vllm.state.describe_tokens = 10_000  # max_tokens で止まった
    res = await client.post("/api/jobs/describe", data={"image_ids[]": [iid], "max_tokens": "64"})
    assert res.status_code == 201, res.text
    job = res.json()["job"]
    assert job["params"]["prompt"] == "この画像を詳しく説明してください。"
    assert job["params"]["temperature"] == 0.0
    done = await wait_job(job["id"], JobStatus.DONE)
    assert done.result["truncated"] is True
    assert done.result["usage"]["completion_tokens"] == 64
    row = await db.scalar(select(Description).where(Description.job_id == done.id))
    assert row.truncated is True and row.max_tokens == 64

    # 上限の手前で終われば truncated ではない
    mock_vllm.state.describe_tokens = 63
    res = await client.post("/api/jobs/describe", data={"image_ids[]": [iid], "max_tokens": "64"})
    done = await wait_job(res.json()["job"]["id"], JobStatus.DONE)
    assert done.result["truncated"] is False


async def test_describe_validation_and_permissions(client, other_client, user, other) -> None:
    res = await client.post("/api/jobs/describe", data={"prompt": "x"})
    assert res.status_code == 422 and res.json()["error"]["fields"][0]["loc"] == ["images"]
    ids = await upload(client, *(png_bytes((i, 0, 0)) for i in range(4)))
    files = [("images[]", ("x.png", png_bytes((9, 9, 9)), "image/png"))]
    res = await client.post("/api/jobs/describe", data={"image_ids[]": ids}, files=files)
    assert res.status_code == 422 and res.json()["error"]["kind"] == "invalid"
    res = await client.post(
        "/api/jobs/describe", data={"image_ids[]": ids[:1], "max_tokens": "5000"}
    )
    assert res.status_code == 422

    (others,) = await upload(other_client, png_bytes((5, 5, 5)))
    res = await client.post("/api/jobs/describe", data={"image_ids[]": [others]})
    assert res.status_code == 404 and res.json()["error"]["missing"] == [others]
    res = await client.post("/api/jobs/describe", data={"image_ids[]": [str(uuid.uuid4())]})
    assert res.status_code == 404


async def test_describe_streams_partial_text(
    app, client, user, worker, mock_vllm: MockVllm, wait_job
) -> None:
    """書いている途中の文が、持ち主にだけ `partial` のイベントで届く（DB には残さない）。"""
    (iid,) = await upload(client, png_bytes((3, 3, 3)))
    mock_vllm.state.describe_text = "a red kite over the sea"
    bus = app.state.events
    mine = bus.subscribe(user.id)
    stranger = bus.subscribe(uuid.uuid4())
    try:
        res = await client.post("/api/jobs/describe", data={"image_ids[]": [iid]})
        job_id = res.json()["job"]["id"]
        await wait_job(job_id, JobStatus.DONE)
        partials = []
        while not mine.queue.empty():
            ev = mine.queue.get_nowait()
            if ev is not None and ev.event == "partial":
                partials.append(ev.data)
        assert [p["text"] for p in partials] == [
            "a",
            "a red",
            "a red kite",
            "a red kite over",
            "a red kite over the",
            "a red kite over the sea",
        ]
        assert {p["job_id"] for p in partials} == {job_id}
        others = []
        while not stranger.queue.empty():
            others.append(stranger.queue.get_nowait())
        assert not [e for e in others if e is not None and e.event == "partial"]
    finally:
        bus.unsubscribe(mine)
        bus.unsubscribe(stranger)


async def test_edit_describe_text(
    client, other_client, user, other, worker, mock_vllm: MockVllm, wait_job, db
) -> None:
    """完了した説明文は直せる。descriptions も変わり、最初の文は generated_text に残る。"""
    ids = await upload(client, png_bytes((4, 4, 4)), png_bytes((5, 5, 5)))
    mock_vllm.state.describe_text = "最初の文"
    res = await client.post("/api/jobs/describe", data={"image_ids[]": ids})
    job_id = res.json()["job"]["id"]
    await wait_job(job_id, JobStatus.DONE)

    res = await client.patch(f"/api/jobs/{job_id}/text", json={"text": "  直した文  "})
    assert res.status_code == 200, res.text
    out = res.json()
    assert out["result"]["text"] == "直した文"
    assert out["result"]["generated_text"] == "最初の文"
    assert out["result"]["edited_at"]
    rows = (await db.scalars(select(Description).where(Description.job_id == job_id))).all()
    assert len(rows) == 2 and {r.text for r in rows} == {"直した文"}
    detail = (await client.get(f"/api/images/{ids[0]}")).json()
    assert detail["descriptions"][0]["text"] == "直した文"

    # 2 回目も最初の文は残る
    res = await client.patch(f"/api/jobs/{job_id}/text", json={"text": "もう一度"})
    assert res.json()["result"]["generated_text"] == "最初の文"
    assert res.json()["result"]["text"] == "もう一度"

    # 空・他人・ほかの種類のジョブは直せない
    res = await client.patch(f"/api/jobs/{job_id}/text", json={"text": "   "})
    assert res.status_code == 422
    res = await other_client.patch(f"/api/jobs/{job_id}/text", json={"text": "x"})
    assert res.status_code == 404
    res = await client.post("/api/jobs/generate", data={"prompt": "p", "size": "512x512", "n": "1"})
    gen_id = res.json()["job"]["id"]
    await wait_job(gen_id, JobStatus.DONE)
    res = await client.patch(f"/api/jobs/{gen_id}/text", json={"text": "x"})
    assert res.status_code == 409 and res.json()["error"]["kind"] == "not_editable"


async def test_edit_describe_text_only_after_done(
    client, user, worker, mock_vllm: MockVllm, wait_job
) -> None:
    """書いている途中（実行中）は直せない。"""
    (iid,) = await upload(client, png_bytes((6, 6, 6)))
    mock_vllm.state.describe_text = " ".join(["w"] * 40)
    mock_vllm.state.stream_step = 0.05
    res = await client.post("/api/jobs/describe", data={"image_ids[]": [iid]})
    job_id = res.json()["job"]["id"]
    await wait_job(job_id, JobStatus.RUNNING)
    res = await client.patch(f"/api/jobs/{job_id}/text", json={"text": "x"})
    assert res.status_code == 409
    await wait_job(job_id, JobStatus.DONE)
