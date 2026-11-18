"""ライブラリ（設計 7 節・#33 の 5.5 節）: 一覧・検索・絞り込み・詳細・説明文・系譜。

一覧に出す画像:
    既定は生成（generated）・編集（edited）・動画（video。#160）。アップロード（uploaded）は `kind=uploaded` を
    指定したときだけ出す（参考画像・説明の画像の選び直しに使う）。印（mark）は出さない
    （編集の結果の詳細から `mark_image_id` で見る）。
検索: `q` は `prompt ILIKE '%q%' OR prompt_ja ILIKE '%q%'`（gin_trgm_ops の索引が効く形）。
並び: 新しい順。カーソルは (created_at, id)。
リクエスト: 同じジョブ（1 回のリクエスト）の画像を 1 つにまとめた一覧（`list_requests`）。絞り込みは
    画像の一覧と同じで、合う画像が 1 枚でもあるジョブを、合う画像のうち新しいものの順に並べる。
    カーソルは (その日時, job_id)。フォルダの中身は画像の一覧を `job_id` で絞る
"""

from __future__ import annotations

import base64
import uuid
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime
from typing import Any

from pydantic import BaseModel
from sqlalchemy import and_, func, or_, select
from sqlalchemy.dialects.postgresql import distinct_on
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.enums import ImageKind, JobKind
from app.db.models import Description, Image, ImageRef, Job, User
from app.service.images import ImageOut

LIBRARY_KINDS = (ImageKind.GENERATED, ImageKind.EDITED, ImageKind.VIDEO)
LISTABLE_KINDS = (ImageKind.GENERATED, ImageKind.EDITED, ImageKind.UPLOADED, ImageKind.VIDEO)
EXCERPT_CHARS = 120
# リクエストの一覧で、1 件に付ける縮小版の数
REQUEST_COVERS = 4


# ---------------------------------------------------------------- JSON の形


class ImageListItem(BaseModel):
    """一覧の 1 件（縮小版の URL だけ。実体は詳細の `file_url`）。"""

    id: uuid.UUID
    kind: ImageKind
    width: int
    height: int
    size: str | None
    seed: int | None
    prompt: str | None
    prompt_ja: str | None
    edit_method: str | None
    parent_image_id: uuid.UUID | None
    favorite: bool
    created_at: datetime
    thumb_url: str
    # 動画の長さ（秒。kind=video だけ。#160）
    duration: float | None = None
    # 説明文の件数と、いちばん新しい説明文の先頭（EXCERPT_CHARS 字）
    description_count: int
    description_excerpt: str | None

    @classmethod
    def of(cls, image: Image, summary: DescriptionSummary | None = None) -> ImageListItem:
        return cls(
            id=image.id,
            kind=image.kind,
            width=image.width,
            height=image.height,
            size=image.size,
            seed=image.seed,
            prompt=image.prompt,
            prompt_ja=image.prompt_ja,
            edit_method=image.edit_method,
            parent_image_id=image.parent_image_id,
            favorite=image.favorite,
            created_at=image.created_at,
            thumb_url=f"/api/images/{image.id}/thumb",
            duration=image.duration,
            description_count=summary.count if summary else 0,
            description_excerpt=summary.excerpt if summary else None,
        )


class ImageList(BaseModel):
    items: list[ImageListItem]
    next_cursor: str | None


class RequestCover(BaseModel):
    id: uuid.UUID
    width: int
    height: int
    thumb_url: str


class RequestItem(BaseModel):
    """リクエスト（1 つのジョブ）の 1 件。数と縮小版は、絞り込みに合う画像だけで数える。"""

    job_id: uuid.UUID
    kind: JobKind
    prompt: str | None
    prompt_ja: str | None
    size: str | None
    count: int
    favorite_count: int
    created_at: datetime  # ジョブを受け付けた日時
    latest_at: datetime  # 合う画像のうち、いちばん新しい画像の日時（並びとカーソル）
    covers: list[RequestCover]  # 先頭の REQUEST_COVERS 枚（ジョブの中の順）


