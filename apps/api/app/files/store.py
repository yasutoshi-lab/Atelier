"""data/（DATA_DIR）への保存とパスの決まり（設計 5.5 節・9.4 節）。

    data/
    ├── images/<yyyy>/<mm>/<image id>.png   生成・編集の結果（PNG のまま）
    ├── images/<yyyy>/<mm>/<image id>.mp4   生成した動画（音声つき。#160）
    ├── uploads/<sha256><ext>               アップロード（正規化したもの。同じ内容は 1 つだけ）
    ├── marks/<image id>.png                編集の印（Phase 4）
    └── thumbs/<image id>.webp              縮小版（長辺 512。Pillow に webp が無ければ .jpg）

- DB の `images.path`・`thumb_path` は DATA_DIR からの相対パス（`/` 区切り）
- 利用者の文字列はパスに使わない（UUID と SHA-256 だけ）
- 書き込みは一時ファイル → rename（途中で落ちても壊れたファイルを残さない）
- どれも同期の関数。ルートと実行係からは `asyncio.to_thread` で呼ぶ
"""

from __future__ import annotations

import hashlib
import io
import os
import tempfile
import uuid
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from PIL import Image, features
from qwen_image_core import normalize_image

THUMB_LONG_SIDE = 512
THUMB_QUALITY = 80
THUMB_FORMAT, THUMB_EXT = ("WEBP", ".webp") if features.check("webp") else ("JPEG", ".jpg")

# アップロード 1 枚の上限（設計 5.5 節）
MAX_UPLOAD_BYTES = 20 * 1024 * 1024
# 画素数の上限（巨大な画像で Pillow がメモリを使い切らないように）
MAX_PIXELS = 64 * 1024 * 1024

MEDIA_TYPES = {"png": "image/png", "jpeg": "image/jpeg", "webp": "image/webp", "mp4": "video/mp4"}
EXTS = {"png": ".png", "jpeg": ".jpg", "webp": ".webp"}


