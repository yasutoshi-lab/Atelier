"""Qwen-Image-2.1 の ``scripts/`` と Atelier の API が共有する、I/O や HTTP を伴わない処理。

- ``images``: 参考画像（``RefImage``）の読み込み・正規化と出力サイズ
- ``edit``: 編集の指定方法・印・プロンプト・出力サイズ
- ``text``: プロンプトの文字種（``has_japanese``）
- ``seed``: シード（``pick_seed``）

Shared pure helpers for the Qwen-Image-2.1 scripts and the Atelier API.
"""

from qwen_image_core.edit import (
    MARK_COLOR,
    MARK_SUFFIX,
    MARK_WORDS,
    MAX_EDIT_AREA,
    METHODS,
    SAME_TOLERANCE,
    build_prompt,
    edit_size,
    mark_hint,
    same_pixels,
    strokes_alpha,
)
from qwen_image_core.images import (
    AUTO_AREA,
    AUTO_SIZE,
    CONVERT_JPEG_QUALITY,
    DEFAULT_SIZE,
    EXIF_ORIENTATION,
    MAX_REF_IMAGES,
    PASSTHROUGH_FORMATS,
    RefImage,
    auto_size,
    load_ref_images,
    normalize_image,
    parse_size,
    resolve_size,
)
from qwen_image_core.seed import SEED_MAX, pick_seed
from qwen_image_core.text import JAPANESE_CHARS, has_japanese

__all__ = [
    "AUTO_AREA",
    "AUTO_SIZE",
    "CONVERT_JPEG_QUALITY",
    "DEFAULT_SIZE",
    "EXIF_ORIENTATION",
    "JAPANESE_CHARS",
    "MARK_COLOR",
    "MARK_SUFFIX",
    "MARK_WORDS",
    "MAX_EDIT_AREA",
    "MAX_REF_IMAGES",
    "METHODS",
    "PASSTHROUGH_FORMATS",
    "SAME_TOLERANCE",
    "SEED_MAX",
    "RefImage",
    "auto_size",
    "build_prompt",
    "edit_size",
    "has_japanese",
    "load_ref_images",
    "mark_hint",
    "normalize_image",
    "parse_size",
    "pick_seed",
    "resolve_size",
    "same_pixels",
    "strokes_alpha",
]
