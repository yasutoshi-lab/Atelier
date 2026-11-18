"""画像の保存・読み出し・JSON の形。ライブラリの一覧・検索・系譜は `app/service/library.py`。"""

from __future__ import annotations

import asyncio
import hashlib
import uuid
from collections.abc import Sequence
from datetime import UTC, datetime
from pathlib import Path

from pydantic import BaseModel
from qwen_image_core import RefImage
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import ApiError
from app.db.base import new_id
from app.db.enums import ImageKind
from app.db.models import Image, User
from app.files.store import FileStore, StoredImage, normalize_upload
from app.service.server import model_display


class ImageOut(BaseModel):
    """画像の JSON（`GET /api/images/{id}`・ジョブの `images`・アップロードの応答）。"""

    id: uuid.UUID
    kind: ImageKind
    job_id: uuid.UUID | None
    width: int
    height: int
    format: str
    bytes: int
    sha256: str
    seed: int | None
    index_in_job: int | None
    seconds: float | None
    prompt: str | None
    prompt_ja: str | None
    negative_prompt: str | None
    size: str | None
    steps: int | None
    cfg_scale: float | None
    # 編集の結果だけ（whole / mark と、利用者の指示。送ったプロンプトは prompt）
    edit_method: str | None = None
    edit_instruction: str | None = None
    # 作ったモデル（#92 より前の画像とアップロード・印は null）。model_label は表示用の名前
    model: str | None = None
    model_type: str | None = None
    model_label: str | None = None
    # 動画の長さ（秒。kind=video だけ。#160）
    duration: float | None = None
    # 編集の元（系譜）
    parent_image_id: uuid.UUID | None
    favorite: bool
    created_at: datetime
    file_url: str
    thumb_url: str

    @classmethod
    def of(cls, image: Image) -> ImageOut:
        return cls(
            id=image.id,
            kind=image.kind,
            job_id=image.job_id,
            width=image.width,
            height=image.height,
            format=image.format,
            bytes=image.bytes,
            sha256=image.sha256,
            seed=image.seed,
            index_in_job=image.index_in_job,
            seconds=image.seconds,
            prompt=image.prompt,
            prompt_ja=image.prompt_ja,
            negative_prompt=image.negative_prompt,
            size=image.size,
            steps=image.steps,
            cfg_scale=image.cfg_scale,
            edit_method=image.edit_method,
            edit_instruction=image.edit_instruction,
            model=image.model,
            model_type=image.model_type,
            model_label=model_display(image.model, image.model_type),
            duration=image.duration,
            parent_image_id=image.parent_image_id,
            favorite=image.favorite,
            created_at=image.created_at,
            file_url=f"/api/images/{image.id}/file",
            thumb_url=f"/api/images/{image.id}/thumb",
        )


async def get_own_image(db: AsyncSession, user: User, image_id: uuid.UUID) -> Image:
    """自分の（消していない）画像。他人の画像・無い画像は同じ 404。"""
    image = await db.get(Image, image_id)
    if image is None or image.user_id != user.id or image.deleted_at is not None:
        raise ApiError.not_found("画像が見つかりません")
    return image


async def get_own_images_for(
    db: AsyncSession, user_id: uuid.UUID, image_ids: Sequence[uuid.UUID]
) -> list[Image]:
    """利用者の（消していない）画像を渡した順に返す。

    Raises:
        LookupError: 1 つでも無い（args[0] に無い id の一覧）。
    """
    if not image_ids:
        return []
    rows = (
        await db.scalars(
            select(Image).where(
                Image.id.in_(image_ids), Image.user_id == user_id, Image.deleted_at.is_(None)
            )
        )
    ).all()
    by_id = {img.id: img for img in rows}
    missing = [i for i in image_ids if i not in by_id]
    if missing:
        raise LookupError(missing)
    return [by_id[i] for i in image_ids]


