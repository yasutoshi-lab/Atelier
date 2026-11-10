"""ジョブの読み出し・待ち行列・SSE・翻訳・権限・目安の時間。"""

import uuid
from datetime import UTC, datetime

import pytest
from sqlalchemy import select

from app.db.enums import JobKind, JobStatus
from app.db.models import Job, Translation
from app.service.jobs import DEFAULT_UNIT_SECONDS, unit_seconds
from tests.jobs.conftest import png_bytes
from tests.mock_vllm import MockVllm


async def _generate(client, **fields) -> dict:
    res = await client.post("/api/jobs/generate", data={"prompt": "p", **fields})
    assert res.status_code == 201, res.text
    return res.json()


# ---------------------------------------------------------------- 権限


async def test_other_users_image_is_404(client, other_client, user, other) -> None:
    res = await client.post(
        "/api/images/upload", files=[("images[]", ("a.png", png_bytes((9, 9, 9)), "image/png"))]
    )
    image_id = res.json()["images"][0]["id"]
    assert (await client.get(f"/api/images/{image_id}")).status_code == 200
    assert (await client.get(f"/api/images/{image_id}/file")).status_code == 200
    assert (await client.get(f"/api/images/{image_id}/thumb")).status_code == 200

    for path in ("", "/file", "/thumb"):
        res = await other_client.get(f"/api/images/{image_id}{path}")
        assert res.status_code == 404, path
        assert res.json()["error"]["kind"] == "not_found"
    assert (await other_client.get(f"/api/images/{uuid.uuid4()}")).status_code == 404

    # 他人の画像は参考画像にも使えない
    res = await other_client.post(
        "/api/jobs/generate", data={"prompt": "p", "ref_image_ids[]": [image_id]}
    )
    assert res.status_code == 404
    assert res.json()["error"]["missing"] == [image_id]


async def test_other_users_job_is_404(client, other_client, user, other) -> None:
    job_id = (await _generate(client))["job"]["id"]
    assert (await other_client.get(f"/api/jobs/{job_id}")).status_code == 404
    assert (await other_client.post(f"/api/jobs/{job_id}/cancel")).status_code == 404
    assert (await other_client.post(f"/api/jobs/{job_id}/retry")).status_code == 404
    assert (await other_client.get("/api/jobs")).json()["items"] == []


async def test_file_download_disposition(client, user) -> None:
    res = await client.post(
        "/api/images/upload", files=[("images[]", ("a.png", png_bytes((1, 1, 1)), "image/png"))]
    )
    image_id = res.json()["images"][0]["id"]
    res = await client.get(f"/api/images/{image_id}/file")
    assert res.headers["content-disposition"].startswith("inline")
    res = await client.get(f"/api/images/{image_id}/file?download=1")
    assert res.headers["content-disposition"].startswith("attachment")
    assert f"atelier-{image_id}.png" in res.headers["content-disposition"]


# ---------------------------------------------------------------- 待ち行列


async def test_queue_hides_other_users_jobs(client, other_client, user, other) -> None:
    mine = (await _generate(client, n="2"))["job"]["id"]
    theirs = await _generate(other_client)
    assert theirs["queue"]["position"] == 1
    # 自分の 2 枚（20 秒/枚の既定）の後ろなので 40 + 20
    assert theirs["queue"]["eta_seconds"] == 60

    res = await other_client.get("/api/jobs/queue")
    q = res.json()
    assert q["length"] == 2 and q["eta_seconds"] == 60
    first, second = q["items"]
    assert first == {
        "position": 0,
        "kind": "generate",
        "status": "queued",
        "eta_seconds": 40,
        "mine": False,
        "job_id": None,
    }
    assert second["mine"] is True and second["job_id"] == theirs["job"]["id"]

    q = (await client.get("/api/jobs/queue")).json()
    assert q["items"][0]["job_id"] == mine and q["items"][1]["job_id"] is None


async def test_list_jobs_with_cursor_and_filters(client, user) -> None:
    ids = [(await _generate(client))["job"]["id"] for _ in range(3)]
    await client.post(f"/api/jobs/{ids[0]}/cancel")

    res = await client.get("/api/jobs", params={"limit": 2})
    page = res.json()
    assert [j["id"] for j in page["items"]] == [ids[2], ids[1]]
    assert page["items"][0]["queue"]["position"] == 1
    res = await client.get("/api/jobs", params={"limit": 2, "cursor": page["next_cursor"]})
    page2 = res.json()
    assert [j["id"] for j in page2["items"]] == [ids[0]] and page2["next_cursor"] is None
    assert page2["items"][0]["status"] == "cancelled" and page2["items"][0]["queue"] is None

    res = await client.get("/api/jobs", params={"status": "queued,running"})
    assert {j["id"] for j in res.json()["items"]} == {ids[1], ids[2]}
    res = await client.get("/api/jobs", params={"kind": "translate"})
    assert res.json()["items"] == []
    res = await client.get("/api/jobs", params={"status": "nope"})
    assert res.status_code == 422


