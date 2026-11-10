"""vLLM クライアントの説明文の stream（`VllmClient.describe(on_partial=...)`）。

モックの vLLM では作りにくい応答（stream に対応していない古い plugin の JSON、途中の `error`、
`done` の前に切れる）を httpx.MockTransport で返す。
"""

import json
from pathlib import Path

import httpx
import pytest
from qwen_image_core import RefImage

from app.db.enums import JobErrorKind
from app.worker.vllm_client import VllmClient, VllmError

REF = RefImage(path=Path("a.png"), data=b"png", sha256="0", width=1, height=1)


def _sse(*events: tuple[str, dict]) -> bytes:
    return b"".join(
        f"event: {e}\ndata: {json.dumps(d, ensure_ascii=False)}\n\n".encode() for e, d in events
    )


def _client(handler) -> VllmClient:
    return VllmClient("http://vllm.test", transport=httpx.MockTransport(handler))


async def _describe(client: VllmClient) -> tuple[dict, list[str]]:
    seen: list[str] = []

    async def on_partial(text: str) -> None:
        seen.append(text)

    async with client:
        res = await client.describe(
            [REF], "p", max_tokens=8, temperature=0.0, on_partial=on_partial
        )
    return res, seen


DONE = {"text": "猫が寝ている", "usage": {"completion_tokens": 3}, "seconds": 1.0}


async def test_stream_partials_then_done() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        assert b'name="stream"\r\n\r\ntrue' in request.content
        body = _sse(("partial", {"text": "猫"}), ("partial", {"text": "猫が"}), ("done", DONE))
        return httpx.Response(200, content=body, headers={"content-type": "text/event-stream"})

    res, seen = await _describe(_client(handler))
    assert res == DONE and seen == ["猫", "猫が"]


async def test_old_plugin_returns_json() -> None:
    """stream を知らない vLLM は JSON で返す。途中の文なしで終わる。"""
    res, seen = await _describe(_client(lambda r: httpx.Response(200, json=DONE)))
    assert res == DONE and seen == []


async def test_error_event_is_classified() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        body = _sse(
            ("partial", {"text": "猫"}),
            ("error", {"error": {"message": "VRAM が足りません"}, "status": 507}),
        )
        return httpx.Response(200, content=body, headers={"content-type": "text/event-stream"})

    with pytest.raises(VllmError) as e:
        await _describe(_client(handler))
    assert e.value.kind == JobErrorKind.VRAM and e.value.status == 507


async def test_cut_before_done() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        body = _sse(("partial", {"text": "猫"}))
        return httpx.Response(200, content=body, headers={"content-type": "text/event-stream"})

    with pytest.raises(VllmError) as e:
        await _describe(_client(handler))
    assert e.value.kind == JobErrorKind.SERVER_STOPPED


async def test_http_error_before_stream() -> None:
    with pytest.raises(VllmError) as e:
        await _describe(_client(lambda r: httpx.Response(400, json={"error": {"message": "x"}})))
    assert e.value.kind == JobErrorKind.INVALID
