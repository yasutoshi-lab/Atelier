"""ジョブの受付・JSON の形・待ち行列の目安（設計 5.3 節）。ルートと実行係が共有する。

待ち行列の並び: running（1 件）→ queued を created_at 順。

- `position`: 前にあるジョブの数（実行中を含む）。0 なら実行中か、次に実行される
- 行列の各項目の `eta_seconds`: そのジョブ自身の所要時間の目安（実行中なら残り）
- ジョブの `queue.eta_seconds`: そのジョブが**終わるまで**の目安（前のジョブの分＋自分の分）

目安の時間: 同じ種類・同じサイズ・同じ参考画像の枚数の、直近 20 件の完了したジョブの
「1 単位（生成は 1 枚）あたりの秒数」の中央値。無ければ既定値（`DEFAULT_UNIT_SECONDS`）。
"""

from __future__ import annotations

import statistics
import uuid
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any

from pydantic import BaseModel
from sqlalchemy import case, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import Settings
from app.core.errors import ApiError
from app.db.enums import ACTIVE_JOB_STATUSES, ImageKind, JobErrorKind, JobKind, JobStatus
from app.db.models import Image, Job, User
from app.service.images import ImageOut
from app.worker.events import EventBus

ETA_SAMPLES = 20
DEFAULT_UNIT_SECONDS: dict[JobKind, float] = {
    JobKind.GENERATE: 20.0,
    JobKind.EDIT: 20.0,
    JobKind.DESCRIBE: 60.0,
    JobKind.TRANSLATE: 10.0,
    # 動画 1 本（RTX 4090 Laptop・864×480・4.5 秒で約 260 秒。#158）
    JobKind.VIDEO: 300.0,
}
# サイズと参考画像の枚数で分ける種類（動画は先頭のフレームの有無。長さでは分けない）
_SIZED_KINDS = (JobKind.GENERATE, JobKind.EDIT, JobKind.VIDEO)


def utcnow() -> datetime:
    return datetime.now(UTC)


# ---------------------------------------------------------------- JSON の形


class Progress(BaseModel):
    done: int
    total: int


class JobError(BaseModel):
    kind: JobErrorKind
    message: str | None


class QueuePosition(BaseModel):
    position: int
    eta_seconds: int


class JobOut(BaseModel):
    """ジョブの JSON（`GET /api/jobs/{id}`・SSE の `job` イベント）。"""

    id: uuid.UUID
    kind: JobKind
    status: JobStatus
    params: dict[str, Any]
    ref_image_ids: list[uuid.UUID]
    # 編集だけ: 元画像と印（images.kind=mark）
    source_image_id: uuid.UUID | None = None
    mark_image_id: uuid.UUID | None = None
    progress: Progress
    cancel_requested: bool
    error: JobError | None
    result: dict[str, Any] | None
    images: list[ImageOut]
    queue: QueuePosition | None
    created_at: datetime
    started_at: datetime | None
    finished_at: datetime | None
    seconds: float | None

    @classmethod
    def of(
        cls, job: Job, images: Sequence[Image] = (), queue: QueuePosition | None = None
    ) -> JobOut:
        return cls(
            id=job.id,
            kind=job.kind,
            status=job.status,
            params=job.params or {},
            ref_image_ids=list(job.ref_image_ids or []),
            source_image_id=job.source_image_id,
            mark_image_id=job.mark_image_id,
            progress=Progress(done=job.progress_done, total=job.progress_total),
            cancel_requested=job.cancel_requested_at is not None,
            error=JobError(kind=job.error_kind, message=job.error_message)
            if job.error_kind
            else None,
            result=job.result,
            images=[ImageOut.of(i) for i in sorted(images, key=_image_order)],
            queue=queue,
            created_at=job.created_at,
            started_at=job.started_at,
            finished_at=job.finished_at,
            seconds=job.seconds,
        )


def _image_order(image: Image) -> tuple[int, datetime]:
    return (image.index_in_job if image.index_in_job is not None else 0, image.created_at)


class QueueItem(BaseModel):
    position: int
    kind: JobKind
    status: JobStatus
    eta_seconds: int
    mine: bool
    # 自分のジョブだけ。他人のジョブは null
    job_id: uuid.UUID | None


class QueueOut(BaseModel):
    """`GET /api/jobs/queue` と SSE の `queue` イベント。"""

    length: int
    eta_seconds: int  # 行列が空になるまでの目安
    items: list[QueueItem]