class RequestList(BaseModel):
    items: list[RequestItem]
    next_cursor: str | None


class DescriptionOut(BaseModel):
    id: uuid.UUID
    image_id: uuid.UUID
    job_id: uuid.UUID | None
    # 同じジョブで一緒に渡した画像（渡した順。1 枚なら [image_id]）。
    # 説明文はこの全部についての 1 つの文
    image_ids: list[uuid.UUID]
    prompt: str | None
    text: str
    max_tokens: int | None
    temperature: float | None
    truncated: bool
    usage: dict[str, Any] | None
    created_at: datetime


class ImageDetail(ImageOut):
    """`GET /api/images/{id}`。ImageOut に、参考画像・印・説明文を足したもの。"""

    ref_image_ids: list[uuid.UUID] = []
    mark_image_id: uuid.UUID | None = None
    descriptions: list[DescriptionOut] = []


class LineageOut(BaseModel):
    """`GET /api/images/{id}/lineage`。親（編集の元）と子（この画像を元にした編集）。

    消した画像・他人の画像は出さない（親が消してあれば parent は null で、
    `image.parent_image_id` は残る）。
    """

    image: ImageListItem
    parent: ImageListItem | None
    children: list[ImageListItem]


# ---------------------------------------------------------------- カーソル


def encode_cursor(image: Image) -> str:
    return _encode_at_id(image.created_at, image.id)


def _encode_at_id(at: datetime, id_: uuid.UUID) -> str:
    raw = f"{at.isoformat()}|{id_}"
    return base64.urlsafe_b64encode(raw.encode()).decode().rstrip("=")


def decode_cursor(cursor: str) -> tuple[datetime, uuid.UUID]:
    """Raises: ValueError（形が違う）。"""
    raw = base64.urlsafe_b64decode(cursor + "=" * (-len(cursor) % 4)).decode()
    at, _, iid = raw.partition("|")
    return datetime.fromisoformat(at), uuid.UUID(iid)


# ---------------------------------------------------------------- 説明文


@dataclass(frozen=True)
class DescriptionSummary:
    count: int
    excerpt: str | None


def _excerpt(text: str) -> str:
    text = " ".join(text.split())
    return text if len(text) <= EXCERPT_CHARS else text[: EXCERPT_CHARS - 1] + "…"


async def description_summaries(
    db: AsyncSession, image_ids: Sequence[uuid.UUID]
) -> dict[uuid.UUID, DescriptionSummary]:
    if not image_ids:
        return {}
    counts = dict(
        (
            await db.execute(
                select(Description.image_id, func.count())
                .where(Description.image_id.in_(image_ids))
                .group_by(Description.image_id)
            )
        ).all()
    )
    if not counts:
        return {}
    latest = dict(
        (
            await db.execute(
                select(Description.image_id, Description.text)
                .where(Description.image_id.in_(list(counts)))
                .ext(distinct_on(Description.image_id))
                .order_by(
                    Description.image_id, Description.created_at.desc(), Description.id.desc()
                )
            )
        ).all()
    )
    return {
        iid: DescriptionSummary(n, _excerpt(latest[iid]) if iid in latest else None)
        for iid, n in counts.items()
    }


async def descriptions_of(db: AsyncSession, image_id: uuid.UUID) -> list[DescriptionOut]:
    """画像の説明文（新しい順）。"""
    rows = (
        await db.scalars(
            select(Description)
            .where(Description.image_id == image_id)
            .order_by(Description.created_at.desc(), Description.id.desc())
        )
    ).all()
    job_ids = {d.job_id for d in rows if d.job_id}
    groups: dict[uuid.UUID, list[uuid.UUID]] = {}
    if job_ids:
        for jid, refs in (
            await db.execute(select(Job.id, Job.ref_image_ids).where(Job.id.in_(job_ids)))
        ).all():
            groups[jid] = list(refs or [])
    return [description_out(d, groups.get(d.job_id) if d.job_id else None) for d in rows]


