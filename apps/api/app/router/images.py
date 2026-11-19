"""画像とライブラリ（設計 5.5 節・7 節）。自分の画像だけを返す（他人の画像・消した画像は 404）。

POST   /api/images/upload          アップロード（1〜4 枚）
GET    /api/images                 ライブラリの一覧（検索・絞り込み・カーソル）
GET    /api/images/{id}            詳細（参考画像・印・説明文つき）
PATCH  /api/images/{id}            お気に入り {"favorite": true}
DELETE /api/images/{id}            論理削除（204）
GET    /api/images/{id}/lineage    編集の系譜（親と子）
GET    /api/images/{id}/file       実体（?download=1 で保存。動画は ?audio=0 で音声を外す）
GET    /api/images/{id}/thumb      縮小版
"""

import asyncio
import uuid
from datetime import UTC, date, datetime, timedelta
from typing import Annotated

from fastapi import APIRouter, File, Query, Request, Response, UploadFile
from fastapi.responses import FileResponse
from pydantic import BaseModel
from qwen_image_core import MAX_REF_IMAGES, parse_size

from app.core.deps import CurrentUser, DbSession
from app.core.errors import ApiError
from app.db.enums import ImageKind
from app.files.store import (
    MAX_UPLOAD_BYTES,
    FileStore,
    media_type,
    thumb_media_type,
)
from app.files.video_concat import strip_audio
from app.service.delete import delete_images, remove_files
from app.service.images import ImageOut, get_own_image, save_upload
from app.service.library import (
    LISTABLE_KINDS,
    ImageDetail,
    ImageFilter,
    ImageList,
    LineageOut,
    RequestList,
    decode_cursor,
    image_detail,
    lineage,
    list_images,
    list_requests,
)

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


def _invalid(field: str, message: str) -> ApiError:
    return ApiError(
        422, "invalid", message, extra={"fields": [{"loc": [field], "message": message}]}
    )


def _parse_when(value: str, field: str, *, end: bool) -> datetime:
    """`YYYY-MM-DD`（UTC の日付。to はその日を含む）か ISO 8601 の日時（時差なしは UTC）。"""
    value = value.strip()
    try:
        if len(value) == 10:
            d = date.fromisoformat(value)
            at = datetime(d.year, d.month, d.day, tzinfo=UTC)
            return at + timedelta(days=1) if end else at
        at = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        raise _invalid(field, f"{field} は YYYY-MM-DD か ISO 8601 の日時です") from None
    return at if at.tzinfo else at.replace(tzinfo=UTC)


def _library_filter(
    *,
    q: str | None,
    kind: str | None,
    from_: str | None,
    to: str | None,
    size: str | None,
    favorite: bool | None,
    cursor: str | None,
    limit: int,
    job_id: uuid.UUID | None = None,
) -> ImageFilter:
    f = ImageFilter(limit=limit, favorite=favorite, job_id=job_id)
    if q and q.strip():
        f.q = q.strip()
    if kind:
        try:
            kinds = [ImageKind(k.strip()) for k in kind.split(",") if k.strip()]
        except ValueError:
            raise _invalid("kind", f"kind が正しくありません: {kind}") from None
        if any(k not in LISTABLE_KINDS for k in kinds):
            raise _invalid("kind", "kind は generated・edited・uploaded・video です")
        if kinds:
            f.kinds = kinds
    if from_:
        f.from_at = _parse_when(from_, "from", end=False)
    if to:
        f.to_at = _parse_when(to, "to", end=True)
    if size and size.strip():
        try:
            w, h = parse_size(size.strip().lower())
        except ValueError as e:
            raise _invalid("size", str(e)) from None
        f.size = f"{w}x{h}"
    if cursor:
        try:
            f.cursor = decode_cursor(cursor)
        except ValueError:
            raise _invalid("cursor", "cursor が正しくありません") from None
    return f


@router.get("")
async def list_library(
    user: CurrentUser,
    db: DbSession,
    q: Annotated[str | None, Query(max_length=200, description="プロンプトの部分一致")] = None,
    kind: Annotated[
        str | None, Query(description="カンマ区切り（generated,edited,uploaded）。既定は生成と編集")
    ] = None,
    from_: Annotated[str | None, Query(alias="from")] = None,
    to: str | None = None,
    size: str | None = None,
    favorite: bool | None = None,
    job_id: Annotated[uuid.UUID | None, Query(description="1 つのリクエストの画像だけ")] = None,
    cursor: str | None = None,
    limit: Annotated[int, Query(ge=1, le=100)] = 40,
) -> ImageList:
    """ライブラリの一覧（新しい順）。続きは `next_cursor` を `cursor` に渡す。

    - `q`: `prompt`（送った英語）か `prompt_ja`（元の日本語）の部分一致（大文字小文字を区別しない）
    - `from` / `to`: `YYYY-MM-DD`（UTC。to はその日を含む）か ISO 8601 の日時（to は含まない）。
      日本時間の日付で絞るなら `2026-11-10T00:00:00+09:00` の形で送る
    - `size`: `1024x1024` の形。`favorite`: true / false
    - `job_id`: そのリクエスト（ジョブ）で作った画像だけ（ライブラリのフォルダの中身）
    - 印（mark）は出さない。アップロードは `kind=uploaded` を指定したときだけ
    """
    f = _library_filter(
        q=q,
        kind=kind,
        from_=from_,
        to=to,
        size=size,
        favorite=favorite,
        cursor=cursor,
        limit=limit,
        job_id=job_id,
    )
    return await list_images(db, user, f)


