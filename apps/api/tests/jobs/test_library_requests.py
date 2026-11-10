"""ライブラリのリクエスト（同じジョブの画像を 1 つにまとめた一覧）と、job_id での絞り込み。
画像とジョブの行は DB に直接作る。"""

import uuid
from datetime import UTC, datetime, timedelta

import pytest

from app.db.enums import ImageKind, JobKind, JobStatus
from app.db.models import Image, Job, User

T0 = datetime(2026, 11, 1, 3, 0, tzinfo=UTC)


@pytest.fixture
def add_job(db):
    async def _add(owner: User, kind: JobKind, n: int, at: datetime, **image_fields) -> Job:
        job = Job(
            user_id=owner.id,
            kind=kind,
            status=JobStatus.DONE,
            params={"prompt": image_fields.get("prompt"), "n": n},
            progress_total=n,
            progress_done=n,
            created_at=at,
        )
        db.add(job)
        await db.flush()
        favorites = image_fields.pop("favorites", ())
        for i in range(n):
            u = uuid.uuid4()
            db.add(
                Image(
                    user_id=owner.id,
                    job_id=job.id,
                    index_in_job=i,
                    kind=ImageKind.EDITED if kind == JobKind.EDIT else ImageKind.GENERATED,
                    path=f"images/x/{u}.png",
                    sha256=u.hex * 2,
                    width=8 + i,
                    height=8,
                    format="png",
                    bytes=1,
                    favorite=i in favorites,
                    created_at=at + timedelta(seconds=i),
                    **image_fields,
                )
            )
        await db.commit()
        return job

    return _add


async def test_requests_group_images_by_job(client, user, other, add_job) -> None:
    cats = await add_job(
        user,
        JobKind.GENERATE,
        6,
        T0,
        prompt="cats",
        prompt_ja="猫",
        size="1024x1024",
        favorites=(1,),
    )
    edit = await add_job(user, JobKind.EDIT, 1, T0 + timedelta(days=1), prompt="make it red")
    dogs = await add_job(user, JobKind.GENERATE, 2, T0 + timedelta(days=2), prompt="dogs")
    await add_job(other, JobKind.GENERATE, 3, T0, prompt="cats of someone")

    res = await client.get("/api/images/requests")
    assert res.status_code == 200, res.text
    items = res.json()["items"]
    assert [i["job_id"] for i in items] == [str(dogs.id), str(edit.id), str(cats.id)]
    c = items[2]
    assert c["kind"] == "generate" and c["count"] == 6 and c["favorite_count"] == 1
    assert c["prompt"] == "cats" and c["prompt_ja"] == "猫" and c["size"] == "1024x1024"
    # 縮小版はジョブの中の順で 4 枚まで
    assert [cv["width"] for cv in c["covers"]] == [8, 9, 10, 11]
    assert items[1]["kind"] == "edit" and items[1]["count"] == 1

    # 絞り込みは画像の一覧と同じ。数は合う画像だけで数える
    res = await client.get("/api/images/requests", params={"favorite": "true"})
    (only,) = res.json()["items"]
    assert only["job_id"] == str(cats.id) and only["count"] == 1 and len(only["covers"]) == 1
    res = await client.get("/api/images/requests", params={"kind": "edited"})
    assert [i["job_id"] for i in res.json()["items"]] == [str(edit.id)]
    res = await client.get("/api/images/requests", params={"q": "猫"})
    assert [i["job_id"] for i in res.json()["items"]] == [str(cats.id)]
    res = await client.get("/api/images/requests", params={"kind": "uploaded"})
    assert res.status_code == 422

    # フォルダの中身
    res = await client.get("/api/images", params={"job_id": str(cats.id), "limit": 100})
    assert len(res.json()["items"]) == 6
    res = await client.get("/api/images", params={"job_id": str(cats.id), "favorite": "true"})
    assert len(res.json()["items"]) == 1


async def test_requests_cursor(client, user, add_job) -> None:
    jobs = [
        await add_job(user, JobKind.GENERATE, 1, T0 + timedelta(hours=h), prompt=f"p{h}")
        for h in range(5)
    ]
    seen: list[str] = []
    cursor = None
    while True:
        params = {"limit": 2} | ({"cursor": cursor} if cursor else {})
        body = (await client.get("/api/images/requests", params=params)).json()
        seen += [i["job_id"] for i in body["items"]]
        cursor = body["next_cursor"]
        if not cursor:
            break
    assert seen == [str(j.id) for j in reversed(jobs)]


async def test_requests_skip_deleted_and_other_users(
    client, other_client, user, other, add_job, db
):
    job = await add_job(user, JobKind.GENERATE, 2, T0, prompt="x")
    res = await other_client.get("/api/images", params={"job_id": str(job.id)})
    assert res.json()["items"] == []
    assert (await other_client.get("/api/images/requests")).json()["items"] == []
    for img in (await client.get("/api/images", params={"job_id": str(job.id)})).json()["items"]:
        assert (await client.delete(f"/api/images/{img['id']}")).status_code == 204
    assert (await client.get("/api/images/requests")).json()["items"] == []