def description_out(d: Description, group: list[uuid.UUID] | None = None) -> DescriptionOut:
    return DescriptionOut(
        id=d.id,
        image_id=d.image_id,
        job_id=d.job_id,
        image_ids=group or [d.image_id],
        prompt=d.prompt,
        text=d.text,
        max_tokens=d.max_tokens,
        temperature=d.temperature,
        truncated=d.truncated,
        usage=d.usage,
        created_at=d.created_at,
    )


# ---------------------------------------------------------------- 一覧


def _like_pattern(q: str) -> str:
    escaped = q.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
    return f"%{escaped}%"


@dataclass
class ImageFilter:
    q: str | None = None
    kinds: Sequence[ImageKind] = LIBRARY_KINDS
    from_at: datetime | None = None  # これ以降（含む）
    to_at: datetime | None = None  # これより前（含まない）
    size: str | None = None
    favorite: bool | None = None
    # 1 つのリクエスト（ジョブ）の画像だけ（ライブラリのフォルダの中身）
    job_id: uuid.UUID | None = None
    cursor: tuple[datetime, uuid.UUID] | None = None
    limit: int = 40


def _conditions(user: User, f: ImageFilter) -> list[Any]:
    """一覧とリクエストの一覧で共通の絞り込み（カーソルは除く）。"""
    conds: list[Any] = [
        Image.user_id == user.id,
        Image.deleted_at.is_(None),
        Image.kind.in_(list(f.kinds)),
    ]
    if f.q:
        pattern = _like_pattern(f.q)
        conds.append(
            or_(
                Image.prompt.ilike(pattern, escape="\\"),
                Image.prompt_ja.ilike(pattern, escape="\\"),
            )
        )
    if f.from_at is not None:
        conds.append(Image.created_at >= f.from_at)
    if f.to_at is not None:
        conds.append(Image.created_at < f.to_at)
    if f.size:
        conds.append(Image.size == f.size)
    if f.favorite is not None:
        conds.append(Image.favorite.is_(f.favorite))
    if f.job_id is not None:
        conds.append(Image.job_id == f.job_id)
    return conds


async def list_images(db: AsyncSession, user: User, f: ImageFilter) -> ImageList:
    q = select(Image).where(*_conditions(user, f))
    if f.cursor is not None:
        at, iid = f.cursor
        q = q.where(or_(Image.created_at < at, and_(Image.created_at == at, Image.id < iid)))
    q = q.order_by(Image.created_at.desc(), Image.id.desc()).limit(f.limit + 1)
    rows = (await db.scalars(q)).all()
    more = len(rows) > f.limit
    rows = rows[: f.limit]
    summaries = await description_summaries(db, [r.id for r in rows])
    return ImageList(
        items=[ImageListItem.of(r, summaries.get(r.id)) for r in rows],
        next_cursor=encode_cursor(rows[-1]) if more else None,
    )


