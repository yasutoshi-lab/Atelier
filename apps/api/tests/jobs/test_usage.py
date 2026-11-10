"""使用量（Phase 6）: GET /api/me の usage・管理者の一覧の usage_today。

数え方は app/service/usage.py の docstring
（生成・編集の枚数。日本時間の 0:00・月曜 0:00 で区切る）。
"""

import uuid
from datetime import UTC, datetime, timedelta

import pytest

from app.db.enums import ImageKind, JobStatus, UserRole
from app.db.models import Image, User
from app.service.usage import UsageCount, count_usage, usage_windows, user_usage
from tests.mock_vllm import MockVllm

# 2026-11-11（水）00:30 JST = 2026-11-10 15:30 UTC
NOW = datetime(2026, 11, 10, 15, 30, tzinfo=UTC)


@pytest.fixture
def add_image(db):
    async def _add(owner: User, created_at: datetime, **fields) -> Image:
        n = uuid.uuid4()
        img = Image(
            user_id=owner.id,
            kind=fields.pop("kind", ImageKind.GENERATED),
            path=f"images/x/{n}.png",
            sha256=n.hex * 2,
            width=8,
            height=8,
            format="png",
            bytes=1,
            created_at=created_at,
            **fields,
        )
        db.add(img)
        await db.commit()
        return img

    return _add


def test_windows_are_japan_midnight_and_monday() -> None:
    day, week = usage_windows(NOW)
    # 日本時間では 11-11 になっている（UTC ではまだ 11-10）
    assert day == datetime(2026, 11, 10, 15, 0, tzinfo=UTC)
    # 11-11 は水曜。週は月曜（11-09）の 0:00 JST から
    assert week == datetime(2026, 11, 8, 15, 0, tzinfo=UTC)
    # 月曜の 0:00 JST ちょうどは、今日と今週の始まりが同じ
    monday = datetime(2026, 11, 8, 15, 0, tzinfo=UTC)
    assert usage_windows(monday) == (monday, monday)
    # 日曜の 23:59 JST は前の週
    sunday = monday - timedelta(minutes=1)
    assert usage_windows(sunday)[1] == monday - timedelta(days=7)


async def test_counts_generated_and_edited_in_windows(user, other, add_image, db) -> None:
    day, week = usage_windows(NOW)
    # 今日（日本時間）: 生成 2・編集 1・削除済み 1（数える）
    await add_image(user, day)
    await add_image(user, NOW - timedelta(minutes=1))
    await add_image(user, day + timedelta(minutes=5), kind=ImageKind.EDITED)
    await add_image(user, day + timedelta(minutes=6), deleted_at=NOW)
    # 今週だが今日ではない（UTC では同じ 11-10 でも、日本時間では前の日）
    await add_image(user, day - timedelta(seconds=1))
    await add_image(user, week)
    # 先週・アップロード・印・ほかの人は数えない
    await add_image(user, week - timedelta(seconds=1))
    await add_image(user, NOW, kind=ImageKind.UPLOADED)
    await add_image(user, NOW, kind=ImageKind.MARK)
    await add_image(other, NOW)

    assert await user_usage(db, user.id, now=NOW) == UsageCount(today=4, week=6)
    counts = await count_usage(db, [user.id, other.id, uuid.uuid4()], now=NOW)
    assert counts[other.id] == UsageCount(today=1, week=1)
    assert len(counts) == 2
    assert await count_usage(db, []) == {}


async def test_me_and_admin_show_usage(
    client, make_client, make_user, login_as, user, add_image, db
) -> None:
    user.daily_limit = 20
    db.add(user)
    await db.commit()
    now = datetime.now(UTC)
    await add_image(user, now)
    await add_image(user, now, kind=ImageKind.EDITED)

    res = await client.get("/api/me")
    assert res.status_code == 200
    assert res.json()["usage"] == {"today": 2, "week": 2, "daily_limit": 20, "weekly_limit": None}

    admin = await make_user(role=UserRole.ADMIN)
    admin_client = make_client()
    await login_as(admin, client=admin_client)
    rows = {r["id"]: r for r in (await admin_client.get("/api/admin/users")).json()["users"]}
    assert rows[str(user.id)]["usage_today"] == 2
    assert rows[str(admin.id)]["usage_today"] == 0
    res = await admin_client.patch(f"/api/admin/users/{user.id}", json={"role": "user"})
    assert res.json()["usage_today"] == 2


async def test_finished_job_counts_each_image(
    client, user, worker, mock_vllm: MockVllm, wait_job
) -> None:
    mock_vllm.state.delay = 0
    res = await client.post(
        "/api/jobs/generate", data={"prompt": "a red apple", "n": "3", "size": "512x512"}
    )
    assert res.status_code == 201, res.text
    await wait_job(res.json()["job"]["id"], JobStatus.DONE)
    # 翻訳は画像を作らないので数えない
    res = await client.post("/api/jobs/translate", json={"text": "りんご", "target": "en"})
    assert res.status_code == 201, res.text
    await wait_job(res.json()["job"]["id"], JobStatus.DONE)

    usage = (await client.get("/api/me")).json()["usage"]
    assert (usage["today"], usage["week"]) == (3, 3)
