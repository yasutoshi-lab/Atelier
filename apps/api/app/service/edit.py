"""編集の入力（送る画像・プロンプト・出力サイズ）を作る（設計 5.5 節・実装計画 Phase 4）。

正本は `scripts/imageedit.py` の `prepare_edit`。同じ画素・同じプロンプトになるよう、
`qwen_image_core` の関数を同じ順で呼ぶ（`tests/edit/test_compose.py` が prepare_edit と比べる）:

    base = 元画像.convert("RGB")
    alpha = strokes_alpha([印], base.size)          # 印なのに何も描いていなければ断る
    size = edit_size(*base.size)
    prompt = build_prompt(method, instruction)
    whole: base を PNG で送る
    mark : base(RGBA) に印(RGBA を base の大きさへ resize)を alpha_composite
           → 白地に貼って RGB → PNG

印はブラウザのキャンバスから「ストロークだけの透過 PNG」で受け取る。受け取った時点で
`normalize_mark` が色を MARK_COLOR（赤）に揃え、元画像の大きさにして data/marks/ に残す。
赤く描いた印なら、揃えても prepare_edit に元の印を渡したときと同じ画素になる。

どれも同期の関数（Pillow）。ルートと実行係からは `asyncio.to_thread` で呼ぶ。
"""

from __future__ import annotations

import hashlib
import io
from dataclasses import dataclass
from pathlib import Path

from PIL import Image, ImageColor
from qwen_image_core import (
    METHODS,
    RefImage,
    build_prompt,
    edit_size,
    mark_hint,
    strokes_alpha,
)

from app.files.store import MAX_PIXELS

MARK_RGB = ImageColor.getrgb("#ff0000")
# 印と元画像の縦横比の違いの許容（キャンバスの大きさの丸めの分）
MARK_RATIO_TOLERANCE = 0.02


class EditInputError(ValueError):
    """利用者の入力の誤り。`field` は画面の欄、`kind` は error.kind。"""

    def __init__(self, field: str, message: str, kind: str = "invalid") -> None:
        super().__init__(message)
        self.field = field
        self.kind = kind
        self.message = message


@dataclass(frozen=True)
class EditPayload:
    """vLLM の edits へ送るもの（`scripts/imageedit.EditInputs` の 1 枚の版）。"""

    png: bytes
    prompt: str
    size: str
    name: str  # source.png / marked.png（記録用。vLLM には image0.png で送る）

    def ref(self) -> RefImage:
        with Image.open(io.BytesIO(self.png)) as im:
            w, h = im.size
        return RefImage(
            Path(self.name), self.png, hashlib.sha256(self.png).hexdigest(), w, h, ".png"
        )


@dataclass(frozen=True)
class EditWarning:
    kind: str
    message: str


def _png(im: Image.Image) -> bytes:
    # imageedit._png と同じ（既定の設定で PNG にする）
    buf = io.BytesIO()
    im.save(buf, format="PNG")
    return buf.getvalue()


def open_image(data: bytes, field: str) -> Image.Image:
    try:
        im = Image.open(io.BytesIO(data))
        if im.width * im.height > MAX_PIXELS:
            raise EditInputError(field, "画像の画素数が大きすぎます", "invalid_image")
        im.load()
    except EditInputError:
        raise
    except Exception as e:  # noqa: BLE001  PIL は形式ごとに別の例外を出す
        raise EditInputError(
            field, f"画像として開けません（{type(e).__name__}）", "invalid_image"
        ) from None
    return im


def check_instruction(instruction: str) -> str:
    instruction = (instruction or "").strip()
    if not instruction:
        raise EditInputError("instruction", "編集の指示を入力してください")
    return instruction


def check_method(method: str) -> str:
    method = (method or "").strip().lower()
    if method not in METHODS:
        raise EditInputError("method", f"method は {' / '.join(METHODS)} のどれかです")
    return method