async def get_own_images(
    db: AsyncSession, user: User, image_ids: Sequence[uuid.UUID]
) -> list[Image]:
    """渡した順に返す。1 つでも無ければ 404（どれが無いかは error.missing に入れる）。

    参考画像・説明文の画像に使うので、動画（#160）は 422。
    """
    try:
        images = await get_own_images_for(db, user.id, image_ids)
    except LookupError as e:
        missing = [str(i) for i in e.args[0]]
        raise ApiError(
            404, "not_found", "参考画像が見つかりません", extra={"missing": missing}
        ) from None
    if any(i.kind == ImageKind.VIDEO for i in images):
        raise ApiError(422, "invalid", "動画は参考画像・説明文の画像に使えません")
    return images


async def save_upload(db: AsyncSession, store: FileStore, user: User, data: bytes) -> Image:
    """アップロード 1 枚を正規化して data/uploads/ と images（kind=uploaded）に置く。

    同じ利用者が同じ内容を上げたら、既にある行を返す（消してあれば戻す）。flush まで行う。

    Raises:
        ApiError: 422 invalid_image（開けない・大きすぎる）。
    """
    try:
        stored: StoredImage = await asyncio.to_thread(normalize_upload, data)
    except ValueError as e:
        raise ApiError(422, "invalid_image", str(e)) from None

    existing = await _find_upload(db, user.id, stored.sha256)
    if existing is not None:
        existing.deleted_at = None
        return existing

    rel = store.upload_rel(stored.sha256, stored.ext)
    await asyncio.to_thread(store.write_if_missing, rel, stored.data)
    image_id = new_id()
    thumb = await asyncio.to_thread(store.save_thumb, image_id, stored.data)
    image = Image(
        id=image_id,
        user_id=user.id,
        kind=ImageKind.UPLOADED,
        path=rel,
        thumb_path=thumb,
        sha256=stored.sha256,
        width=stored.width,
        height=stored.height,
        format=stored.format,
        bytes=len(stored.data),
    )
    try:
        async with db.begin_nested():
            db.add(image)
    except IntegrityError:
        # 同じ内容を同時に上げた（uq_images_user_id_sha256_uploaded）
        existing = await _find_upload(db, user.id, stored.sha256)
        if existing is None:
            raise
        existing.deleted_at = None
        return existing
    return image


async def save_mark(
    db: AsyncSession, store: FileStore, user: User, png: bytes, width: int, height: int
) -> Image:
    """編集の印（`app.service.edit.normalize_mark` の結果）を data/marks/ と images（kind=mark）に
    置く。job_id はジョブを作ってから呼び出し側が入れる。flush まで行う。"""
    image_id = new_id()
    rel = store.mark_rel(image_id)
    await asyncio.to_thread(store.write, rel, png)
    thumb = await asyncio.to_thread(store.save_thumb, image_id, png)
    image = Image(
        id=image_id,
        user_id=user.id,
        kind=ImageKind.MARK,
        path=rel,
        thumb_path=thumb,
        sha256=hashlib.sha256(png).hexdigest(),
        width=width,
        height=height,
        format="png",
        bytes=len(png),
    )
    db.add(image)
    await db.flush()
    return image


async def _find_upload(db: AsyncSession, user_id: uuid.UUID, sha256: str) -> Image | None:
    return await db.scalar(
        select(Image).where(
            Image.user_id == user_id, Image.sha256 == sha256, Image.kind == ImageKind.UPLOADED
        )
    )


def to_ref_images(store: FileStore, images: Sequence[Image]) -> list[RefImage]:
    """vLLM に送る参考画像（同期。to_thread で呼ぶ）。順番は渡した順。"""
    refs = []
    for img in images:
        data = store.read(img.path)
        refs.append(
            RefImage(
                path=Path(img.path),
                data=data,
                sha256=img.sha256,
                width=img.width,
                height=img.height,
                suffix=Path(img.path).suffix,
            )
        )
    return refs


def utcnow() -> datetime:
    return datetime.now(UTC)
