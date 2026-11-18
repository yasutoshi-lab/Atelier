"""CLI（``cli.py``・``describe.py``・``translate.py``）が共有する、画像生成 API の呼び出しと保存の処理。

起動中のサーバー（``scripts/serve.sh``）の OpenAI 互換 API へ ``n=1`` のリクエストを送り、
PNG を ``<連番>_seed<シード>.png`` で保存して条件を ``history.jsonl`` に追記する。
参考画像が無ければ ``POST /v1/images/generations``（JSON）、あれば ``POST /v1/images/edits``（multipart/form-data）へ送る。
参考画像は PNG・JPEG・WebP ならそのまま送り、iPhone の HEIC などそれ以外の形式と、EXIF に回転の指定がある写真は、
回転を反映して JPEG（透過があれば PNG）に変換してから送る。
画像の説明文（image-to-text）は ``POST /v1/images/describe`` へ同じ multipart/form-data で送る（``describe.py``）。
プロンプトの翻訳（日本語↔英語）は ``POST /v1/text/translate`` へ JSON で送る（``translate.py``）。

Shared client helpers for the text-to-image and image-conditioned APIs of a running vLLM-Omni server.
"""

from __future__ import annotations

import base64
import io
import json
import sys as _sys
import time
import urllib.error
import urllib.request
import uuid
from datetime import datetime
from pathlib import Path

try:
    import qwen_image_core  # noqa: F401
except ModuleNotFoundError:
    # .venv に packages/qwen_image_core がまだ入っていないとき（requirements.txt の -e を入れる前）は、
    # リポジトリの中を直接読む。入れてあればこの経路は使わない。
    _sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "packages" / "qwen_image_core"))

# I/O や HTTP を伴わない処理（参考画像の正規化・サイズ・シード・文字種）は qwen_image_core に移した。
# ほかのスクリプト（cli.py・describe.py・translate.py・bench/）が ``from imagegen import …`` で
# 使えるよう、同じ名前で再エクスポートする
from qwen_image_core.images import (  # noqa: F401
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
from qwen_image_core.seed import SEED_MAX, pick_seed  # noqa: F401
from qwen_image_core.text import JAPANESE_CHARS, has_japanese  # noqa: F401

PROJECT_ROOT = Path(__file__).resolve().parent.parent
MODEL = "Qwen/Qwen-Image-2.1"
DEFAULT_URL = "http://127.0.0.1:8091"
START_HINT = "先に起動してください: scripts/serve.sh 8091（ロードに約 50 秒かかる）"
# VRAM が足りないときの案内（モデル種別ごと。#144）。数値は Qwen-Image-2.1 の実測（2026-11-06）
OOM_HINTS = {
    "qwen": (
        "VRAM が足りません。参考画像を入れると DiT が扱うトークンと K/V が増える。VRAM 16 GB で収まるのは、"
        "既定の Q5_K_M・full-layer・QWEN_PREFIX_KV=fp8_v で参考画像 2 枚まで。3 枚使うときはサーバーを QWEN_PREFIX_KV=fp8 で"
        "起動し直す（4 枚は収まらない）。te-layer では 1 枚でも CFG > 1.0 は収まらない"
    ),
    # MiniMax-H3-Image は prefix KV・CFG を使わない。参考画像 1 枚ごとに VRAM のピークが 0.4 GiB ほど増えた（#95、full-layer）
    "minimax": (
        "VRAM が足りません。参考画像を入れると、1 枚ごとに VRAM を多く使う。参考画像を減らすか、サーバーを full-layer"
        "（ATELIER_MODEL_TYPE=minimax QWEN_OFFLOAD=full-layer）か小さい量子化（QWEN_QUANT・QWEN_TE_QUANT）で起動し直す"
    ),
}
OOM_HINT = OOM_HINTS["qwen"]  # 旧名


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


def request_image(
    url: str,
    prompt: str,
    *,
    size: str,
    seed: int,
    steps: int,
    cfg_scale: float | None,
    negative_prompt: str | None,
    timeout: float,
    images: list[RefImage] | None = None,
    metrics: dict | None = None,
    model: str = MODEL,
    extra: dict | None = None,
) -> tuple[bytes, float]:
    """1 枚生成して PNG のバイト列を返す。

    参考画像が無ければ ``/v1/images/generations``、あれば ``/v1/images/edits`` に送る。

    Args:
        url: サーバーの URL。
        prompt: 生成プロンプト。
        size: ``幅x高さ``。
        seed: 乱数シード。
        steps: ステップ数。
        cfg_scale: true_cfg_scale。None なら送らない（MiniMax-H3-Image は CFG を受け付けない。#92）。
        negative_prompt: ネガティブプロンプト。空や None なら送らない。
        timeout: 1 リクエストのタイムアウト秒数。
        images: 参考画像（最大 ``MAX_REF_IMAGES`` 枚）。None や空なら text-to-image。
        metrics: 渡すと、サーバーが返す ``metrics``（``peak_memory_mb`` など）をこの dict に書き込む。
        model: サーバーのモデル名（``serve.sh`` の ``--served-model-name``。モデル種別のベースモデルの名前）。
        extra: 本文に足す値（MiniMax-H3-Image の ``generator_device`` など。``min_generation_area`` のようなモデル固有の値は ``{"extra_params": {...}}`` で渡す。#95）。

    Returns:
        tuple[bytes, float]: PNG データと所要秒数。

    Raises:
        urllib.error.HTTPError: サーバーがエラーを返した場合。
        urllib.error.URLError: 接続に失敗した場合。
        TimeoutError: 応答が ``timeout`` 秒以内に返らなかった場合。
    """
    body = {
        "model": model,
        "prompt": prompt,
        "size": size,
        "n": 1,
        "seed": seed,
        "num_inference_steps": steps,
        "response_format": "b64_json",
        "output_format": "png",
    }
    if cfg_scale is not None:
        body["true_cfg_scale"] = cfg_scale
    body.update(extra or {})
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


def describe_error(e: Exception, model_type: str | None = None) -> str:
    """``request_image`` の例外を利用者向けの 1 行にする。

    Args:
        e: 捕まえた例外。
        model_type: サーバーのモデル種別（qwen・minimax）。VRAM 不足の案内を分ける。None なら qwen。

    Returns:
        str: エラーの説明。
    """
    if isinstance(e, urllib.error.HTTPError):
        body = e.read().decode(errors="replace")
        msg = f"HTTP {e.code} {body[:300]}"
        if "out of memory" in body:
            msg += f"\n{OOM_HINTS.get(model_type or 'qwen', OOM_HINT)}"
        return msg
    if isinstance(e, TimeoutError) or isinstance(getattr(e, "reason", None), TimeoutError):
        return f"タイムアウトしました（{e}）"
    if isinstance(e, (ValueError, KeyError, IndexError)):
        return f"サーバーの応答を読めませんでした（{type(e).__name__}: {e}）"
    return str(e)


def new_output_dir(label: str) -> Path:
    """``outputs/<日時>_<label>/`` のパスを返す（作成はしない）。

    Args:
        label: ディレクトリ名の末尾（``cli`` など）。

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