async def test_eta_uses_median_of_recent_jobs(db, make_user) -> None:
    owner = await make_user()
    key = (JobKind.GENERATE, "1024x1024", 0)
    assert await unit_seconds(db, key) == DEFAULT_UNIT_SECONDS[JobKind.GENERATE]
    now = datetime.now(UTC)
    for sec, n in [(10.0, 1), (40.0, 2), (90.0, 3), (5.0, 1)]:
        db.add(
            Job(
                user_id=owner.id,
                kind=JobKind.GENERATE,
                status=JobStatus.DONE,
                params={"size": "1024x1024"},
                progress_done=n,
                progress_total=n,
                seconds=sec,
                finished_at=now,
            )
        )
    await db.commit()
    # 1 枚あたり 10・20・30・5 → 中央値 15
    assert await unit_seconds(db, key) == 15.0
    # サイズが違えば既定値
    assert await unit_seconds(db, (JobKind.GENERATE, "512x512", 0)) == 20.0


# ---------------------------------------------------------------- 翻訳


async def test_translate(client, user, worker, mock_vllm: MockVllm, wait_job, db) -> None:
    res = await client.post("/api/jobs/translate", json={"text": " 赤いリンゴ ", "target": "en"})
    assert res.status_code == 201, res.text
    job = res.json()["job"]
    assert job["kind"] == "translate" and job["params"] == {"text": "赤いリンゴ", "target": "en"}
    await wait_job(job["id"], JobStatus.DONE)

    out = (await client.get(f"/api/jobs/{job['id']}")).json()
    assert out["result"]["text"] == "[en] 赤いリンゴ"
    assert out["result"]["source_text"] == "赤いリンゴ"
    assert out["progress"] == {"done": 1, "total": 1}
    assert mock_vllm.state.paths("/v1/text/translate")[0]["json"] == {
        "text": "赤いリンゴ",
        "target": "en",
    }
    tr = await db.scalar(select(Translation).where(Translation.job_id == uuid.UUID(job["id"])))
    assert tr.text == "[en] 赤いリンゴ" and tr.target == "en" and tr.user_id == user.id


@pytest.mark.parametrize("body", [{"text": "", "target": "en"}, {"text": "a", "target": "fr"}])
async def test_translate_validation(client, user, body) -> None:
    res = await client.post("/api/jobs/translate", json=body)
    assert res.status_code == 422 and res.json()["error"]["kind"] == "invalid"


# ---------------------------------------------------------------- SSE


async def test_sse_job_events(client, other_client, user, other, worker, sse, mock_vllm) -> None:
    mock_vllm.state.delay = 0.05
    async with sse(client) as s, sse(other_client) as s2:
        # 接続したら現在の状態（行列）を 1 度
        ev, data = await s.next()
        assert s.status == 200
        assert ev == "queue" and data["length"] == 0
        await s2.next()

        job_id = (await _generate(client, n="2"))["job"]["id"]
        done = await s.until(lambda e, d: e == "job" and d["status"] == "done")
        assert done["id"] == job_id and done["progress"] == {"done": 2, "total": 2}
        assert len(done["images"]) == 2 and done["images"][0]["file_url"].startswith("/api/")

        # 他人には job イベントは届かず、queue イベントだけ（job_id は隠す）
        q = await s2.until(lambda e, d: e == "queue" and d["length"] > 0)
        assert q["items"][0]["mine"] is False and q["items"][0]["job_id"] is None
        await s2.until(lambda e, d: e == "queue" and d["length"] == 0)


async def test_sse_sends_active_jobs_on_connect(client, user, sse) -> None:
    job_id = (await _generate(client))["job"]["id"]
    async with sse(client) as s:
        ev, data = await s.next()
        assert ev == "queue" and data["items"][0]["job_id"] == job_id
        ev, data = await s.next()
        assert ev == "job" and data["id"] == job_id and data["queue"]["position"] == 0


async def test_sse_requires_login(client, sse) -> None:
    async with sse(client) as s:
        with pytest.raises(TimeoutError):
            await s.next(timeout=0.5)
        assert s.status == 401
