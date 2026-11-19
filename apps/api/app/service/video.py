"""動画（MiniMax-H3。#160）の条件: 向き・解像度から大きさ、長さからフレーム数、先頭のフレームの整え方。

- 向きは MiniMax-H3 が受け付ける 6 通り（vLLM-Omni の MINIMAX_H3_SUPPORTED_ASPECT_RATIOS）
- 解像度は 2 通り。`480p` は #158 で RTX 4090 Laptop（16 GB）が 864×480 で動いた画素数（約 41 万画素）に
  揃えたもの。`768p` は公式の既定（短辺 768・最大 768×1344）で、VRAM の大きい GPU 向け
- フレームは 24 fps で、数は 17n+5 に揃う。vLLM-Omni は 4〜15 秒だけを受け付けるので、
  n は 6（107 フレーム、4.46 秒）〜 20（345 フレーム、14.38 秒）
- 先頭のフレーム（先頭のフレームから作るとき）は、動画と同じ縦横比に中央で切り抜き、動画の大きさに縮める
  （向きは画像に近いものを選ぶ）
"""

from __future__ import annotations

import io
import math

from PIL import Image

FPS = 24
MIN_SECONDS = 4
MAX_SECONDS = 15
DEFAULT_SECONDS = 5
# 17n+5 の n の範囲（4〜15 秒に入るもの）
_MIN_N = 6
_MAX_N = 20

ASPECTS: dict[str, float] = {
    "16:9": 16 / 9,
    "9:16": 9 / 16,
    "4:3": 4 / 3,
    "3:4": 3 / 4,
    "1:1": 1.0,
    "21:9": 21 / 9,
}
DEFAULT_ASPECT = "16:9"

# 解像度ごとの大きさ（幅, 高さ。32 の倍数）
SIZES: dict[str, dict[str, tuple[int, int]]] = {
    "480p": {
        "16:9": (864, 480),
        "9:16": (480, 864),
        "4:3": (736, 544),
        "3:4": (544, 736),
        "1:1": (640, 640),
        "21:9": (960, 416),
    },
    "768p": {
        "16:9": (1344, 768),
        "9:16": (768, 1344),
        "4:3": (1024, 768),
        "3:4": (768, 1024),
        "1:1": (768, 768),
        "21:9": (1344, 576),
    },
}
RESOLUTIONS = tuple(SIZES)
DEFAULT_RESOLUTION = "480p"


def frames_for(seconds: float) -> int:
    """長さ（秒）に近い、17n+5 のフレーム数（4〜15 秒に収める）。"""
    n = round((seconds * FPS - 5) / 17)
    return 17 * min(max(n, _MIN_N), _MAX_N) + 5


def video_size(aspect: str, resolution: str) -> tuple[int, int]:
    return SIZES[resolution][aspect]


def nearest_aspect(width: int, height: int) -> str:
    """画像の縦横比にいちばん近い向き（比の対数で比べる）。"""
    r = math.log(width / height)
    return min(ASPECTS, key=lambda k: abs(math.log(ASPECTS[k]) - r))


def fit_first_frame(data: bytes, size: tuple[int, int]) -> bytes:
    """先頭のフレームを、動画の縦横比に中央で切り抜いて `size` に縮め、PNG にする。"""
    w, h = size
    with Image.open(io.BytesIO(data)) as im:
        im.load()
        src = im.convert("RGB")
    sw, sh = src.size
    target = w / h
    if sw / sh > target:
        cw, ch = round(sh * target), sh
    else:
        cw, ch = sw, round(sw / target)
    left, top = (sw - cw) // 2, (sh - ch) // 2
    out = src.crop((left, top, left + cw, top + ch)).resize((w, h), Image.Resampling.LANCZOS)
    buf = io.BytesIO()
    out.save(buf, format="PNG")
    return buf.getvalue()


# ---------------------------------------------------------------- 延長（#163）
#
# vLLM-Omni の `continue_from`（extra_params）で、前の動画の続きを作る。
# vLLM は完了した動画の潜在表現をプロセスのメモリに最新 16 本まで残し、
# 続きのリクエストは前の動画の末尾 22 フレーム分を、隠れた重なりとして先頭に置いて作る。
# 返るのは新しい部分だけで、`num_frames` は新しい部分の長さ（17 フレーム単位に丸まる）。
# 1 回に作る区間（重なり＋新しい部分）も 15 秒まで。つないだ全体は 300 秒まで。

EXTEND_MIN_SECONDS = 4
EXTEND_MAX_SECONDS = 13
DEFAULT_EXTEND_SECONDS = 5
MAX_TOTAL_SECONDS = 300
# vLLM-Omni の既定（continue_overlap_frames）と潜在表現を残す本数（latent_cache_clips）
CONTINUE_OVERLAP_FRAMES = 22
LATENT_CACHE_CLIPS = 16
# 新しい部分の 17 フレームの組の数の範囲（4.25〜13.46 秒。重なりを足して 345 フレーム＝15 秒以下）
_EXT_MIN_K = 6
_EXT_MAX_K = 19


def extend_frames(seconds: float) -> int:
    """延長で新しく作る部分のフレーム数（17 の倍数。continue_from のとき）。"""
    k = round(seconds * FPS / 17)
    return 17 * min(max(k, _EXT_MIN_K), _EXT_MAX_K)


# ---------------------------------------------------------------- 音声の作り直し（#165）
# 1 回に作れる長さ（15 秒の 17n+5 の上限）。延長して長くなった動画は作り直せない
MAX_AUDIO_REDO_FRAMES = 17 * _MAX_N + 5
