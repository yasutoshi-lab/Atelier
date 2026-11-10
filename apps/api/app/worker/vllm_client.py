"""vLLM-Omni への HTTP（設計 5.2 節）。httpx・非同期。

送る形は `scripts/imagegen.py` の `request_image`・`request_description`・`request_translation`
と同じ（JSON と multipart の組み立て。参考画像は `image[]` に渡した順で並べる）。

- 参考画像が無ければ `POST /v1/images/generations`（JSON）、あれば `POST /v1/images/edits`
  （multipart）。どちらも n=1（n 枚は実行係が 1 枚ずつ送る）
- 説明文は `POST /v1/images/describe`（multipart）、翻訳は `POST /v1/text/translate`（JSON）
- 状態は `GET /health`・`GET /v1/models`

失敗はすべて `VllmError` にし、`kind`（`JobErrorKind`）に分類する:
    vram            HTTP 507、または本文に "out of memory"（CUDA OOM）
    timeout         応答が時間内に返らない
    server_stopped  つながらない・途中で切れた・502/503/504
    invalid         400/404/413/422（入力が受け付けられない）
    unknown         それ以外（応答の形が違うなど）

タイムアウト（設計 5.3 節）: 1 枚 30 分（`scripts/cli.py` の既定）、説明文 5 分、翻訳 2 分。
"""

from __future__ import annotations

import base64
import time
from collections.abc import Sequence
from dataclasses import dataclass, field
from typing import Any

import httpx
from qwen_image_core import RefImage

from app.db.enums import JobErrorKind

MODEL = "Qwen/Qwen-Image-2.1"

IMAGE_TIMEOUT = 30 * 60.0
DESCRIBE_TIMEOUT = 5 * 60.0
TRANSLATE_TIMEOUT = 2 * 60.0
HEALTH_TIMEOUT = 2.0
CONNECT_TIMEOUT = 5.0

_OOM_WORDS = ("out of memory", "outofmemory")


class VllmError(Exception):
    """vLLM の呼び出しの失敗。`kind` が画面の文言の鍵（jobs.error_kind）になる。"""

    def __init__(self, kind: JobErrorKind, message: str, *, status: int | None = None) -> None:
        super().__init__(message)
        self.kind = kind
        self.message = message
        self.status = status


@dataclass
class ImageResult:
    png: bytes
    seconds: float
    metrics: dict[str, Any] = field(default_factory=dict)


def classify_status(status: int, body: str) -> JobErrorKind:
    """HTTP の失敗の応答を error_kind にする。"""
    lower = body.lower()
    if status == 507 or any(w in lower for w in _OOM_WORDS):
        return JobErrorKind.VRAM
    if status in (502, 503, 504):
        return JobErrorKind.SERVER_STOPPED
    if status in (400, 404, 413, 422):
        return JobErrorKind.INVALID
    return JobErrorKind.UNKNOWN


def classify_exception(e: Exception) -> VllmError:
    """httpx の例外を VllmError にする（HTTP の応答が無い失敗）。"""
    if isinstance(e, VllmError):
        return e
    if isinstance(e, httpx.ConnectTimeout | httpx.ConnectError):
        return VllmError(JobErrorKind.SERVER_STOPPED, f"vLLM につながりません（{e}）")
    if isinstance(e, httpx.TimeoutException):
        return VllmError(JobErrorKind.TIMEOUT, f"vLLM の応答が時間内に返りませんでした（{e}）")
    if isinstance(e, httpx.RemoteProtocolError | httpx.ReadError | httpx.WriteError):
        return VllmError(JobErrorKind.SERVER_STOPPED, f"vLLM との接続が切れました（{e}）")
    if isinstance(e, ValueError | KeyError | IndexError | TypeError):
        return VllmError(
            JobErrorKind.UNKNOWN, f"vLLM の応答を読めませんでした（{type(e).__name__}: {e}）"
        )
    return VllmError(JobErrorKind.UNKNOWN, f"{type(e).__name__}: {e}")


def _image_files(images: Sequence[RefImage]) -> list[tuple[str, tuple[str, bytes, str]]]:
    # ファイル名はサーバーでは使わない。imagegen._multipart と同じく連番にする
    return [("image[]", (f"image{i}{ref.ext}", ref.data, ref.mime)) for i, ref in enumerate(images)]


def _form(fields: dict[str, Any]) -> dict[str, str]:
    # imagegen._multipart は f"{value}" で送る（1.0 → "1.0"）
    return {k: f"{v}" for k, v in fields.items()}


