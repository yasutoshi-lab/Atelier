"""画像（Phase 3 の最小限: アップロード・1 件の情報・実体・縮小版）。

一覧・検索・削除・お気に入り・系譜は Phase 4。自分の画像だけを返す（他人の画像は 404）。
"""

import asyncio
import uuid
from typing import Annotated

from fastapi import APIRouter, File, Request, UploadFile
from fastapi.responses import FileResponse
from pydantic import BaseModel
from qwen_image_core import MAX_REF_IMAGES

from app.core.deps import CurrentUser, DbSession
from app.core.errors import ApiError
from app.files.store import (
    MAX_UPLOAD_BYTES,
    FileStore,
    media_type,
    thumb_media_type,
)
from app.service.images import ImageOut, get_own_image, save_upload

router = APIRouter(prefix="/api/images", tags=["images"])

# 実体は内容が変わらない（id ごとに 1 つ）ので長く持たせる。他人には見せないので private
_CACHE = "private, max-age=31536000, immutable"


def get_store(request: Request) -> FileStore:
    return FileStore(request.app.state.settings.DATA_DIR)


async def read_upload(file: UploadFile) -> bytes:
    """1 枚を読む（上限を越えたら 413 too_large）。"""
    data = await file.read(MAX_UPLOAD_BYTES + 1)
    if len(data) > MAX_UPLOAD_BYTES:
        raise ApiError(
            413, "too_large", f"画像は 1 枚 {MAX_UPLOAD_BYTES // (1024 * 1024)} MB までです"
        )
    if not data:
        raise ApiError(422, "invalid_image", "空のファイルです")
    return data


class UploadOut(BaseModel):
    images: list[ImageOut]


@router.post("/upload", status_code=201)
async def upload(
    request: Request,
    user: CurrentUser,
    db: DbSession,
    images: Annotated[list[UploadFile], File(alias="images[]")],
) -> UploadOut:
    """参考画像・説明の画像のアップロード（multipart の `images[]`、1〜4 枚）。

    中身（Pillow が開けるか）で判定し、HEIC と EXIF の回転は変換する。
    同じ内容をもう一度上げると、前の画像（同じ id）を返す。
    """
    if not 1 <= len(images) <= MAX_REF_IMAGES:
        raise ApiError(422, "too_many_images", f"画像は {MAX_REF_IMAGES} 枚までです")
    store = get_store(request)
    out = []
    for f in images:
        data = await read_upload(f)
        out.append(await save_upload(db, store, user, data))
    await db.flush()
    return UploadOut(images=[ImageOut.of(i) for i in out])


@router.get("/{image_id}")
async def get_image(image_id: uuid.UUID, user: CurrentUser, db: DbSession) -> ImageOut:
    return ImageOut.of(await get_own_image(db, user, image_id))


@router.get("/{image_id}/file")
async def get_file(
    request: Request, image_id: uuid.UUID, user: CurrentUser, db: DbSession, download: bool = False
) -> FileResponse:
    """画像の実体。`?download=1` で保存（attachment）、既定は表示（inline）。"""
    image = await get_own_image(db, user, image_id)
    path = get_store(request).abspath(image.path)
    if not await asyncio.to_thread(path.is_file):
        raise ApiError.not_found("画像のファイルが見つかりません")
    name = f"atelier-{image.id}{path.suffix}"
    return FileResponse(
        path,
        media_type=media_type(image.format),
        filename=name,
        content_disposition_type="attachment" if download else "inline",
        headers={"Cache-Control": _CACHE},
    )


@router.get("/{image_id}/thumb")
async def get_thumb(
    request: Request, image_id: uuid.UUID, user: CurrentUser, db: DbSession
) -> FileResponse:
    """縮小版（長辺 512 の WEBP。無ければ JPEG）。作れていなければ実体を返す。"""
    image = await get_own_image(db, user, image_id)
    store = get_store(request)
    if image.thumb_path and await asyncio.to_thread(store.exists, image.thumb_path):
        path, mt = store.abspath(image.thumb_path), thumb_media_type()
    else:
        path, mt = store.abspath(image.path), media_type(image.format)
        if not await asyncio.to_thread(path.is_file):
            raise ApiError.not_found("画像のファイルが見つかりません")
    return FileResponse(path, media_type=mt, headers={"Cache-Control": _CACHE})
