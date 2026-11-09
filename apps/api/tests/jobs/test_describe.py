"""説明文のジョブ（Phase 4）: 受付・縮小・descriptions・truncated・権限。"""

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
