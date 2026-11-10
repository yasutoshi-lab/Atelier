"""削除（#70）: 画像 1 枚と、リクエスト（ジョブ）1 件。実体のファイルも消す。

- **画像** は行を残して `deleted_at` を立てる（論理削除）。利用量（`app.service.usage`）は
  消した画像も数えるので、行を消すと「消せば枠が戻る」になってしまうため。
  実体（`path`）と縮小版（`thumb_path`）のファイルは消し、その画像の説明文（descriptions）の行も消す
- **リクエスト** はジョブの行を消す。消すものは次のとおり
  - そのジョブが作った画像（生成・編集の結果と、編集の印）
  - そのジョブの説明文・訳文の行
  - 入力（参考画像・編集の元画像・説明の対象）のうち、ほかで使っていない「アップロード」と「印」。
    お気に入りにしたものは残す。生成・編集した画像（ほかのリクエストの結果）は入力に使っていても残す
- 待ち・実行中のジョブは消せない（409 `job_active`。先に取り消す）
- ファイルは DB を commit したあとに消す（`remove_files`）。アップロードは内容で名前を付けていて
  （`uploads/<sha256>`）、ほかの利用者の行と同じファイルを指すことがあるので、消していない行が指していれば残す
"""

from __future__ import annotations

import asyncio
import logging
import uuid
from collections.abc import Iterable, Sequence

from sqlalchemy import delete, or_, select, true
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import ApiError
from app.db.enums import ACTIVE_JOB_STATUSES, ImageKind
from app.db.models import Description, Image, ImageRef, Job, Translation
from app.files.store import FileStore
from app.service.images import utcnow

logger = logging.getLogger(__name__)

# リクエストを消すときに、入力から一緒に消してよい種類（ほかのリクエストの結果は残す）
_INPUT_KINDS = (ImageKind.UPLOADED, ImageKind.MARK)


async def delete_images(db: AsyncSession, images: Sequence[Image]) -> list[str]:
    """画像を論理削除し、説明文の行を消す。flush まで行う。

    Returns:
        list[str]: commit のあとに消すファイル（DATA_DIR からの相対パス）。消していない別の行が
        同じファイルを指していれば含めない。
    """
    if not images:
        return []
    now = utcnow()
    ids = [i.id for i in images]
    for image in images:
        image.deleted_at = now
    await db.execute(delete(Description).where(Description.image_id.in_(ids)))
    await db.flush()
    paths = {p for i in images for p in (i.path, i.thumb_path) if p}
    if not paths:
        return []
    # 消していない行が指すファイルは残す（同じ内容のアップロードを、ほかの利用者も持っている）
    still = set(
        (
            await db.scalars(
                select(Image.path).where(Image.path.in_(paths), Image.deleted_at.is_(None))
            )
        ).all()
    ) | set(
        (
            await db.scalars(
                select(Image.thumb_path).where(
                    Image.thumb_path.in_(paths), Image.deleted_at.is_(None)
                )
            )
        ).all()
    )
    return sorted(paths - still)


async def _used_elsewhere(
    db: AsyncSession, job: Job, candidates: Sequence[Image], dropping: set[uuid.UUID]
) -> set[uuid.UUID]:
    """入力の候補のうち、このジョブの外で使っているもの（ほかのジョブの入力・編集の子・参考画像の記録）。"""
    ids = [c.id for c in candidates]
    if not ids:
        return set()
    used: set[uuid.UUID] = set()
    others = (
        await db.execute(
            select(Job.ref_image_ids, Job.source_image_id, Job.mark_image_id).where(
                Job.id != job.id,
                or_(
                    Job.ref_image_ids.overlap(ids),
                    Job.source_image_id.in_(ids),
                    Job.mark_image_id.in_(ids),
                ),
            )
        )
    ).all()
    for refs, source, mark in others:
        used.update(set(refs or []) | {source, mark})
    children = await db.scalars(
        select(Image.parent_image_id).where(
            Image.parent_image_id.in_(ids),
            Image.deleted_at.is_(None),
            Image.id.not_in(dropping) if dropping else true(),
        )
    )
    used.update(children.all())
    refs = await db.scalars(
        select(ImageRef.ref_image_id)
        .join(Image, Image.id == ImageRef.image_id)
        .where(
            ImageRef.ref_image_id.in_(ids),
            Image.deleted_at.is_(None),
            Image.id.not_in(dropping) if dropping else true(),
        )
    )
    used.update(refs.all())
    return used & set(ids)


async def delete_job(db: AsyncSession, job: Job) -> tuple[list[str], int]:
    """リクエスト（ジョブ）を消す。flush まで行う（commit は呼んだ側）。

    Returns:
        tuple[list[str], int]: commit のあとに消すファイルと、消した画像の数（結果と入力）。

    Raises:
        ApiError: 409 job_active（待ち・実行中）。
    """
    if job.status in ACTIVE_JOB_STATUSES:
        raise ApiError(
            409, "job_active", "待ち・実行中のリクエストは消せません。先に取り消してください"
        )
    outputs = list(
        (
            await db.scalars(
                select(Image).where(Image.job_id == job.id, Image.deleted_at.is_(None))
            )
        ).all()
    )
    dropping = {i.id for i in outputs}
    input_ids = {*(job.ref_image_ids or []), job.source_image_id, job.mark_image_id} - {None}
    candidates = []
    if input_ids:
        candidates = list(
            (
                await db.scalars(
                    select(Image).where(
                        Image.id.in_(input_ids),
                        Image.user_id == job.user_id,
                        Image.deleted_at.is_(None),
                        Image.kind.in_(_INPUT_KINDS),
                        Image.favorite.is_(False),
                        Image.id.not_in(dropping) if dropping else true(),
                    )
                )
            ).all()
        )
    keep = await _used_elsewhere(db, job, candidates, dropping)
    inputs = [c for c in candidates if c.id not in keep]
    files = await delete_images(db, outputs + inputs)
    await db.execute(delete(Description).where(Description.job_id == job.id))
    await db.execute(delete(Translation).where(Translation.job_id == job.id))
    await db.delete(job)
    await db.flush()
    return files, len(outputs) + len(inputs)


async def remove_files(store: FileStore, rels: Iterable[str]) -> int:
    """ファイルを消す（無ければ飛ばす）。消せなかったものはログに残し、続ける。消した数を返す。"""

    def _remove() -> int:
        n = 0
        for rel in rels:
            try:
                path = store.abspath(rel)
                if path.is_file():
                    path.unlink()
                    n += 1
            except (OSError, ValueError) as e:
                logger.warning("ファイルを消せませんでした: %s（%s）", rel, e)
        return n

    return await asyncio.to_thread(_remove)
