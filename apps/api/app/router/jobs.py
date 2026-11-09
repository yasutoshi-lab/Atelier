"""ジョブ（設計 5.3 節・7 節）。生成と翻訳の受付・自分のジョブ・待ち行列・SSE。

受付の口（generate・translate・retry）は `{"job": JobOut, "queue": {"position", "eta_seconds"}}`
を返す（201）。同じ利用者の queued＋running が MAX_QUEUED_PER_USER（5）件あれば 429 queue_full。
受け付けたら commit してから `job`・`queue` のイベントを出し、実行係を起こす。
"""

import base64
import json
import uuid
from collections.abc import AsyncIterator
from datetime import datetime
from typing import Annotated, Literal

from fastapi import APIRouter, File, Form, Query, Request, UploadFile
from pydantic import BaseModel, Field
from qwen_image_core import (
    AUTO_SIZE,
    DEFAULT_SIZE,
    MAX_REF_IMAGES,
    SEED_MAX,
    auto_size,
    parse_size,
)
from sqlalchemy import and_, or_, select, update
from sqlalchemy.ext.asyncio import AsyncSession
from sse_starlette import EventSourceResponse, ServerSentEvent

from app.core.deps import AppSettings, CurrentUser, DbSession
from app.core.errors import ApiError
from app.db.enums import ACTIVE_JOB_STATUSES, JobKind, JobStatus
from app.db.models import Job
from app.db.session import get_database
from app.router.images import get_store, read_upload
from app.service.images import get_own_images, save_upload
from app.service.jobs import (
    JobAccepted,
    JobOut,
    QueueOut,
    broadcast,
    create_job,
    ensure_capacity,
    estimate_new,
    get_own_job,
    images_by_job,
    job_out,
    load_queue,
    utcnow,
)
from app.service.server import current_model, model_defaults
from app.worker.queue import wake_worker

router = APIRouter(prefix="/api/jobs", tags=["jobs"])

# 1 つのジョブで作る枚数の上限（使用量の上限は M2）
MAX_IMAGES_PER_JOB = 16
MAX_SIDE = 4096
MAX_PROMPT = 4000
MAX_STEPS = 200
MAX_CFG = 20.0
SSE_PING_SECONDS = 15


def _invalid(field: str, message: str) -> ApiError:
    fields = [{"loc": [field], "message": message}]
    return ApiError(422, "invalid", message, extra={"fields": fields})


async def _accept(request: Request, db: AsyncSession, job: Job) -> JobAccepted:
    """commit → イベント → 実行係を起こす → 応答。"""
    await db.commit()
    snapshot = await broadcast(db, request.app.state.events, [job])
    wake_worker(request.app)
    out = await job_out(db, job, snapshot)
    queue = out.queue or await estimate_new(db, job, snapshot)
    return JobAccepted(job=out, queue=queue)


# ---------------------------------------------------------------- 受付


