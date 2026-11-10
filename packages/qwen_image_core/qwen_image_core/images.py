"""参考画像の読み込み・正規化と、出力サイズの計算。

参考画像は PNG・JPEG・WebP ならそのまま送り、iPhone の HEIC などそれ以外の形式と、EXIF に回転の指定がある写真は、
回転を反映して JPEG（透過があれば PNG）に変換してから送る（``normalize_image``）。

Reference image loading/normalization and output size helpers shared by ``scripts/`` and the Atelier API.
"""

from __future__ import annotations

import hashlib
import io
import math
import mimetypes
from dataclasses import dataclass
from pathlib import Path

from PIL import Image, ImageOps

try:
    # iPhone の写真（HEIC・HEIF）を Pillow で開けるようにする
    from pillow_heif import register_heif_opener
except ImportError:  # pragma: no cover  requirements.txt で入れる。無くても HEIC 以外は使える
    register_heif_opener = None
else:
    register_heif_opener()


# Qwen-Image-2.1 のパイプラインが受け付ける参考画像の上限（vLLM-Omni の QWEN_IMAGE_21_MAX_INPUT_IMAGES）
MAX_REF_IMAGES = 4
# 出力サイズを参考画像に合わせるときの面積（パイプラインの OUTPUT_RESOLUTION の 2 乗）
AUTO_AREA = 1024 * 1024
AUTO_SIZE = "auto"
DEFAULT_SIZE = "1024x1024"
# 参考画像をそのままサーバーへ送る形式（Pillow の format 名）。これ以外は変換する
PASSTHROUGH_FORMATS = {"PNG", "JPEG", "WEBP"}
CONVERT_JPEG_QUALITY = 95
# EXIF の Orientation タグ
EXIF_ORIENTATION = 0x0112


@dataclass(frozen=True)
class RefImage:
    """参考画像 1 枚。読み込み時に画像として開けることを確かめてある。

    ``data`` はサーバーへ送る中身。変換した場合は元のファイルではなく変換後の画像で、
    ``suffix`` もその形式（``.jpg`` など）、``converted`` に変換の内容が入る。
    """

    path: Path
    data: bytes
    sha256: str
    width: int
    height: int
    suffix: str = ""
    converted: str | None = None

    @property
    def ext(self) -> str:
        """送る中身の拡張子（小文字）。"""
        return (self.suffix or self.path.suffix).lower()

    @property
    def mime(self) -> str:
        return mimetypes.guess_type(f"x{self.ext}")[0] or "application/octet-stream"

    def record(self, saved_as: str | None = None) -> dict:
        """``history.jsonl`` に残す情報。

        Args:
            saved_as: 保存先にコピーしたファイルの、保存先からの相対パス。

        Returns:
            dict: 元のファイル名・SHA-256・ピクセルサイズ（とコピー先）。
        """
        rec = {"name": self.path.name, "sha256": self.sha256, "size": f"{self.width}x{self.height}"}
        if self.converted:
            rec["converted"] = self.converted
        if saved_as:
            rec["saved_as"] = saved_as
        return rec


def load_ref_images(paths: list[str | Path]) -> list[RefImage]:
    """参考画像を読み込んで検証する。

    Args:
        paths: 画像のパス（最大 ``MAX_REF_IMAGES`` 枚）。

    Returns:
        list[RefImage]: 読み込んだ参考画像。

    Raises:
        ValueError: 枚数が多すぎる、ファイルが無い、画像として開けない場合（メッセージは利用者向け）。
    """
    if len(paths) > MAX_REF_IMAGES:
        raise ValueError(f"参考画像は {MAX_REF_IMAGES} 枚までです（いま {len(paths)} 枚）")
    refs = []
    for p in paths:
        path = Path(p).expanduser()
        if not path.is_file():
            raise ValueError(f"参考画像が見つかりません: {path}")
        data = path.read_bytes()
        try:
            with Image.open(io.BytesIO(data)) as im:
                im.verify()
            with Image.open(io.BytesIO(data)) as im:
                data, suffix, converted = normalize_image(im, data)
            with Image.open(io.BytesIO(data)) as im:
                width, height = im.size
        except Exception as e:  # noqa: BLE001  PIL は形式ごとに別の例外を出す
            hint = ""
            if register_heif_opener is None and path.suffix.lower() in (".heic", ".heif"):
                hint = "。HEIC を読むには pillow-heif を入れてください（uv pip install -r requirements.txt）"
            raise ValueError(f"画像として開けません: {path}（{type(e).__name__}）{hint}") from None
        refs.append(
            RefImage(path, data, hashlib.sha256(data).hexdigest(), width, height, suffix, converted)
        )
    return refs