async def list_requests(db: AsyncSession, user: User, f: ImageFilter) -> RequestList:
    """リクエスト（ジョブ）ごとにまとめた一覧。合う画像が無いジョブは出さない。"""
    conds = [*_conditions(user, f), Image.job_id.is_not(None)]
    agg = (
        select(
            Image.job_id.label("job_id"),
            func.count().label("n"),
            func.count().filter(Image.favorite.is_(True)).label("fav"),
            func.max(Image.created_at).label("latest"),
        )
        .where(*conds)
        .group_by(Image.job_id)
        .subquery()
    )
    q = select(agg.c.job_id, agg.c.n, agg.c.fav, agg.c.latest)
    if f.cursor is not None:
        at, jid = f.cursor
        q = q.where(or_(agg.c.latest < at, and_(agg.c.latest == at, agg.c.job_id < jid)))
    q = q.order_by(agg.c.latest.desc(), agg.c.job_id.desc()).limit(f.limit + 1)
    groups = (await db.execute(q)).all()
    more = len(groups) > f.limit
    groups = groups[: f.limit]
    ids = [g.job_id for g in groups]
    if not ids:
        return RequestList(items=[], next_cursor=None)

    jobs = {j.id: j for j in (await db.scalars(select(Job).where(Job.id.in_(ids)))).all()}
    # 縮小版: ジョブごとに、ジョブの中の順で先頭の REQUEST_COVERS 枚
    rn = (
        func.row_number()
        .over(
            partition_by=Image.job_id,
            order_by=(Image.index_in_job.asc().nulls_last(), Image.created_at, Image.id),
        )
        .label("rn")
    )
    ranked = select(Image, rn).where(*conds, Image.job_id.in_(ids)).subquery()
    cover_rows = (
        await db.execute(select(ranked).where(ranked.c.rn <= REQUEST_COVERS).order_by(ranked.c.rn))
    ).all()
    covers: dict[uuid.UUID, list[RequestCover]] = {}
    first: dict[uuid.UUID, Any] = {}
    for r in cover_rows:
        first.setdefault(r.job_id, r)
        covers.setdefault(r.job_id, []).append(
            RequestCover(
                id=r.id, width=r.width, height=r.height, thumb_url=f"/api/images/{r.id}/thumb"
            )
        )

    items = []
    for g in groups:
        job = jobs.get(g.job_id)
        head = first.get(g.job_id)
        params = (job.params if job else None) or {}
        items.append(
            RequestItem(
                job_id=g.job_id,
                kind=job.kind if job else JobKind.GENERATE,
                prompt=head.prompt if head else params.get("prompt"),
                prompt_ja=head.prompt_ja if head else params.get("prompt_ja"),
                size=head.size if head else params.get("size"),
                count=g.n,
                favorite_count=g.fav,
                created_at=job.created_at if job else g.latest,
                latest_at=g.latest,
                covers=covers.get(g.job_id, []),
            )
        )
    last = groups[-1]
    return RequestList(
        items=items, next_cursor=_encode_at_id(last.latest, last.job_id) if more else None
    )


# ---------------------------------------------------------------- 詳細・系譜


async def image_detail(db: AsyncSession, image: Image) -> ImageDetail:
    refs = (
        await db.scalars(
            select(ImageRef.ref_image_id)
            .where(ImageRef.image_id == image.id)
            .order_by(ImageRef.position)
        )
    ).all()
    mark_id = None
    if image.job_id is not None and image.kind == ImageKind.EDITED:
        mark_id = await db.scalar(
            select(Job.mark_image_id).where(Job.id == image.job_id, Job.kind == JobKind.EDIT)
        )
    base = ImageOut.of(image).model_dump()
    return ImageDetail(
        **base,
        ref_image_ids=list(refs),
        mark_image_id=mark_id,
        descriptions=await descriptions_of(db, image.id),
    )


async def lineage(db: AsyncSession, user: User, image: Image) -> LineageOut:
    visible = and_(
        Image.user_id == user.id, Image.deleted_at.is_(None), Image.kind != ImageKind.MARK
    )
    parent = None
    if image.parent_image_id is not None:
        parent = await db.scalar(select(Image).where(Image.id == image.parent_image_id, visible))
    children = (
        await db.scalars(
            select(Image)
            .where(Image.parent_image_id == image.id, visible)
            .order_by(Image.created_at, Image.id)
        )
    ).all()
    all_ids = [image.id, *([parent.id] if parent else []), *(c.id for c in children)]
    summaries = await description_summaries(db, all_ids)
    return LineageOut(
        image=ImageListItem.of(image, summaries.get(image.id)),
        parent=ImageListItem.of(parent, summaries.get(parent.id)) if parent else None,
        children=[ImageListItem.of(c, summaries.get(c.id)) for c in children],
    )
