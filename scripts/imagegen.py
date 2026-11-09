"""CLI（``cli.py``）と Web UI（``webui.py``）が共有する、画像生成 API の呼び出しと保存の処理。

起動中のサーバー（``scripts/serve.sh``）の OpenAI 互換 API へ ``n=1`` のリクエストを送り、
PNG を ``<連番>_seed<シード>.png`` で保存して条件を ``history.jsonl`` に追記する。
参考画像が無ければ ``POST /v1/images/generations``（JSON）、あれば ``POST /v1/images/edits``（multipart/form-data）へ送る。
参考画像は PNG・JPEG・WebP ならそのまま送り、iPhone の HEIC などそれ以外の形式と、EXIF に回転の指定がある写真は、
回転を反映して JPEG（透過があれば PNG）に変換してから送る。
画像の説明文（image-to-text）は ``POST /v1/images/describe`` へ同じ multipart/form-data で送る（``describe.py``・Web UI）。
プロンプトの翻訳（日本語↔英語）は ``POST /v1/text/translate`` へ JSON で送る（``translate.py``・Web UI）。

Shared client helpers for the text-to-image and image-conditioned APIs of a running vLLM-Omni server.
"""

from __future__ import annotations

import base64
import hashlib
import io
import json
import math
import mimetypes
import random
import re
import time
import urllib.error
import urllib.request
import uuid
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from PIL import Image, ImageOps

try:
    # iPhone の写真（HEIC・HEIF）を Pillow で開けるようにする
    from pillow_heif import register_heif_opener
except ImportError:  # pragma: no cover  requirements.txt で入れる。無くても HEIC 以外は使える
    register_heif_opener = None
else:
    register_heif_opener()

PROJECT_ROOT = Path(__file__).resolve().parent.parent
MODEL = "Qwen/Qwen-Image-2.1"
DEFAULT_URL = "http://127.0.0.1:8091"
SEED_MAX = 2**31 - 1
START_HINT = "先に起動してください: scripts/serve.sh 8091（ロードに約 50 秒かかる）"
# Qwen-Image-2.1 のパイプラインが受け付ける参考画像の上限（vLLM-Omni の QWEN_IMAGE_21_MAX_INPUT_IMAGES）
MAX_REF_IMAGES = 4
# 出力サイズを参考画像に合わせるときの面積（パイプラインの OUTPUT_RESOLUTION の 2 乗）
AUTO_AREA = 1024 * 1024
AUTO_SIZE = "auto"
DEFAULT_SIZE = "1024x1024"
OOM_HINT = (
    "VRAM が足りません。参考画像を入れると DiT が扱うトークンと K/V が増える。VRAM 16 GB で収まるのは、"
    "既定の Q5_K_M・full-layer・QWEN_PREFIX_KV=fp8_v で参考画像 2 枚まで。3 枚使うときはサーバーを QWEN_PREFIX_KV=fp8 で"
    "起動し直す（4 枚は収まらない）。te-layer では 1 枚でも CFG > 1.0 は収まらない"
)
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


def server_problem(url: str, timeout: float = 5) -> str | None:
    """サーバーの ``/health`` を確かめ、受付できなければ理由を返す。

    Args:
        url: サーバーの URL。
        timeout: 待ち秒数。

    Returns:
        str | None: 受付可能なら None。そうでなければ利用者向けの理由（起動方法を含む）。
    """
    try:
        with urllib.request.urlopen(f"{url}/health", timeout=timeout) as r:
            if r.status == 200:
                return None
            reason = f"HTTP {r.status}"
    except urllib.error.HTTPError as e:
        reason = f"HTTP {e.code}"
    except (urllib.error.URLError, OSError) as e:
        reason = str(getattr(e, "reason", e))
    return f"サーバーに接続できません: {url}（{reason}）\n{START_HINT}"


def pick_seed(base: int | None, offset: int) -> int:
    """1 枚分のシードを決める。

    Args:
        base: 最初のシード。None ならランダム。
        offset: 何枚目か（0 始まり）。指定シードに足す。

    Returns:
        int: この 1 枚のシード。
    """
    return base + offset if base is not None else random.randint(0, SEED_MAX)