@router.post("/generate", status_code=201)
async def generate(
    request: Request,
    user: CurrentUser,
    db: DbSession,
    settings: AppSettings,
    prompt: Annotated[str, Form()],
    prompt_ja: Annotated[str | None, Form()] = None,
    negative_prompt: Annotated[str | None, Form()] = None,
    size: Annotated[str, Form()] = AUTO_SIZE,
    n: Annotated[int, Form(ge=1, le=MAX_IMAGES_PER_JOB)] = 1,
    steps: Annotated[int | None, Form(ge=1, le=MAX_STEPS)] = None,
    cfg_scale: Annotated[float | None, Form(ge=0, le=MAX_CFG)] = None,
    seed: Annotated[int | None, Form(ge=0, le=SEED_MAX)] = None,
    ref_image_ids: Annotated[list[uuid.UUID] | None, Form(alias="ref_image_ids[]")] = None,
    ref_images: Annotated[list[UploadFile] | None, File(alias="ref_images[]")] = None,
) -> JobAccepted:
    """生成を受け付ける（multipart/form-data）。

    - 参考画像は `ref_image_ids[]`（アップロード済みの画像）と `ref_images[]`（ファイル）で渡す。
      両方あれば ids → ファイルの順に並べる。合わせて 4 枚まで。並びがそのまま vLLM の `image[]`
    - ファイルは images（kind=uploaded）に保存してからジョブを作る
    - `size` は `幅x高さ`（32 の倍数）か `auto`（参考画像があれば最後の 1 枚の縦横比で約 1024²、
      無ければ 1024x1024）
    - `steps`・`cfg_scale` を省けば、動いているモデルの既定値（Turbo 8・1.0、UC 50・4.0）
    - `seed` を省けば 1 枚ごとにランダム。指定すれば i 枚目は seed+i
    """
    prompt = prompt.strip()
    if not prompt:
        raise _invalid("prompt", "プロンプトを入れてください")
    if len(prompt) > MAX_PROMPT:
        raise _invalid("prompt", f"プロンプトは {MAX_PROMPT} 文字までです")
    ids = list(ref_image_ids or [])
    files = [f for f in (ref_images or []) if f.filename or f.size]
    if len(ids) + len(files) > MAX_REF_IMAGES:
        raise _invalid("ref_images", f"参考画像は {MAX_REF_IMAGES} 枚までです")

    size = (size or AUTO_SIZE).strip().lower()
    if size != AUTO_SIZE:
        try:
            w, h = parse_size(size)
        except ValueError as e:
            raise _invalid("size", str(e)) from None
        if w > MAX_SIDE or h > MAX_SIDE:
            raise _invalid("size", f"幅・高さは {MAX_SIDE} までです")
        size = f"{w}x{h}"

    await ensure_capacity(db, user, settings)

    refs = await get_own_images(db, user, ids)
    if files:
        store = get_store(request)
        for f in files:
            refs.append(await save_upload(db, store, user, await read_upload(f)))
        await db.flush()
    if size == AUTO_SIZE:
        size = auto_size(refs) if refs else DEFAULT_SIZE  # type: ignore[arg-type]

    defaults = model_defaults(current_model(settings.VLLM_INFO_FILE, settings.VLLM_URL))
    params = {
        "prompt": prompt,
        "prompt_ja": (prompt_ja or "").strip() or None,
        "negative_prompt": negative_prompt or None,
        "size": size,
        "n": n,
        "steps": steps if steps is not None else defaults.steps,
        "cfg_scale": cfg_scale if cfg_scale is not None else defaults.cfg_scale,
        "seed": seed,
    }
    job = await create_job(
        db, user, kind=JobKind.GENERATE, params=params, ref_image_ids=[r.id for r in refs], total=n
    )
    return await _accept(request, db, job)


class TranslateIn(BaseModel):
    text: str = Field(min_length=1, max_length=MAX_PROMPT)
    target: Literal["en", "ja"]


@router.post("/translate", status_code=201)
async def translate(
    request: Request, body: TranslateIn, user: CurrentUser, db: DbSession, settings: AppSettings
) -> JobAccepted:
    """翻訳を受け付ける（JSON `{text, target: "en"|"ja"}`）。訳文はジョブの `result.text`。"""
    text = body.text.strip()
    if not text:
        raise _invalid("text", "訳す文を入れてください")
    await ensure_capacity(db, user, settings)
    job = await create_job(
        db, user, kind=JobKind.TRANSLATE, params={"text": text, "target": body.target}
    )
    return await _accept(request, db, job)


@router.post("/{job_id}/retry", status_code=201)
async def retry(
    request: Request, job_id: uuid.UUID, user: CurrentUser, db: DbSession, settings: AppSettings
) -> JobAccepted:
    """失敗・取り消したジョブを同じ条件で出し直す（新しいジョブを作る）。"""
    old = await get_own_job(db, user, job_id)
    if old.status not in (JobStatus.FAILED, JobStatus.CANCELLED):
        raise ApiError(409, "not_retryable", "失敗か取り消したジョブだけやり直せます")
    await ensure_capacity(db, user, settings)
    refs = await get_own_images(db, user, list(old.ref_image_ids or []))
    job = await create_job(
        db,
        user,
        kind=old.kind,
        params=dict(old.params or {}),
        ref_image_ids=[r.id for r in refs],
        total=old.progress_total,
    )
    return await _accept(request, db, job)


# ---------------------------------------------------------------- 取り消し


@router.post("/{job_id}/cancel")
async def cancel(request: Request, job_id: uuid.UUID, user: CurrentUser, db: DbSession) -> JobOut:
    """待ち（queued）なら即時に cancelled。実行中なら取り消し要求を立て、いまの 1 枚が
    終わった時点で止まる（応答の status は running のまま、`cancel_requested: true`）。"""
    job = await get_own_job(db, user, job_id)
    now = utcnow()
    # 実行係が同時に取ろうとしていても、行のロックで片方だけが勝つ
    done = await db.scalar(
        update(Job)
        .where(Job.id == job.id, Job.status == JobStatus.QUEUED)
        .values(status=JobStatus.CANCELLED, cancel_requested_at=now, finished_at=now)
        .returning(Job.id)
    )
    if done is None:
        await db.refresh(job)
        if job.status != JobStatus.RUNNING:
            raise ApiError(409, "not_cancellable", "終わったジョブは取り消せません")
        if job.cancel_requested_at is None:
            job.cancel_requested_at = now
    await db.commit()
    await db.refresh(job)
    snapshot = await broadcast(db, request.app.state.events, [job])
    return await job_out(db, job, snapshot)