class JobWarning(BaseModel):
    """受け付けたが、書き方などに注意がある（編集の `mark_not_circled`・`mark_ignored`）。"""

    kind: str
    message: str


class JobAccepted(BaseModel):
    """ジョブを作る口（generate・edit・describe・translate・retry）の応答。"""

    job: JobOut
    queue: QueuePosition
    warnings: list[JobWarning] = []


# ---------------------------------------------------------------- 目安の時間


def job_units(job: Job) -> int:
    return max(job.progress_total, 1)


def _eta_key(job: Job) -> tuple[JobKind, str | None, int | None]:
    if job.kind in _SIZED_KINDS:
        return (job.kind, (job.params or {}).get("size"), len(job.ref_image_ids or []))
    return (job.kind, None, None)


async def unit_seconds(db: AsyncSession, key: tuple[JobKind, str | None, int | None]) -> float:
    """1 単位あたりの秒数の目安（直近 ETA_SAMPLES 件の中央値。無ければ既定値）。"""
    kind, size, refs = key
    q = (
        select(Job.seconds, Job.progress_done)
        .where(
            Job.kind == kind,
            Job.status == JobStatus.DONE,
            Job.seconds.is_not(None),
            Job.progress_done > 0,
        )
        .order_by(Job.finished_at.desc())
        .limit(ETA_SAMPLES)
    )
    if size is not None:
        q = q.where(Job.params["size"].astext == size)
    if refs is not None:
        q = q.where(func.coalesce(func.cardinality(Job.ref_image_ids), 0) == refs)
    samples = [sec / done for sec, done in (await db.execute(q)).all() if done]
    if not samples:
        return DEFAULT_UNIT_SECONDS[kind]
    return float(statistics.median(samples))


class EtaCache:
    """1 回の行列の計算の中で、同じ鍵の中央値を引き直さない。"""

    def __init__(self, db: AsyncSession) -> None:
        self.db = db
        self._cache: dict[tuple[JobKind, str | None, int | None], float] = {}

    async def unit(self, job: Job) -> float:
        key = _eta_key(job)
        if key not in self._cache:
            self._cache[key] = await unit_seconds(self.db, key)
        return self._cache[key]

    async def own_seconds(self, job: Job, now: datetime | None = None) -> float:
        """このジョブ自身の所要時間の目安（実行中なら残り）。"""
        unit = await self.unit(job)
        if job.status != JobStatus.RUNNING:
            return unit * job_units(job)
        remaining_units = max(job_units(job) - job.progress_done, 1)
        # updated_at は開始と 1 単位ごとの更新で動く。いまの 1 単位の経過を引く
        elapsed = ((now or utcnow()) - job.updated_at).total_seconds()
        return max(unit * remaining_units - max(elapsed, 0.0), 1.0)


# ---------------------------------------------------------------- 待ち行列


@dataclass(frozen=True)
class QueueEntry:
    job_id: uuid.UUID
    user_id: uuid.UUID
    kind: JobKind
    status: JobStatus
    eta_seconds: float


@dataclass(frozen=True)
class QueueSnapshot:
    entries: tuple[QueueEntry, ...]

    @property
    def length(self) -> int:
        return len(self.entries)

    def render(self, user_id: uuid.UUID) -> dict[str, Any]:
        return self.out(user_id).model_dump(mode="json")

    def out(self, user_id: uuid.UUID) -> QueueOut:
        items = [
            QueueItem(
                position=i,
                kind=e.kind,
                status=e.status,
                eta_seconds=round(e.eta_seconds),
                mine=e.user_id == user_id,
                job_id=e.job_id if e.user_id == user_id else None,
            )
            for i, e in enumerate(self.entries)
        ]
        return QueueOut(
            length=len(items),
            eta_seconds=round(sum(e.eta_seconds for e in self.entries)),
            items=items,
        )

    def position(self, job_id: uuid.UUID) -> QueuePosition | None:
        total = 0.0
        for i, e in enumerate(self.entries):
            total += e.eta_seconds
            if e.job_id == job_id:
                return QueuePosition(position=i, eta_seconds=round(total))
        return None


async def load_queue(db: AsyncSession) -> QueueSnapshot:
    jobs = (
        await db.scalars(
            select(Job)
            .where(Job.status.in_(ACTIVE_JOB_STATUSES))
            .order_by(case((Job.status == JobStatus.RUNNING, 0), else_=1), Job.created_at, Job.id)
        )
    ).all()
    eta = EtaCache(db)
    now = utcnow()
    entries = [
        QueueEntry(j.id, j.user_id, j.kind, j.status, await eta.own_seconds(j, now)) for j in jobs
    ]
    return QueueSnapshot(tuple(entries))


