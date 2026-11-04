"""CLI（``cli.py``）と Web UI（``webui.py``）が共有する、画像生成 API の呼び出しと保存の処理。

起動中のサーバー（``scripts/serve.sh``）の OpenAI 互換 API（``POST /v1/images/generations``）へ
``n=1`` のリクエストを送り、PNG を ``<連番>_seed<シード>.png`` で保存して条件を ``history.jsonl`` に追記する。

Shared client helpers for the text-to-image API of a running vLLM-Omni server.
"""

from __future__ import annotations

import base64
import json
import random
import time
import urllib.error
import urllib.request
from datetime import datetime
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
MODEL = "Qwen/Qwen-Image-2.1"
DEFAULT_URL = "http://127.0.0.1:8091"
SEED_MAX = 2**31 - 1
START_HINT = "先に起動してください: scripts/serve.sh 8091（ロードに約 50 秒かかる）"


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
) -> tuple[bytes, float]:
    """1 枚生成して PNG のバイト列を返す。

    Args:
        url: サーバーの URL。
        prompt: 生成プロンプト。
        size: ``幅x高さ``。
        seed: 乱数シード。
        steps: ステップ数。
        cfg_scale: true_cfg_scale。
        negative_prompt: ネガティブプロンプト。空や None なら送らない。
        timeout: 1 リクエストのタイムアウト秒数。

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
    req = urllib.request.Request(
        f"{url}/v1/images/generations",
        data=json.dumps(body).encode(),
        headers={"Content-Type": "application/json"},
    )
    t0 = time.perf_counter()
    with urllib.request.urlopen(req, timeout=timeout) as r:
        resp = json.load(r)
    return base64.b64decode(resp["data"][0]["b64_json"]), time.perf_counter() - t0


def describe_error(e: Exception) -> str:
    """``request_image`` の例外を利用者向けの 1 行にする。

    Args:
        e: 捕まえた例外。

    Returns:
        str: エラーの説明。
    """
    if isinstance(e, urllib.error.HTTPError):
        return f"HTTP {e.code} {e.read().decode(errors='replace')[:300]}"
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