def request_image(
    url: str,
    prompt: str,
    *,
    size: str,
    seed: int,
    steps: int,
    cfg_scale: float,
    negative_prompt: str | None,
    timeout: float,
    images: list[RefImage] | None = None,
    metrics: dict | None = None,
) -> tuple[bytes, float]:
    """1 枚生成して PNG のバイト列を返す。

    参考画像が無ければ ``/v1/images/generations``、あれば ``/v1/images/edits`` に送る。

    Args:
        url: サーバーの URL。
        prompt: 生成プロンプト。
        size: ``幅x高さ``。
        seed: 乱数シード。
        steps: ステップ数。
        cfg_scale: true_cfg_scale。
        negative_prompt: ネガティブプロンプト。空や None なら送らない。
        timeout: 1 リクエストのタイムアウト秒数。
        images: 参考画像（最大 ``MAX_REF_IMAGES`` 枚）。None や空なら text-to-image。
        metrics: 渡すと、サーバーが返す ``metrics``（``peak_memory_mb`` など）をこの dict に書き込む。

    Returns:
        tuple[bytes, float]: PNG データと所要秒数。

    Raises:
        urllib.error.HTTPError: サーバーがエラーを返した場合。
        urllib.error.URLError: 接続に失敗した場合。
        TimeoutError: 応答が ``timeout`` 秒以内に返らなかった場合。
    """
    body = {
        "model": MODEL,
        "prompt": prompt,
        "size": size,
        "n": 1,
        "seed": seed,
        "num_inference_steps": steps,
        "true_cfg_scale": cfg_scale,
        "response_format": "b64_json",
        "output_format": "png",
    }
    if negative_prompt:
        body["negative_prompt"] = negative_prompt
    if images:
        data, content_type = _multipart(body, images)
        req = urllib.request.Request(f"{url}/v1/images/edits", data=data, headers={"Content-Type": content_type})
    else:
        req = urllib.request.Request(
            f"{url}/v1/images/generations",
            data=json.dumps(body).encode(),
            headers={"Content-Type": "application/json"},
        )
    t0 = time.perf_counter()
    with urllib.request.urlopen(req, timeout=timeout) as r:
        resp = json.load(r)
    sec = time.perf_counter() - t0
    if metrics is not None:
        metrics.update(resp.get("metrics") or {})
    return base64.b64decode(resp["data"][0]["b64_json"]), sec


def request_description(
    url: str,
    images: list[RefImage],
    prompt: str,
    *,
    max_tokens: int,
    temperature: float,
    timeout: float,
) -> dict:
    """画像の説明文を作らせる（``POST /v1/images/describe``）。

    Args:
        url: サーバーの URL。
        images: 説明させる画像（最大 ``MAX_REF_IMAGES`` 枚）。
        prompt: 指示文。空ならサーバー側の既定（「この画像を詳しく説明してください。」）。
        max_tokens: 生成する最大トークン数。
        temperature: 0 なら毎回同じ文、正なら揺らぎのある文になる。
        timeout: 1 リクエストのタイムアウト秒数。

    Returns:
        dict: ``text``（説明文）・``usage``（トークン数）・``seconds``（サーバー側の生成時間）。

    Raises:
        urllib.error.HTTPError: サーバーがエラーを返した場合。
        urllib.error.URLError: 接続に失敗した場合。
        TimeoutError: 応答が ``timeout`` 秒以内に返らなかった場合。
    """
    fields = {"prompt": prompt, "max_tokens": max_tokens, "temperature": temperature}
    data, content_type = _multipart(fields, images)
    req = urllib.request.Request(f"{url}/v1/images/describe", data=data, headers={"Content-Type": content_type})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.load(r)


JAPANESE_CHARS = re.compile(r"[\u3040-\u30ff\u3400-\u4dbf\u4e00-\u9fff\uff66-\uff9f]")


def has_japanese(text: str) -> bool:
    """ひらがな・カタカナ・漢字を含むか（翻訳の向きを決めるのに使う）。"""
    return bool(JAPANESE_CHARS.search(text))


def request_translation(url: str, text: str, target: str, *, timeout: float) -> dict:
    """プロンプトを翻訳させる（``POST /v1/text/translate``）。

    Args:
        url: サーバーの URL。
        text: 翻訳する文。
        target: ``en``（日本語→英語）か ``ja``（英語→日本語）。
        timeout: タイムアウト秒数。

    Returns:
        dict: ``text``（訳文）・``usage``（トークン数）・``seconds``（サーバー側の生成時間）。

    Raises:
        urllib.error.HTTPError: サーバーがエラーを返した場合。
        urllib.error.URLError: 接続に失敗した場合。
        TimeoutError: 応答が ``timeout`` 秒以内に返らなかった場合。
    """
    req = urllib.request.Request(
        f"{url}/v1/text/translate",
        data=json.dumps({"text": text, "target": target}).encode(),
        headers={"Content-Type": "application/json"},
    )
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.load(r)