async def estimate_new(db: AsyncSession, job: Job, snapshot: QueueSnapshot) -> QueuePosition:
    """受け付けたばかりのジョブの位置（snapshot に入っていればそれ）。"""
    pos = snapshot.position(job.id)
    if pos is not None:
        return pos
    own = await EtaCache(db).own_seconds(job)
    return QueuePosition(
        position=snapshot.length,
        eta_seconds=round(sum(e.eta_seconds for e in snapshot.entries) + own),
    )


# ---------------------------------------------------------------- 読み出し


async def images_by_job(db: AsyncSession, job_ids: Iterable[uuid.UUID]) -> dict[uuid.UUID, list]:
    ids = list(job_ids)
    out: dict[uuid.UUID, list[Image]] = {i: [] for i in ids}
    if not ids:
        return out
    # 編集の印（kind=mark）は結果ではないので出さない（job.mark_image_id で見る）
    rows = await db.scalars(
        select(Image).where(
            Image.job_id.in_(ids), Image.deleted_at.is_(None), Image.kind != ImageKind.MARK
        )
    )
    for img in rows:
        out[img.job_id].append(img)  # type: ignore[index]
    return out


async def job_out(db: AsyncSession, job: Job, snapshot: QueueSnapshot | None = None) -> JobOut:
    images = (await images_by_job(db, [job.id]))[job.id]
    queue = None
    if job.status in ACTIVE_JOB_STATUSES:
        snapshot = snapshot or await load_queue(db)
        queue = snapshot.position(job.id)
    return JobOut.of(job, images, queue)


async def get_own_job(db: AsyncSession, user: User, job_id: uuid.UUID) -> Job:
    job = await db.get(Job, job_id)
    if job is None or job.user_id != user.id:
        raise ApiError.not_found("ジョブが見つかりません")
    return job


# ---------------------------------------------------------------- 受付


async def ensure_capacity(db: AsyncSession, user: User, settings: Settings) -> None:
    """同じ利用者が同時に出せるジョブ（queued＋running）は MAX_QUEUED_PER_USER 件まで。

    利用者ごとのアドバイザリロックで、同時の受付が上限を越えないようにする
    （ロックはトランザクションの終わりで外れる）。

    Raises:
        ApiError: 429 queue_full。
    """
    await db.execute(select(func.pg_advisory_xact_lock(func.hashtextextended(str(user.id), 34))))
    active = await db.scalar(
        select(func.count())
        .select_from(Job)
        .where(Job.user_id == user.id, Job.status.in_(ACTIVE_JOB_STATUSES))
    )
    limit = settings.MAX_QUEUED_PER_USER
    if (active or 0) >= limit:
        raise ApiError(
            429,
            "queue_full",
            f"待ち行列に {limit} 件あります。終わるのを待ってから出してください",
            headers={"Retry-After": "10"},
            extra={"limit": limit},
        )


async def create_job(
    db: AsyncSession,
    user: User,
    *,
    kind: JobKind,
    params: dict[str, Any],
    ref_image_ids: Sequence[uuid.UUID] = (),
    total: int = 1,
    source_image_id: uuid.UUID | None = None,
    mark_image_id: uuid.UUID | None = None,
) -> Job:
    job = Job(
        source_image_id=source_image_id,
        mark_image_id=mark_image_id,
        user_id=user.id,
        kind=kind,
        status=JobStatus.QUEUED,
        params=params,
        ref_image_ids=list(ref_image_ids),
        progress_done=0,
        progress_total=total,
    )
    db.add(job)
    await db.flush()
    return job


# ---------------------------------------------------------------- 通知


async def broadcast(
    db: AsyncSession, events: EventBus, jobs: Iterable[Job] = (), *, queue: bool = True
) -> QueueSnapshot:
    """ジョブの `job` イベント（持ち主へ）と `queue` イベント（全員へ）を送る。

    db は commit 済みの内容を読める session（ルートは commit してから呼ぶ）。
    """
    snapshot = await load_queue(db)
    for job in jobs:
        out = await job_out(db, job, snapshot)
        events.publish_job(job.user_id, out.model_dump(mode="json"))
    if queue:
        events.publish_queue(snapshot.render)
    return snapshot