# ---------------------------------------------------------------- 読み出し


class JobList(BaseModel):
    items: list[JobOut]
    next_cursor: str | None


def _encode_cursor(job: Job) -> str:
    raw = f"{job.created_at.isoformat()}|{job.id}"
    return base64.urlsafe_b64encode(raw.encode()).decode().rstrip("=")


def _decode_cursor(cursor: str) -> tuple[datetime, uuid.UUID]:
    try:
        raw = base64.urlsafe_b64decode(cursor + "=" * (-len(cursor) % 4)).decode()
        at, _, jid = raw.partition("|")
        return datetime.fromisoformat(at), uuid.UUID(jid)
    except ValueError:
        raise _invalid("cursor", "cursor が正しくありません") from None


@router.get("")
async def list_jobs(
    user: CurrentUser,
    db: DbSession,
    status: Annotated[str | None, Query(description="カンマ区切り（queued,running）")] = None,
    kind: Annotated[str | None, Query(description="カンマ区切り（generate,translate）")] = None,
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
    cursor: str | None = None,
) -> JobList:
    """自分のジョブ（新しい順）。続きは `next_cursor` を `cursor` に渡す。"""
    q = select(Job).where(Job.user_id == user.id)
    if status:
        try:
            statuses = [JobStatus(s.strip()) for s in status.split(",") if s.strip()]
        except ValueError:
            raise _invalid("status", f"status が正しくありません: {status}") from None
        q = q.where(Job.status.in_(statuses))
    if kind:
        try:
            kinds = [JobKind(s.strip()) for s in kind.split(",") if s.strip()]
        except ValueError:
            raise _invalid("kind", f"kind が正しくありません: {kind}") from None
        q = q.where(Job.kind.in_(kinds))
    if cursor:
        at, jid = _decode_cursor(cursor)
        q = q.where(or_(Job.created_at < at, and_(Job.created_at == at, Job.id < jid)))
    q = q.order_by(Job.created_at.desc(), Job.id.desc()).limit(limit + 1)
    jobs = (await db.scalars(q)).all()
    more = len(jobs) > limit
    jobs = jobs[:limit]
    images = await images_by_job(db, [j.id for j in jobs])
    snapshot = await load_queue(db) if any(j.status in ACTIVE_JOB_STATUSES for j in jobs) else None
    items = [
        JobOut.of(j, images[j.id], snapshot.position(j.id) if snapshot else None) for j in jobs
    ]
    return JobList(items=items, next_cursor=_encode_cursor(jobs[-1]) if more else None)


@router.get("/queue")
async def get_queue(user: CurrentUser, db: DbSession) -> QueueOut:
    """サーバー全体の行列。他人のジョブは kind・status・eta_seconds だけ（job_id は null）。"""
    return (await load_queue(db)).out(user.id)


@router.get("/events")
async def events(request: Request, user: CurrentUser) -> EventSourceResponse:
    """SSE。接続したらまず `queue`（行列）と、自分の待ち・実行中のジョブの `job` を 1 度ずつ送る。

    以降は `job`（自分のジョブの変化）と `queue`（行列の変化）。data はどちらも JSON。
    """
    bus = request.app.state.events
    database = get_database(request)
    user_id = user.id

    async def stream() -> AsyncIterator[ServerSentEvent]:
        # 先に購読してから現在の状態を読む（間の変化を取りこぼさない）
        sub = bus.subscribe(user_id)
        try:
            async with database.session() as s:
                snapshot = await load_queue(s)
                yield _sse("queue", snapshot.render(user_id))
                active = (
                    await s.scalars(
                        select(Job)
                        .where(Job.user_id == user_id, Job.status.in_(ACTIVE_JOB_STATUSES))
                        .order_by(Job.created_at)
                    )
                ).all()
                for job in active:
                    out = await job_out(s, job, snapshot)
                    yield _sse("job", out.model_dump(mode="json"))
            while True:
                ev = await sub.get()
                if ev is None:
                    return
                yield _sse(ev.event, ev.data)
        finally:
            bus.unsubscribe(sub)

    return EventSourceResponse(
        stream(),
        ping=SSE_PING_SECONDS,
        headers={"Cache-Control": "no-cache, no-transform", "X-Accel-Buffering": "no"},
    )


def _sse(event: str, data: dict) -> ServerSentEvent:
    return ServerSentEvent(data=json.dumps(data, ensure_ascii=False), event=event)


@router.get("/{job_id}")
async def get_job(job_id: uuid.UUID, user: CurrentUser, db: DbSession) -> JobOut:
    return await job_out(db, await get_own_job(db, user, job_id))
