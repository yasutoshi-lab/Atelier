"""Phase 3（ジョブと生成）のテストの土台。tests/conftest.py のフィクスチャに足す。

- `mock_vllm`: モック vLLM（tests/mock_vllm.py。ワーカーごとに 1 つのスレッドのサーバー）。
  テストごとに記録と設定を戻す。`mock_vllm.state.delay = 0.3`・`.fail = 507`・
  `.health_status = 503` で振る舞いを変え、`.state.requests` で受けた要求を見る
- `settings`: 上書き。VLLM_URL はモック、DATA_DIR と VLLM_INFO_FILE は tmp_path の中
  （**8091 の実機の vLLM には向けない**）
- `worker`: 実行係（JobWorker）を起こして `app.state.worker` に置く（lifespan の代わり）。
  起こさないテストは待ち行列に積むだけになる
- `user` / `other`: ログイン済みの利用者（`client` と `other_client`）
- `wait_job(job_id, *statuses)`: DB を見て、ジョブがその状態になるまで待つ
- `sse(client)`: SSE を読む（`async with sse(client) as s: ev, data = await s.next()`）
"""

from __future__ import annotations

import asyncio
import io
import json
import uuid
from collections.abc import AsyncIterator, Awaitable, Callable
from pathlib import Path
from typing import Any

import httpx
import pytest
from fastapi import FastAPI
from PIL import Image as PILImage

from app.config import Settings
from app.core.security import SESSION_COOKIE
from app.db.models import Job, User
from app.db.session import Database
from app.service.server import clear_remote_info
from app.worker.queue import JobWorker
from tests.conftest import ORIGIN, TEST_SECRET
from tests.mock_vllm import MockVllm


@pytest.fixture(scope="session")
def mock_vllm_server() -> AsyncIterator[MockVllm]:
    with MockVllm() as server:
        yield server


@pytest.fixture
def mock_vllm(mock_vllm_server: MockVllm) -> MockVllm:
    mock_vllm_server.state.reset()
    # つなぎ先から読んだモデルの情報（5 秒使い回す）を、テストごとに捨てる（#141）
    clear_remote_info()
    return mock_vllm_server


@pytest.fixture
def settings(database_url: str, mock_vllm: MockVllm, tmp_path: Path) -> Settings:
    return Settings(
        DATABASE_URL=database_url,
        SESSION_SECRET=TEST_SECRET,
        ALLOWED_ORIGINS=[ORIGIN],
        COOKIE_SECURE=False,
        DEBUG=False,
        VLLM_URL=mock_vllm.url,
        VLLM_INFO_FILE=tmp_path / "server.json",
        DATA_DIR=tmp_path / "data",
    )


@pytest.fixture
async def worker(app: FastAPI, database: Database, settings: Settings) -> AsyncIterator[JobWorker]:
    w = JobWorker(database, settings, app.state.events, poll_seconds=0.2, video_poll_seconds=0.05)
    await w.start()
    app.state.worker = w
    yield w
    app.state.worker = None
    await w.stop()


@pytest.fixture
async def user(make_user, login_as) -> User:
    u = await make_user()
    await login_as(u)
    return u


@pytest.fixture
def other_client(make_client) -> httpx.AsyncClient:
    return make_client()


@pytest.fixture
async def other(make_user, login_as, other_client: httpx.AsyncClient) -> User:
    u = await make_user()
    await login_as(u, client=other_client)
    return u


WaitJob = Callable[..., Awaitable[Job]]


@pytest.fixture
def wait_job(database: Database) -> WaitJob:
    async def _wait(job_id: str | uuid.UUID, *statuses: str, timeout: float = 10) -> Job:
        jid = uuid.UUID(str(job_id))
        deadline = asyncio.get_running_loop().time() + timeout
        while True:
            async with database.session() as s:
                job = await s.get(Job, jid)
            assert job is not None
            if job.status in statuses:
                return job
            if asyncio.get_running_loop().time() > deadline:
                raise AssertionError(f"ジョブが {statuses} になりません（いま {job.status}）")
            await asyncio.sleep(0.03)

    return _wait