class VllmClient:
    """vLLM-Omni の OpenAI 互換 API。`async with VllmClient(url) as c:` か `aclose()` で閉じる。"""

    def __init__(
        self,
        base_url: str,
        *,
        image_timeout: float = IMAGE_TIMEOUT,
        describe_timeout: float = DESCRIBE_TIMEOUT,
        translate_timeout: float = TRANSLATE_TIMEOUT,
        health_timeout: float = HEALTH_TIMEOUT,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        self.base_url = base_url.rstrip("/")
        self.image_timeout = image_timeout
        self.describe_timeout = describe_timeout
        self.translate_timeout = translate_timeout
        self.health_timeout = health_timeout
        self._http = httpx.AsyncClient(base_url=self.base_url, transport=transport)

    async def __aenter__(self) -> VllmClient:
        return self

    async def __aexit__(self, *exc: object) -> None:
        await self.aclose()

    async def aclose(self) -> None:
        await self._http.aclose()

    def _timeout(self, total: float) -> httpx.Timeout:
        return httpx.Timeout(total, connect=min(CONNECT_TIMEOUT, total))

    async def _post(self, path: str, timeout: float, **kwargs: Any) -> dict[str, Any]:
        try:
            res = await self._http.post(path, timeout=self._timeout(timeout), **kwargs)
        except httpx.HTTPError as e:
            raise classify_exception(e) from e
        if res.status_code >= 400:
            body = res.text
            kind = classify_status(res.status_code, body)
            raise VllmError(kind, f"HTTP {res.status_code} {body[:300]}", status=res.status_code)
        try:
            data = res.json()
        except ValueError as e:
            raise classify_exception(e) from e
        if not isinstance(data, dict):
            raise VllmError(JobErrorKind.UNKNOWN, "vLLM の応答が JSON のオブジェクトではありません")
        return data

    # ------------------------------------------------------------ 画像

    @staticmethod
    def image_body(
        prompt: str,
        *,
        size: str,
        seed: int,
        steps: int,
        cfg_scale: float,
        negative_prompt: str | None,
    ) -> dict[str, Any]:
        """generations / edits に送る値（imagegen.request_image と同じ）。"""
        body: dict[str, Any] = {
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
        return body

    async def generations(self, body: dict[str, Any]) -> ImageResult:
        """`POST /v1/images/generations`（参考画像なし）。"""
        t0 = time.perf_counter()
        data = await self._post("/v1/images/generations", self.image_timeout, json=body)
        return self._image_result(data, time.perf_counter() - t0)

    async def edits(self, body: dict[str, Any], images: Sequence[RefImage]) -> ImageResult:
        """`POST /v1/images/edits`（参考画像あり。`image[]` は渡した順）。"""
        t0 = time.perf_counter()
        data = await self._post(
            "/v1/images/edits",
            self.image_timeout,
            data=_form(body),
            files=_image_files(images),
        )
        return self._image_result(data, time.perf_counter() - t0)

    async def generate_image(
        self,
        prompt: str,
        *,
        size: str,
        seed: int,
        steps: int,
        cfg_scale: float,
        negative_prompt: str | None = None,
        images: Sequence[RefImage] | None = None,
    ) -> ImageResult:
        """1 枚作る。参考画像があれば edits、無ければ generations（imagegen.request_image）。"""
        body = self.image_body(
            prompt,
            size=size,
            seed=seed,
            steps=steps,
            cfg_scale=cfg_scale,
            negative_prompt=negative_prompt,
        )
        if images:
            return await self.edits(body, images)
        return await self.generations(body)

    @staticmethod
    def _image_result(data: dict[str, Any], seconds: float) -> ImageResult:
        try:
            png = base64.b64decode(data["data"][0]["b64_json"], validate=True)
        except (KeyError, IndexError, TypeError, ValueError) as e:
            raise classify_exception(e) from e
        metrics = data.get("metrics")
        return ImageResult(
            png=png, seconds=seconds, metrics=metrics if isinstance(metrics, dict) else {}
        )

    # ------------------------------------------------------------ 文字

    async def describe(
        self,
        images: Sequence[RefImage],
        prompt: str,
        *,
        max_tokens: int,
        temperature: float,
    ) -> dict[str, Any]:
        """`POST /v1/images/describe`。`text`・`usage`・`seconds` を返す。"""
        fields = {"prompt": prompt, "max_tokens": max_tokens, "temperature": temperature}
        data = await self._post(
            "/v1/images/describe",
            self.describe_timeout,
            data=_form(fields),
            files=_image_files(images),
        )
        if not isinstance(data.get("text"), str):
            raise VllmError(JobErrorKind.UNKNOWN, "説明文の応答に text がありません")
        return data

    async def translate(self, text: str, target: str) -> dict[str, Any]:
        """`POST /v1/text/translate`。`text`・`usage`・`seconds` を返す。"""
        data = await self._post(
            "/v1/text/translate", self.translate_timeout, json={"text": text, "target": target}
        )
        if not isinstance(data.get("text"), str):
            raise VllmError(JobErrorKind.UNKNOWN, "翻訳の応答に text がありません")
        return data

    # ------------------------------------------------------------ 状態

    async def health(self) -> int | None:
        """`GET /health` の HTTP の状態。つながらなければ None。"""
        try:
            res = await self._http.get("/health", timeout=self._timeout(self.health_timeout))
        except httpx.HTTPError:
            return None
        return res.status_code

    async def models(self) -> list[str] | None:
        """`GET /v1/models` のモデル名。つながらない・読めなければ None。"""
        try:
            res = await self._http.get("/v1/models", timeout=self._timeout(self.health_timeout))
            if res.status_code != 200:
                return None
            data = res.json()
            return [str(m["id"]) for m in data.get("data", []) if isinstance(m, dict) and "id" in m]
        except (httpx.HTTPError, ValueError, AttributeError):
            return None