def normalize_image(im: Image.Image, data: bytes) -> tuple[bytes, str, str | None]:
    """サーバーへ送れる形にする（必要なときだけ変換する）。

    PNG・JPEG・WebP で EXIF に回転の指定が無ければ、元のデータをそのまま返す。
    それ以外（HEIC など）や、回転の指定がある写真（iPhone の縦向きの写真は、画素を横向きのまま保存して EXIF で回す）は、
    回転を反映してから JPEG（透過があれば PNG）にする。変換すると EXIF（撮影場所などを含む）は残らない。

    Args:
        im: 開いた画像。
        data: 元のファイルの中身。

    Returns:
        tuple: 送るデータ、その拡張子（そのまま送るときは空文字）、変換の説明（変換しなければ None）。
    """
    fmt = (im.format or "").upper()
    orientation = im.getexif().get(EXIF_ORIENTATION, 1)
    rotated = orientation not in (None, 1)
    if fmt in PASSTHROUGH_FORMATS and not rotated:
        return data, "", None
    out = ImageOps.exif_transpose(im)
    has_alpha = out.mode in ("RGBA", "LA", "PA") or (out.mode == "P" and "transparency" in out.info)
    buf = io.BytesIO()
    if has_alpha:
        out.save(buf, format="PNG")
        to, suffix = "PNG", ".png"
    else:
        out.convert("RGB").save(buf, format="JPEG", quality=CONVERT_JPEG_QUALITY)
        to, suffix = "JPEG", ".jpg"
    note = f"{fmt or '不明'}→{to}" + ("（EXIF の回転を反映）" if rotated else "")
    return buf.getvalue(), suffix, note


def auto_size(refs: list[RefImage]) -> str:
    """参考画像に合わせた出力サイズを返す。

    パイプラインと同じく、最後の参考画像の縦横比で面積を約 1024×1024 にし、32 の倍数に丸める。
    サーバーの ``size=auto`` は参考画像のピクセルサイズをそのまま使うため（大きな写真だと出力も巨大になる）、
    クライアント側でこの値を計算して送る。

    Args:
        refs: 参考画像。空なら ``DEFAULT_SIZE``。

    Returns:
        str: ``幅x高さ``。
    """
    if not refs:
        return DEFAULT_SIZE
    ratio = refs[-1].width / refs[-1].height
    width = math.sqrt(AUTO_AREA * ratio)
    return f"{max(32, round(width / 32) * 32)}x{max(32, round(width / ratio / 32) * 32)}"


def resolve_size(size: str, refs: list[RefImage]) -> str:
    """``auto`` を実際のサイズに直す。

    Args:
        size: ``幅x高さ`` か ``auto``。
        refs: 参考画像。

    Returns:
        str: ``幅x高さ``。
    """
    return auto_size(refs) if size.lower() == AUTO_SIZE else size


def parse_size(size: str) -> tuple[int, int]:
    """``幅x高さ`` の文字列を解釈して検証する。

    Args:
        size: ``1024x1024`` の形式の文字列。

    Returns:
        tuple[int, int]: 幅と高さ。

    Raises:
        ValueError: 形式が違う、正でない、または 32 の倍数でない場合（メッセージは利用者向け）。
    """
    try:
        w, h = (int(v) for v in size.lower().split("x"))
    except ValueError:
        raise ValueError("サイズは 1024x1024 の形式で指定してください") from None
    if w <= 0 or h <= 0:
        raise ValueError("サイズの幅・高さは正の値にしてください")
    if w % 32 or h % 32:
        raise ValueError("サイズの幅・高さは 32 の倍数にしてください")
    return w, h
