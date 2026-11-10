"""削除（#70）: 画像 1 枚と、リクエスト（ジョブ）1 件。実体のファイル・説明文も消す。"""

import uuid

from sqlalchemy import func, select

from app.db.enums import JobStatus
from app.db.models import Description, Image, Job
from tests.jobs.conftest import png_bytes
from tests.jobs.test_generate import post_generate


async def upload(client, *datas: bytes) -> list[str]:
    files = [("images[]", (f"{i}.png", d, "image/png")) for i, d in enumerate(datas)]
    res = await client.post("/api/images/upload", files=files)
    assert res.status_code == 201, res.text
    return [i["id"] for i in res.json()["images"]]


async def files_of(db, image_id: str, settings) -> list:
    img = await db.get(Image, uuid.UUID(image_id))
    await db.refresh(img)
    return [settings.DATA_DIR / p for p in (img.path, img.thumb_path) if p]


async def generate(client, wait_job, **fields) -> dict:
    res = await post_generate(client, **fields)
    assert res.status_code == 201, res.text
    job_id = res.json()["job"]["id"]
    await wait_job(job_id, JobStatus.DONE)
    body = (await client.get(f"/api/jobs/{job_id}")).json()
    assert body["status"] == "done", body
    return body


async def test_delete_image_removes_files_and_descriptions(
    client, user, worker, wait_job, db, settings
) -> None:
    job = await generate(client, wait_job, n=2, seed=1)
    first, second = (i["id"] for i in job["images"])
    paths = await files_of(db, first, settings)
    assert paths and all(p.is_file() for p in paths)
    db.add(Description(image_id=uuid.UUID(first), text="説明", prompt="p"))
    await db.commit()

    assert (await client.delete(f"/api/images/{first}")).status_code == 204
    assert not any(p.exists() for p in paths)
    assert (await client.get(f"/api/images/{first}")).status_code == 404
    assert (await client.get(f"/api/images/{first}/file")).status_code == 404
    n = await db.scalar(
        select(func.count())
        .select_from(Description)
        .where(Description.image_id == uuid.UUID(first))
    )
    assert n == 0
    # 行は残す（利用量の勘定に入れたまま）。同じリクエストのほかの画像は残る
    img = await db.get(Image, uuid.UUID(first))
    await db.refresh(img)
    assert img.deleted_at is not None
    assert all(p.is_file() for p in await files_of(db, second, settings))
    body = (await client.get(f"/api/jobs/{job['id']}")).json()
    assert [i["id"] for i in body["images"]] == [second]


async def test_delete_request_removes_outputs_and_unused_uploads(
    client, user, worker, wait_job, db, settings
) -> None:
    shared, only = await upload(client, png_bytes((1, 2, 3)), png_bytes((4, 5, 6)))
    keep = await generate(client, wait_job, ref_image_ids=None, files=None)
    # shared は 2 つのリクエストで、only はこのリクエストだけで使う
    res = await client.post(
        "/api/jobs/generate",
        data={"prompt": "with refs", "n": "2", "ref_image_ids[]": [shared, only]},
    )
    assert res.status_code == 201, res.text
    target = res.json()["job"]["id"]
    await wait_job(target, JobStatus.DONE)
    res = await client.post(
        "/api/jobs/generate", data={"prompt": "other", "ref_image_ids[]": [shared]}
    )
    other_job = res.json()["job"]["id"]
    await wait_job(other_job, JobStatus.DONE)

    outputs = [i["id"] for i in (await client.get(f"/api/jobs/{target}")).json()["images"]]
    out_files = [p for i in outputs for p in await files_of(db, i, settings)]
    only_files = await files_of(db, only, settings)
    shared_files = await files_of(db, shared, settings)

    res = await client.delete(f"/api/jobs/{target}")
    assert res.status_code == 200, res.text
    assert res.json() == {"id": target, "images": 3}  # 結果 2 枚と、ほかで使っていない参考画像 1 枚
    assert (await client.get(f"/api/jobs/{target}")).status_code == 404
    assert await db.get(Job, uuid.UUID(target)) is None
    assert not any(p.exists() for p in out_files + only_files)
    for i in outputs + [only]:
        assert (await client.get(f"/api/images/{i}")).status_code == 404
    # ほかのリクエストで使っている参考画像と、ほかのリクエストの結果は残る
    assert all(p.is_file() for p in shared_files)
    assert (await client.get(f"/api/images/{shared}")).status_code == 200
    assert (await client.get(f"/api/jobs/{other_job}")).status_code == 200
    assert (await client.get(f"/api/images/{keep['images'][0]['id']}")).status_code == 200
    # 履歴からも消える
    listed = (await client.get("/api/jobs", params={"kind": "generate"})).json()["items"]
    assert target not in [j["id"] for j in listed]


async def test_delete_describe_request_removes_text(
    client, user, worker, mock_vllm, wait_job, db
) -> None:
    job = await generate(client, wait_job)
    image_id = job["images"][0]["id"]
    mock_vllm.state.describe_text = "赤いりんご"
    res = await client.post("/api/jobs/describe", data={"image_ids[]": [image_id]})
    describe = res.json()["job"]["id"]
    await wait_job(describe, JobStatus.DONE)
    assert (await client.delete(f"/api/jobs/{describe}")).status_code == 200
    n = await db.scalar(
        select(func.count())
        .select_from(Description)
        .where(Description.job_id == uuid.UUID(describe))
    )
    assert n == 0
    # 説明の対象（ほかのリクエストの結果）は残る
    assert (await client.get(f"/api/images/{image_id}")).status_code == 200


async def test_delete_request_keeps_favorite_upload(client, user, worker, wait_job) -> None:
    (up,) = await upload(client, png_bytes((7, 7, 7)))
    assert (await client.patch(f"/api/images/{up}", json={"favorite": True})).status_code == 200
    res = await client.post("/api/jobs/generate", data={"prompt": "x", "ref_image_ids[]": [up]})
    job_id = res.json()["job"]["id"]
    await wait_job(job_id, JobStatus.DONE)
    res = await client.delete(f"/api/jobs/{job_id}")
    assert res.json()["images"] == 1  # 結果だけ
    assert (await client.get(f"/api/images/{up}")).status_code == 200


async def test_delete_active_request_and_others_are_refused(
    client, other_client, user, other, app, database, settings
) -> None:
    # 実行係を動かさないので、待ち（queued）のまま
    res = await post_generate(client)
    job_id = res.json()["job"]["id"]
    res = await client.delete(f"/api/jobs/{job_id}")
    assert res.status_code == 409 and res.json()["error"]["kind"] == "job_active"
    # ほかの利用者のリクエストは 404（あるかどうかも見せない）
    assert (await other_client.delete(f"/api/jobs/{job_id}")).status_code == 404
    assert (await client.delete(f"/api/jobs/{uuid.uuid4()}")).status_code == 404
    # 取り消せば消せる
    assert (await client.post(f"/api/jobs/{job_id}/cancel")).status_code == 200
    assert (await client.delete(f"/api/jobs/{job_id}")).status_code == 200