def _multipart(fields: dict, images: list[RefImage]) -> tuple[bytes, str]:
    """``/v1/images/edits``・``/v1/images/describe`` 用の multipart/form-data 本文を作る。

    Args:
        fields: フォームの値（文字列にして送る）。
        images: ``image[]`` として送る画像。

    Returns:
        tuple[bytes, str]: 本文と Content-Type ヘッダーの値。
    """
    boundary = f"----qwen21-{uuid.uuid4().hex}"
    out = io.BytesIO()
    for key, value in fields.items():
        out.write(f'--{boundary}\r\nContent-Disposition: form-data; name="{key}"\r\n\r\n'.encode())
        out.write(f"{value}\r\n".encode())
    for i, ref in enumerate(images):
        # ファイル名はサーバーでは使わないので、日本語名などで壊れないよう連番にする
        name = f"image{i}{ref.ext}"
        out.write(
            f'--{boundary}\r\nContent-Disposition: form-data; name="image[]"; filename="{name}"\r\n'
            f"Content-Type: {ref.mime}\r\n\r\n".encode()
        )
        out.write(ref.data)
        out.write(b"\r\n")
    out.write(f"--{boundary}--\r\n".encode())
    return out.getvalue(), f"multipart/form-data; boundary={boundary}"


def describe_error(e: Exception) -> str:
    """``request_image`` の例外を利用者向けの 1 行にする。

    Args:
        e: 捕まえた例外。

    Returns:
        str: エラーの説明。
    """
    if isinstance(e, urllib.error.HTTPError):
        body = e.read().decode(errors="replace")
        msg = f"HTTP {e.code} {body[:300]}"
        if "out of memory" in body:
            msg += f"\n{OOM_HINT}"
        return msg
    if isinstance(e, TimeoutError) or isinstance(getattr(e, "reason", None), TimeoutError):
        return f"タイムアウトしました（{e}）"
    if isinstance(e, (ValueError, KeyError, IndexError)):
        return f"サーバーの応答を読めませんでした（{type(e).__name__}: {e}）"
    return str(e)


def new_output_dir(label: str) -> Path:
    """``outputs/<日時>_<label>/`` のパスを返す（作成はしない）。

    Args:
        label: ディレクトリ名の末尾（``cli`` / ``webui`` など）。

    Returns:
        Path: 保存先のパス。
    """
    return PROJECT_ROOT / "outputs" / f"{datetime.now():%Y%m%d-%H%M%S}_{label}"


def history_count(out_dir: Path) -> int:
    """保存先の ``history.jsonl`` の行数（＝既存の連番）を返す。

    Args:
        out_dir: 保存先。

    Returns:
        int: 行数。ファイルが無ければ 0。
    """
    history = out_dir / "history.jsonl"
    if not history.exists():
        return 0
    with history.open(encoding="utf-8") as f:
        return sum(1 for _ in f)


def save_ref_images(out_dir: Path, refs: list[RefImage]) -> list[dict]:
    """参考画像を保存先の ``refs/`` にコピーし、``history.jsonl`` に残す情報を返す。

    同じ内容の画像は 1 回だけコピーする（ファイル名は SHA-256 の先頭 16 文字）。

    Args:
        out_dir: 保存先（無ければ作る）。
        refs: 参考画像。

    Returns:
        list[dict]: 1 枚ごとの ``RefImage.record``。

    Raises:
        OSError: 書き込みに失敗した場合。
    """
    rec = []
    for ref in refs:
        rel = Path("refs") / f"{ref.sha256[:16]}{ref.ext}"
        dest = out_dir / rel
        if not dest.exists():
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_bytes(ref.data)  # 変換した画像は、送った中身を残す
        rec.append(ref.record(rel.as_posix()))
    return rec


def save_image(out_dir: Path, index: int, png: bytes, record: dict, cfg_tag: str = "") -> Path:
    """PNG を ``<連番>_seed<シード><cfg_tag>.png`` で保存し、条件を ``history.jsonl`` に 1 行追記する。

    Args:
        out_dir: 保存先（無ければ作る）。
        index: ファイルの連番（1 始まり）。
        png: PNG データ。
        record: 生成条件。``seed`` を含むこと。``file`` と ``created`` はここで先頭・末尾に足す。
        cfg_tag: ファイル名のシードの後ろに付ける文字列（``_cfg4.00`` など）。

    Returns:
        Path: 保存した画像のパス。

    Raises:
        OSError: 書き込みに失敗した場合。
    """
    out_dir.mkdir(parents=True, exist_ok=True)
    path = out_dir / f"{index:03d}_seed{record['seed']}{cfg_tag}.png"
    path.write_bytes(png)
    line = {"file": path.name, **record, "created": datetime.now().isoformat(timespec="seconds")}
    with (out_dir / "history.jsonl").open("a", encoding="utf-8") as f:
        f.write(json.dumps(line, ensure_ascii=False) + "\n")
    return path