@router.get("/requests")
async def list_library_requests(
    user: CurrentUser,
    db: DbSession,
    q: Annotated[str | None, Query(max_length=200, description="プロンプトの部分一致")] = None,
    kind: Annotated[str | None, Query(description="カンマ区切り（generated,edited）")] = None,
    from_: Annotated[str | None, Query(alias="from")] = None,
    to: str | None = None,
    size: str | None = None,
    favorite: bool | None = None,
    cursor: str | None = None,
    limit: Annotated[int, Query(ge=1, le=100)] = 40,
) -> RequestList:
    """リクエスト（1 回の生成・編集）ごとにまとめた一覧。絞り込みは `GET /api/images` と同じ。

    合う画像が 1 枚でもあるリクエストを、合う画像のうち新しいものの順に並べる。`count`・`covers` は
    合う画像だけで数える。中身は `GET /api/images?job_id=` で読む。
    """
    f = _library_filter(
        q=q,
        kind=kind,
        from_=from_,
        to=to,
        size=size,
        favorite=favorite,
        cursor=cursor,
        limit=limit,
    )
    if ImageKind.UPLOADED in f.kinds:
        raise _invalid("kind", "リクエストの一覧の kind は generated・edited・video です")
    return await list_requests(db, user, f)


@router.get("/{image_id}")
async def get_image(image_id: uuid.UUID, user: CurrentUser, db: DbSession) -> ImageDetail:
    """1 件の詳細。ImageOut に `ref_image_ids`（渡した順）・`mark_image_id`（印で編集した結果）・
    `descriptions`（説明文。新しい順）を足したもの。"""
    return await image_detail(db, await get_own_image(db, user, image_id))


class ImagePatch(BaseModel):
    favorite: bool


@router.patch("/{image_id}")
async def patch_image(
    image_id: uuid.UUID, body: ImagePatch, user: CurrentUser, db: DbSession
) -> ImageOut:
    """お気に入りの切り替え。"""
    image = await get_own_image(db, user, image_id)
    image.favorite = body.favorite
    await db.flush()
    await db.refresh(image)
    return ImageOut.of(image)


@router.delete("/{image_id}", status_code=204)
async def delete_image(
    request: Request, image_id: uuid.UUID, user: CurrentUser, db: DbSession
) -> Response:
    """画像 1 枚を消す（#70）。以後は一覧・詳細・実体のどれも 404。

    行は論理削除（`deleted_at`。利用量の勘定に残すため）で、実体と縮小版のファイル、その画像の説明文は消す
    （`app.service.delete`）。"""
    image = await get_own_image(db, user, image_id)
    files = await delete_images(db, [image])
    await db.commit()
    await remove_files(get_store(request), files)
    return Response(status_code=204)


@router.get("/{image_id}/lineage")
async def get_lineage(image_id: uuid.UUID, user: CurrentUser, db: DbSession) -> LineageOut:
    """編集の系譜: 親（この画像の編集の元）と子（この画像を元にした編集。古い順）。"""
    return await lineage(db, user, await get_own_image(db, user, image_id))


@router.get("/{image_id}/file")
async def get_file(
    request: Request,
    image_id: uuid.UUID,
    user: CurrentUser,
    db: DbSession,
    download: bool = False,
    audio: bool = True,
) -> Response:
    """画像の実体。`?download=1` で保存（attachment）、既定は表示（inline）。

    動画は `?audio=0` で音声を外した mp4 を返す（「音声なしで保存」。#165）。
    """
    image = await get_own_image(db, user, image_id)
    path = get_store(request).abspath(image.path)
    if not await asyncio.to_thread(path.is_file):
        raise ApiError.not_found("画像のファイルが見つかりません")
    name = f"atelier-{image.id}{path.suffix}"
    if not audio and image.kind == ImageKind.VIDEO:
        try:
            data = await asyncio.to_thread(strip_audio, await asyncio.to_thread(path.read_bytes))
        except ValueError as e:
            raise ApiError.not_found(f"動画を読めません: {e}") from e
        disposition = "attachment" if download else "inline"
        return Response(
            data,
            media_type=media_type(image.format),
            headers={
                "Cache-Control": _CACHE,
                "Content-Disposition": f'{disposition}; filename="atelier-{image.id}-noaudio.mp4"',
            },
        )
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
