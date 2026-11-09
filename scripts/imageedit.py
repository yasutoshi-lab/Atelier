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
from dataclasses import dataclass
from pathlib import Path

from PIL import Image, ImageChops

from imagegen import RefImage

METHODS = ("whole", "mark")
MARK_COLOR = "#ff0000"
# 印のときに指示の後ろへ足す定型文。決め手は定型文ではなく指示の書き方で、白いマグカップ 3 つの左を囲み、
# ほかに目立つ緑のマグカップがある画像では、「Change the color of the mug to red.」は 4 回中 0 回、
# 「Change the color of the circled mug to red.」は 4 回中 4 回、囲んだマグカップだけが変わった（2026-11-09）。
# 「赤い円の内側だけを編集する」などの前置きを足すと、circled と書いても 0〜3 回に下がった（doc/usage.md）
MARK_SUFFIX = "Remove the red circle. Keep everything else unchanged."
# 指示が円で物を指しているかを見る語
MARK_WORDS = ("circle", "circled")
# 出力サイズの上限の目安（画素数）。元画像がこれより大きければ縦横比を保って縮める。VRAM 16 GB の既定の構成で
# 参考画像を使うときの実績（1184×896 前後）に合わせ、約 1024×1024 の 1.5 倍までにする
MAX_EDIT_AREA = int(1024 * 1024 * 1.5)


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


def edit_size(width: int, height: int) -> str:
    """元画像の大きさから出力サイズを決める（32 の倍数・画素数は ``MAX_EDIT_AREA`` まで）。

    Args:
        width: 元画像の幅。
        height: 元画像の高さ。

    Returns:
        str: ``幅x高さ``。
    """
    scale = min(1.0, (MAX_EDIT_AREA / (width * height)) ** 0.5)
    w = max(32, round(width * scale / 32) * 32)
    h = max(32, round(height * scale / 32) * 32)
    return f"{w}x{h}"


def strokes_alpha(layers: list[Image.Image], size: tuple[int, int]) -> Image.Image:
    """エディタで描いたレイヤーを重ね、描いた画素を 255 にした 8 ビットの画像にする。

    Args:
        layers: エディタのレイヤー（RGBA）。
        size: 元画像の大きさ。

    Returns:
        PIL.Image.Image: モード ``L``。描いた画素が 255。
    """
    alpha = Image.new("L", size, 0)
    for layer in layers or []:
        if layer is None:
            continue
        a = layer.convert("RGBA").getchannel("A")
        if a.size != size:
            a = a.resize(size, Image.NEAREST)
        alpha = ImageChops.lighter(alpha, a.point(lambda v: 255 if v > 0 else 0))
    return alpha


def build_prompt(method: str, instruction: str) -> str:
    """指定方法に合わせて、送るプロンプトを組み立てる。

    Args:
        method: ``whole`` / ``mark``。
        instruction: 利用者の指示（英語を想定）。

    Returns:
        str: 送るプロンプト。

    Raises:
        ValueError: 未知の指定方法の場合。
    """
    instruction = instruction.strip()
    if method == "whole":
        return instruction
    if method == "mark":
        return f"{instruction} {MARK_SUFFIX}"
    raise ValueError(f"未知の指定方法です: {method}")


# エディタの元画像と、元のファイルを同じ画像とみなす画素の差の上限（ブラウザのキャンバスを経由した丸め誤差）
SAME_TOLERANCE = 2


def same_pixels(image: Image.Image, path: str | Path) -> bool:
    """画像と、ファイルの画像がほぼ同じ（大きさが同じで、画素の差が ``SAME_TOLERANCE`` 以下）かを返す。

    Args:
        image: エディタの元画像。
        path: 比べるファイル。

    Returns:
        bool: ほぼ同じなら True。読めなければ False。
    """
    try:
        with Image.open(path) as f:
            other = f.convert("RGB")
    except OSError:
        return False
    mine = image.convert("RGB")
    if mine.size != other.size:
        return False
    diff = ImageChops.difference(mine, other).getextrema()
    return max(hi for _, hi in diff) <= SAME_TOLERANCE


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


def mark_hint(method: str, instruction: str) -> str | None:
    """印で指定しているのに、指示が円で物を指していなければ、書き方の注意を返す。

    Args:
        method: ``whole`` / ``mark``。
        instruction: 利用者の指示。

    Returns:
        str | None: 注意の文。問題が無ければ None。
    """
    if method != "mark" or not instruction.strip():
        return None
    if any(w in instruction.lower() for w in MARK_WORDS):
        return None
    return (
        "指示の中で、編集する物を「the circled mug」「the object inside the red circle」のように円で指してください。"
        "「the mug」だけだと、ほかの目立つ物が変わることがあります"
    )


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
