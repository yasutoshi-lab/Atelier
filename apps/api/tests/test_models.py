"""モデルの制約（CHECK・一意）と、主キー・時刻・jsonb・uuid[] の往復。"""

import asyncio
import uuid

import pytest
from sqlalchemy import select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.enums import ImageKind, JobKind, JobStatus
from app.db.models import AllowlistEntry, Image, Invite, Job, User


async def _expect_integrity_error(db: AsyncSession, obj: object, constraint: str) -> None:
    db.add(obj)
    with pytest.raises(IntegrityError) as exc:
        await db.flush()
    assert constraint in str(exc.value)
    await db.rollback()


async def test_user_needs_github_or_password(db: AsyncSession) -> None:
    await _expect_integrity_error(db, User(display_name="no login"), "ck_users_login_method")


async def test_user_password_only_and_github_only(db: AsyncSession) -> None:
    db.add(User(display_name="pw", password_hash="x", email="a@example.com"))
    db.add(User(display_name="gh", github_id=1, github_login="octocat"))
    await db.commit()


async def test_user_email_must_be_lowercase(db: AsyncSession) -> None:
    user = User(display_name="u", password_hash="x", email="Alice@Example.com")
    await _expect_integrity_error(db, user, "ck_users_email_lower")


async def test_allowlist_login_must_be_lowercase(db: AsyncSession) -> None:
    await _expect_integrity_error(
        db, AllowlistEntry(github_login="OctoCat"), "ck_allowlist_login_lower"
    )


async def test_enum_check_rejects_unknown_value(db: AsyncSession, make_user) -> None:
    user = await make_user()
    with pytest.raises(IntegrityError) as exc:
        await db.execute(
            text("INSERT INTO jobs (id, user_id, kind) VALUES (:id, :uid, 'paint')"),
            {"id": uuid.uuid4(), "uid": user.id},
        )
    assert "ck_jobs_kind" in str(exc.value)


async def test_invite_use_count_range(db: AsyncSession) -> None:
    from datetime import UTC, datetime

    invite = Invite(code_hash="h" * 64, expires_at=datetime.now(UTC), max_uses=1, used_count=2)
    await _expect_integrity_error(db, invite, "ck_invites_used_count_range")


def _image(user_id: uuid.UUID, kind: ImageKind, sha: str = "a" * 64) -> Image:
    return Image(
        user_id=user_id,
        kind=kind,
        path="x.png",
        sha256=sha,
        width=1,
        height=1,
        format="png",
        bytes=1,
    )


async def test_uploaded_sha256_unique_per_user(db: AsyncSession, make_user) -> None:
    alice = await make_user()
    bob = await make_user()
    # 別の利用者なら同じ内容でもよい。生成物は同じ画素でもよい
    db.add_all(
        [
            _image(alice.id, ImageKind.UPLOADED),
            _image(bob.id, ImageKind.UPLOADED),
            _image(alice.id, ImageKind.GENERATED),
            _image(alice.id, ImageKind.GENERATED),
        ]
    )
    await db.commit()
    await _expect_integrity_error(
        db, _image(alice.id, ImageKind.UPLOADED), "uq_images_user_id_sha256_uploaded"
    )


async def test_ids_are_uuid7_and_timestamps_are_set(db: AsyncSession, make_user) -> None:
    user = await make_user()
    assert user.id.version == 7
    assert user.created_at is not None and user.created_at.tzinfo is not None
    before = user.updated_at
    await asyncio.sleep(0.01)
    user.display_name = "renamed"
    await db.commit()
    assert user.updated_at > before
    assert user.created_at < user.updated_at


async def test_job_defaults_and_jsonb_array_roundtrip(db: AsyncSession, make_user) -> None:
    user = await make_user()
    refs = [uuid.uuid4(), uuid.uuid4()]
    job = Job(
        user_id=user.id, kind=JobKind.GENERATE, params={"prompt": "猫", "n": 2}, ref_image_ids=refs
    )
    db.add(job)
    await db.commit()
    db.expunge_all()
    loaded = (await db.execute(select(Job).where(Job.id == job.id))).scalar_one()
    assert loaded.status is JobStatus.QUEUED
    assert loaded.params == {"prompt": "猫", "n": 2}
    assert loaded.ref_image_ids == refs  # 渡した順のまま
    assert loaded.progress_done == 0
