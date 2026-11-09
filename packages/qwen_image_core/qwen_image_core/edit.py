"""Web UI・API の編集で使う、指定方法・印・プロンプト・出力サイズの純粋な処理。

Qwen-Image-2.1 のパイプラインには mask の引数が無く、編集する場所は画像そのもので伝える。
``mark``（印）では元画像に赤い印を描き込み、指示の後ろに ``MARK_SUFFIX`` を足す（詳しくは ``scripts/imageedit.py``）。

Pure helpers for the edit flow (methods, stroke mask, prompt, output size) shared by ``scripts/`` and the Atelier API.
"""

from __future__ import annotations

from pathlib import Path

from PIL import Image, ImageChops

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