def sha256_hex(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


@dataclass(frozen=True)
class StoredImage:
    """保存できる形にした画像（中身と、images 表に入れる値）。"""

    data: bytes
    sha256: str
    width: int
    height: int
    format: str  # png / jpeg / webp（小文字）
    converted: str | None = None

    @property
    def ext(self) -> str:
        return EXTS[self.format]


def inspect_image(data: bytes) -> StoredImage:
    """PNG / JPEG / WEBP のバイト列を確かめ、大きさと形式を読む（生成の結果に使う）。

    Raises:
        ValueError: 画像として開けない、対応していない形式。
    """
    try:
        with Image.open(io.BytesIO(data)) as im:
            fmt = (im.format or "").lower()
            width, height = im.size
    except Exception as e:  # noqa: BLE001  PIL は形式ごとに別の例外を出す
        raise ValueError(f"画像として開けません（{type(e).__name__}）") from None
    if fmt not in EXTS:
        raise ValueError(f"対応していない形式です: {fmt or '不明'}")
    return StoredImage(data, sha256_hex(data), width, height, fmt)


@dataclass(frozen=True)
class StoredVideo:
    """保存する動画（mp4）の値と、縮小版の元にする先頭のフレーム（PNG）。"""

    sha256: str
    width: int
    height: int
    duration: float  # 秒
    poster_png: bytes


def inspect_video(data: bytes) -> StoredVideo:
    """mp4 を開き、大きさ・長さと先頭のフレームを読む（生成の結果に使う。#160）。

    Raises:
        ValueError: 動画として開けない、映像が無い。
    """
    import av

    try:
        with av.open(io.BytesIO(data)) as c:
            if not c.streams.video:
                raise ValueError("映像がありません")
            vs = c.streams.video[0]
            duration = 0.0
            if vs.duration is not None and vs.time_base is not None:
                duration = float(vs.duration * vs.time_base)
            elif c.duration is not None:
                duration = c.duration / 1_000_000
            if not duration and vs.frames and vs.average_rate:
                duration = float(vs.frames / vs.average_rate)
            frame = next(c.decode(vs))
            img = frame.to_image()
    except ValueError:
        raise
    except Exception as e:  # noqa: BLE001  av は形式ごとに別の例外を出す
        raise ValueError(f"動画として開けません（{type(e).__name__}）") from None
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return StoredVideo(sha256_hex(data), img.width, img.height, round(duration, 3), buf.getvalue())


def normalize_upload(data: bytes) -> StoredImage:
    """アップロードを中身で判定し、`qwen_image_core.normalize_image` で PNG/JPEG/WEBP にする。

    HEIC などは JPEG（透過があれば PNG）に、EXIF の回転は画素に反映する。

    Raises:
        ValueError: 大きすぎる・画像として開けない（メッセージは利用者向け）。
    """
    if len(data) > MAX_UPLOAD_BYTES:
        raise ValueError(f"画像は 1 枚 {MAX_UPLOAD_BYTES // (1024 * 1024)} MB までです")
    try:
        with Image.open(io.BytesIO(data)) as im:
            if im.width * im.height > MAX_PIXELS:
                raise ValueError("画像の画素数が大きすぎます")
            im.verify()
        with Image.open(io.BytesIO(data)) as im:
            out, _suffix, converted = normalize_image(im, data)
    except ValueError:
        raise
    except Exception as e:  # noqa: BLE001
        raise ValueError(f"画像として開けません（{type(e).__name__}）") from None
    stored = inspect_image(out)
    return StoredImage(
        stored.data, stored.sha256, stored.width, stored.height, stored.format, converted
    )


def make_thumb(data: bytes) -> bytes:
    """長辺 THUMB_LONG_SIDE の縮小版（WEBP。無ければ JPEG）。小さい画像は大きさを変えない。"""
    with Image.open(io.BytesIO(data)) as im:
        im.load()
        out = im.copy()
    out.thumbnail((THUMB_LONG_SIDE, THUMB_LONG_SIDE), Image.Resampling.LANCZOS)
    if THUMB_FORMAT == "JPEG" or out.mode not in ("RGB", "RGBA"):
        has_alpha = out.mode in ("RGBA", "LA", "PA") or "transparency" in out.info
        out = out.convert("RGBA" if has_alpha and THUMB_FORMAT == "WEBP" else "RGB")
    buf = io.BytesIO()
    out.save(buf, format=THUMB_FORMAT, quality=THUMB_QUALITY)
    return buf.getvalue()


# 説明文に渡す画像の上限の画素数（vLLM 側の plugin/qwen21_gguf_patch/describe.py の
# MAX_PIXELS と同じ。
# Qwen3-VL は画素数に比例して視覚トークンが増えるので 1024×1024 相当に抑える）
DESCRIBE_MAX_PIXELS = 1024 * 1024


def shrink_for_describe(data: bytes) -> tuple[bytes, str, int, int]:
    """説明文に渡す画像を 1024×1024 相当まで縮める（大きくなければそのまま）。

    縮め方は vLLM 側（describe.py の `_load_image`）と同じ: 縦横比を保ち LANCZOS。
    縮めたものは PNG にする。

    Returns:
        (中身, 拡張子, 幅, 高さ)。
    """
    with Image.open(io.BytesIO(data)) as im:
        fmt = (im.format or "").lower()
        w, h = im.size
        if w * h <= DESCRIBE_MAX_PIXELS:
            return data, EXTS.get(fmt, ".png"), w, h
        scale = (DESCRIBE_MAX_PIXELS / (w * h)) ** 0.5
        size = (max(1, round(w * scale)), max(1, round(h * scale)))
        im.load()
        src = im if im.mode in ("RGB", "RGBA", "L", "LA") else im.convert("RGBA")
        out = src.resize(size, Image.Resampling.LANCZOS)
    buf = io.BytesIO()
    out.save(buf, format="PNG")
    return buf.getvalue(), ".png", size[0], size[1]


class FileStore:
    """DATA_DIR の下の読み書き。"""

    def __init__(self, data_dir: Path) -> None:
        self.root = Path(data_dir)

    # ------------------------------------------------------------ パスの決まり

    @staticmethod
    def image_rel(image_id: uuid.UUID, created: datetime) -> str:
        return f"images/{created:%Y}/{created:%m}/{image_id}.png"

    @staticmethod
    def video_rel(image_id: uuid.UUID, created: datetime) -> str:
        return f"images/{created:%Y}/{created:%m}/{image_id}.mp4"

    @staticmethod
    def upload_rel(sha256: str, ext: str) -> str:
        return f"uploads/{sha256}{ext}"

    @staticmethod
    def mark_rel(image_id: uuid.UUID) -> str:
        return f"marks/{image_id}.png"

    @staticmethod
    def thumb_rel(image_id: uuid.UUID) -> str:
        return f"thumbs/{image_id}{THUMB_EXT}"

    def abspath(self, rel: str) -> Path:
        """相対パスを DATA_DIR の下の絶対パスにする（外に出るものは断る）。"""
        path = (self.root / rel).resolve()
        if not path.is_relative_to(self.root.resolve()):
            raise ValueError(f"DATA_DIR の外のパスです: {rel}")
        return path

    # ------------------------------------------------------------ 読み書き

    def write(self, rel: str, data: bytes) -> Path:
        path = self.abspath(rel)
        path.parent.mkdir(parents=True, exist_ok=True)
        fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=".tmp-")
        try:
            with os.fdopen(fd, "wb") as f:
                f.write(data)
            os.replace(tmp, path)
        except BaseException:
            Path(tmp).unlink(missing_ok=True)
            raise
        return path

    def write_if_missing(self, rel: str, data: bytes) -> Path:
        """内容で名前を付けたファイル（uploads/）。同じ名前があれば書かない。"""
        path = self.abspath(rel)
        if path.is_file():
            return path
        return self.write(rel, data)

    def read(self, rel: str) -> bytes:
        return self.abspath(rel).read_bytes()

    def exists(self, rel: str) -> bool:
        return self.abspath(rel).is_file()

    def save_thumb(self, image_id: uuid.UUID, data: bytes) -> str:
        rel = self.thumb_rel(image_id)
        self.write(rel, make_thumb(data))
        return rel


def media_type(fmt: str) -> str:
    return MEDIA_TYPES.get(fmt.lower(), "application/octet-stream")


def thumb_media_type() -> str:
    return "image/webp" if THUMB_FORMAT == "WEBP" else "image/jpeg"