def normalize_mark(mark_data: bytes, source_size: tuple[int, int]) -> bytes:
    """受け取った印を、色を赤に揃えて元画像の大きさにした RGBA の PNG にする。

    Raises:
        EditInputError: 開けない・縦横比が元画像と違う・何も描いていない。
    """
    with open_image(mark_data, "mark") as im:
        rgba = im.convert("RGBA")
    sw, sh = source_size
    mw, mh = rgba.size
    if abs((mw / mh) / (sw / sh) - 1) > MARK_RATIO_TOLERANCE:
        raise EditInputError(
            "mark", f"印の縦横比（{mw}x{mh}）が元画像（{sw}x{sh}）と違います", "mark_mismatch"
        )
    # 透明度はそのまま、色だけ赤にする
    red = Image.new("RGBA", rgba.size, (*MARK_RGB, 255))
    red.putalpha(rgba.getchannel("A"))
    # prepare_edit が合成の前に行うのと同じ resize（既定のフィルター）
    red = red.resize(source_size)
    if strokes_alpha([red], source_size).getbbox() is None:
        raise EditInputError(
            "mark",
            "赤い印で指定するときは、画像の上に編集したい場所を赤いブラシで囲んでください",
            "empty_mark",
        )
    return _png(red)


def has_strokes(mark_data: bytes, source_size: tuple[int, int]) -> bool:
    """印に描いた画素があるか（whole で印を送ってきたときの注意に使う）。"""
    try:
        with open_image(mark_data, "mark") as im:
            return strokes_alpha([im.convert("RGBA")], source_size).getbbox() is not None
    except EditInputError:
        return False


def edit_warnings(method: str, instruction: str, *, ignored_mark: bool) -> list[EditWarning]:
    out = []
    hint = mark_hint(method, instruction)
    if hint:
        out.append(EditWarning("mark_not_circled", hint))
    if ignored_mark:
        out.append(
            EditWarning(
                "mark_ignored",
                "赤い印を描いていますが「全体」なので印は使いません"
                "（場所を指定するときは「赤い印で囲んだ場所だけ」を選んでください）",
            )
        )
    return out


def compose_edit(
    source_data: bytes, mark_data: bytes | None, method: str, instruction: str
) -> EditPayload:
    """元画像（と印）から、送る画像・プロンプト・出力サイズを作る（prepare_edit と同じ手順）。

    Raises:
        EditInputError: 指示が空・未知の方法・印なのに何も描いていない。
    """
    method = check_method(method)
    check_instruction(instruction)
    with open_image(source_data, "source_image_id") as src:
        base = src.convert("RGB")
    layers: list[Image.Image] = []
    if method != "whole" and mark_data is not None:
        with open_image(mark_data, "mark") as m:
            layers.append(m.convert("RGBA"))
    alpha = strokes_alpha(layers, base.size)
    if method != "whole" and alpha.getbbox() is None:
        raise EditInputError(
            "mark",
            "赤い印で指定するときは、画像の上に編集したい場所を赤いブラシで囲んでください",
            "empty_mark",
        )
    size = edit_size(*base.size)
    prompt = build_prompt(method, instruction)
    if method == "whole":
        return EditPayload(_png(base), prompt, size, "source.png")
    composite = base.convert("RGBA")
    for layer in layers:
        composite.alpha_composite(layer.convert("RGBA").resize(base.size))
    marked = composite.convert("RGBA")
    flat = Image.new("RGB", base.size, (255, 255, 255))
    flat.paste(marked, mask=marked.getchannel("A"))
    return EditPayload(_png(flat), prompt, size, "marked.png")


# MiniMax-H3-Image は参考画像を <Picture 1> と呼ぶ（公式の README）。編集では指示の前にこれを置き、
# どの画像を直すかを示す（#89・#91 の計測と同じ書き方。#92）
H3_EDIT_PREFIX = "Edit <Picture 1>. "


def model_edit_prompt(prompt: str, model_type: str | None) -> str:
    """編集で送るプロンプトを、モデル種別の書き方にする（qwen はそのまま）。"""
    if model_type == "minimax" and not prompt.startswith(H3_EDIT_PREFIX):
        return H3_EDIT_PREFIX + prompt
    return prompt