async def wait_until(pred: Callable[[], bool], timeout: float = 10) -> None:
    deadline = asyncio.get_running_loop().time() + timeout
    while not pred():
        if asyncio.get_running_loop().time() > deadline:
            raise AssertionError("条件が満たされません")
        await asyncio.sleep(0.02)


def png_bytes(color: tuple[int, int, int], size: tuple[int, int] = (64, 64)) -> bytes:
    buf = io.BytesIO()
    PILImage.new("RGB", size, color).save(buf, format="PNG")
    return buf.getvalue()


# ---------------------------------------------------------------- SSE


class SseReader:
    """ASGI のアプリを直接呼んで SSE を読む（httpx の ASGITransport は応答を溜めるため）。"""

    def __init__(self, app: FastAPI, path: str, cookies: dict[str, str]) -> None:
        cookie = "; ".join(f"{k}={v}" for k, v in cookies.items())
        self.scope = {
            "type": "http",
            "asgi": {"version": "3.0"},
            "http_version": "1.1",
            "method": "GET",
            "scheme": "http",
            "path": path,
            "raw_path": path.encode(),
            "query_string": b"",
            "root_path": "",
            "headers": [(b"host", b"test"), (b"cookie", cookie.encode())],
            "client": ("127.0.0.1", 1234),
            "server": ("test", 80),
        }
        self.app = app
        self.status: int | None = None
        self._chunks: asyncio.Queue[bytes] = asyncio.Queue()
        self._buf = ""
        self._disconnect = asyncio.Event()
        self._sent_request = False
        self._task: asyncio.Task | None = None

    async def _receive(self) -> dict[str, Any]:
        if not self._sent_request:
            self._sent_request = True
            return {"type": "http.request", "body": b"", "more_body": False}
        await self._disconnect.wait()
        return {"type": "http.disconnect"}

    async def _send(self, message: dict[str, Any]) -> None:
        if message["type"] == "http.response.start":
            self.status = message["status"]
        elif message["type"] == "http.response.body":
            self._chunks.put_nowait(message.get("body", b""))

    async def __aenter__(self) -> SseReader:
        self._task = asyncio.create_task(self.app(self.scope, self._receive, self._send))
        return self

    async def __aexit__(self, *exc: object) -> None:
        self._disconnect.set()
        assert self._task is not None
        try:
            await asyncio.wait_for(self._task, timeout=5)
        except TimeoutError:
            self._task.cancel()

    async def next(self, timeout: float = 10) -> tuple[str, Any]:
        """次のイベント（ping のコメントは飛ばす）。"""
        while True:
            while "\n\n" not in self._buf:
                chunk = await asyncio.wait_for(self._chunks.get(), timeout=timeout)
                self._buf += chunk.decode().replace("\r\n", "\n")
            block, self._buf = self._buf.split("\n\n", 1)
            event, data = "message", []
            for line in block.split("\n"):
                if line.startswith("event:"):
                    event = line[6:].strip()
                elif line.startswith("data:"):
                    data.append(line[5:].lstrip())
            if data:
                return event, json.loads("\n".join(data))

    async def until(self, pred: Callable[[str, Any], bool], timeout: float = 10) -> Any:
        """条件に合うイベントまで読み飛ばし、その data を返す。"""
        deadline = asyncio.get_running_loop().time() + timeout
        while True:
            left = deadline - asyncio.get_running_loop().time()
            if left <= 0:
                raise AssertionError("SSE のイベントが届きません")
            event, data = await self.next(timeout=left)
            if pred(event, data):
                return data


@pytest.fixture
def sse(app: FastAPI) -> Callable[[httpx.AsyncClient], SseReader]:
    def _open(client: httpx.AsyncClient, path: str = "/api/jobs/events") -> SseReader:
        token = client.cookies.get(SESSION_COOKIE)
        return SseReader(app, path, {SESSION_COOKIE: token} if token else {})

    return _open
