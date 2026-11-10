"""Web UI の「編集」タブで使う、編集の入力（送る画像・プロンプト・出力サイズ）を作る処理。

編集はサーバーの ``POST /v1/images/edits``（参考画像からの生成と同じ API）で行うので、サーバー側の変更も再起動も要らない。
Qwen-Image-2.1 のパイプラインには mask の引数が無く、編集する場所は画像そのもので伝える（公式のモデルカードの
「円・手描きの注釈・別のマスク」）。そこで、指定方法ごとに送る画像とプロンプトを次のように作る。

- ``whole``（全体）: 元画像だけを送り、指示をそのまま使う
- ``mark``（印）: 元画像に赤い印を描き込んだ画像を送り、指示の後ろに「赤い円を消し、ほかは変えない」を足す。
  指示の中で、編集する物を「the circled mug」のように円で指して書く必要がある（``mark_hint``）

マスク画像（白黒）を 2 枚目に渡す方法も試したが、場所を名指ししない指示（「マグカップを緑にする」）では
マスクの外まで変わったので（8 回中 0〜2 回しか範囲内に収まらなかった）、指定方法には入れていない（doc/usage.md）。

Builds the images, prompt and output size that the web UI's edit tab sends to ``/v1/images/edits``.
"""

from __future__ import annotations

import hashlib
import io
import sys as _sys
from dataclasses import dataclass
from pathlib import Path

from PIL import Image

try:
    import qwen_image_core  # noqa: F401
except ModuleNotFoundError:
    # .venv に packages/qwen_image_core がまだ入っていないとき（requirements.txt の -e を入れる前）は、
    # リポジトリの中を直接読む。入れてあればこの経路は使わない。
    _sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "packages" / "qwen_image_core"))

# 指定方法・印・プロンプト・出力サイズの純粋な処理は qwen_image_core に移した。webui.py が ``imageedit.X`` で
# 使えるよう、同じ名前で再エクスポートする
from qwen_image_core.edit import (  # noqa: F401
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
from qwen_image_core.images import RefImage


@dataclass
class EditInputs:
    """サーバーへ送る編集の入力。

    Attributes:
        images: 送る画像（PNG のバイト列。渡す順）。
        names: 保存用の名前（``images`` と同じ順）。
        prompt: 送るプロンプト（定型文を足したもの）。
        size: 出力サイズ（``幅x高さ``）。
    """

    images: list[bytes]
    names: list[str]
    prompt: str
    size: str


def resolve_source(image: Image.Image, sent: str | None, out_dir: Path) -> Path | None:
    """エディタの元画像が、「この画像を編集」で送ったファイルのままかを確かめ、そのファイルを返す。

    Gradio はギャラリーの画像を一時ディレクトリにコピーして渡すので、保存先（``out_dir``）に同じ名前の画像があれば、そちらを返す。

    Args:
        image: エディタの元画像。
        sent: 送ったファイルのパス（アップロードなら None）。
        out_dir: 生成画像の保存先。

    Returns:
        Path | None: 元画像のファイル。送っていない、またはその後に別の画像をアップロードしていれば None。
    """
    if not sent:
        return None
    for cand in (out_dir / Path(sent).name, Path(sent)):
        if cand.is_file() and same_pixels(image, cand):
            return cand
    return None


def _png(im: Image.Image) -> bytes:
    buf = io.BytesIO()
    im.save(buf, format="PNG")
    return buf.getvalue()


def prepare_edit(
    source: Image.Image,
    layers: list[Image.Image],
    composite: Image.Image | None,
    method: str,
    instruction: str,
) -> EditInputs:
    """元画像とエディタの描画から、送る画像・プロンプト・出力サイズを作る。

    Args:
        source: 元画像（印を描く前のもの）。
        layers: エディタで描いたレイヤー。
        composite: エディタの合成結果。画素がずれるので使わない（呼び出し側の互換のために受け取る）。
        method: ``whole`` / ``mark``。
        instruction: 利用者の指示。

    Returns:
        EditInputs: 送る入力。

    Raises:
        ValueError: 指示が空、または印なのに何も描いていない場合（メッセージは利用者向け）。
    """
    if method not in METHODS:
        raise ValueError(f"未知の指定方法です: {method}")
    if not instruction.strip():
        raise ValueError("編集の指示を入力してください")
    base = source.convert("RGB")
    alpha = strokes_alpha(layers, base.size)
    if method != "whole" and alpha.getbbox() is None:
        raise ValueError("赤い印で指定するときは、画像の上に編集したい場所を赤いブラシで囲んでください")
    size = edit_size(*base.size)
    prompt = build_prompt(method, instruction)
    if method == "whole":
        return EditInputs([_png(base)], ["source.png"], prompt, size)
    # エディタの合成結果（ブラウザで描いたもの）は、印の外でも画素が ±2 ほどずれるので使わず、元画像に印を重ねて作る
    composite = base.convert("RGBA")
    for layer in layers:
        if layer is not None:
            composite.alpha_composite(layer.convert("RGBA").resize(base.size))
    marked = composite.convert("RGBA")
    if marked.size != base.size:
        marked = marked.resize(base.size)
    flat = Image.new("RGB", base.size, (255, 255, 255))
    flat.paste(marked, mask=marked.getchannel("A"))
    return EditInputs([_png(flat)], ["marked.png"], prompt, size)


def to_refs(inputs: EditInputs) -> list[RefImage]:
    """送る画像を ``imagegen.RefImage`` にする（``request_image``・``save_ref_images`` にそのまま渡せる）。

    Args:
        inputs: 送る入力。

    Returns:
        list[RefImage]: 送る順の参考画像。``path`` は保存用の名前（実在のファイルではない）。
    """
    refs = []
    for data, name in zip(inputs.images, inputs.names, strict=True):
        with Image.open(io.BytesIO(data)) as im:
            w, h = im.size
        refs.append(RefImage(Path(name), data, hashlib.sha256(data).hexdigest(), w, h, ".png"))
    return refs
