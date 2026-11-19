"""テストと e2e 用のモック vLLM（実装計画 3 節）。GPU もモデルも使わない。

口:
    GET  /health                    200（`health_status` で変えられる。503 で「読み込み中」）
    GET  /v1/models                 {"data": [{"id": "Qwen/Qwen-Image-2.1"}]}
    POST /v1/images/generations     JSON。小さい PNG（シードで色が変わる）を b64_json で返す
    POST /v1/images/edits           multipart（`image[]`）。同上
    POST /v1/images/describe        multipart。{"text", "usage", "seconds"}。completion_tokens は
                                    `describe_tokens`（既定 5）と max_tokens の小さいほう。
                                    `stream=true` なら SSE（単語を 1 つずつ足した `partial` を
                                    `stream_step` 秒おきに送り、最後に `done`）
    POST /v1/text/translate         JSON {text, target}。{"text": "[en] …", "usage", "seconds"}
    POST /v1/videos                 multipart（`input_reference` は任意）。{"id", "status": "queued"}（#160）
                                    continue_from が無い動画なら 400（#163）
    GET  /v1/videos/{id}            `delay` 秒たつまで in_progress、たてば completed（`fail` なら failed）
    GET  /v1/videos/{id}/content    小さい mp4（要求の幅・高さの 1/16、num_frames / 20 フレーム、
                                    num_frames / 24 秒の無音の AAC）
    DELETE /v1/videos/{id}          記録して消す

PNG の大きさは要求の size の 1/64（1024x1024 → 16x16。縦横比は保つ）。
受けた要求は記録する（パス・JSON かフォームの値・`image[]` の順番と SHA-256・大きさ・時刻）。
`image[]` の中身は `state.blobs[sha256]`（バイト列。JSON には出さない）に残る。
同時に処理している数の最大（`max_in_flight`）も数える（1 件ずつ送られているかを確かめる）。

## 振る舞いを変える

- 環境変数（単独で起動するとき）: `MOCK_VLLM_DELAY`（秒。画像・説明・翻訳の 1 件ごとに待つ）、
  `MOCK_VLLM_FAIL`（HTTP の状態。`507` で VRAM 不足 = CUDA out of memory を返す。
  画像の口だけ）
- 動いている最中に: `POST /_mock/config` に `{"delay": 0.5, "fail": 507, "health_status": 503,
  "describe_text": "…", "describe_tokens": 512, "stream_step": 0.2}`（送った鍵だけ変わる。
  `fail: null` で戻す）
- 記録: `GET /_mock/requests`（一覧と max_in_flight）、`DELETE /_mock/requests`
  （記録を消し、設定を起動時の値に戻す）

## 単独のサーバーとして（e2e）

    cd apps/api
    uv run python -m tests.mock_vllm --port 8199                 # 既定 127.0.0.1
    MOCK_VLLM_DELAY=2 uv run python -m tests.mock_vllm --port 8199
    uv run python -m tests.mock_vllm --port 8199 --delay 2 --fail 507

Backend は `VLLM_URL=http://127.0.0.1:8199` で向ける。

## pytest のフィクスチャとして

`tests/jobs/conftest.py` の `mock_vllm`（`MockVllm`。`.url`・`.state`）。xdist のワーカーごとに
1 つ、空いているポートで別スレッドに起こし、テストごとに記録と設定を戻す。
"""

from __future__ import annotations

import argparse
import asyncio
import base64
import hashlib
import io
import json
import os
import socket
import threading
import time
from dataclasses import dataclass, field
from typing import Any

import uvicorn
from PIL import Image
from starlette.applications import Starlette
from starlette.requests import Request
from starlette.responses import JSONResponse, Response, StreamingResponse
from starlette.routing import Route

MODEL_ID = "Qwen/Qwen-Image-2.1"
OOM_MESSAGE = "CUDA out of memory. Tried to allocate 2.00 GiB (mock)"


@dataclass
class MockState:
    delay: float = 0.0
    fail: int | None = None
    health_status: int = 200
    # 説明文の応答（None なら "mock description of N image(s)"・completion_tokens 5）
    describe_text: str | None = None
    describe_tokens: int | None = None
    # stream のとき、partial を送る間隔（秒）
    stream_step: float = 0.02
    # GET /v1/atelier/server の応答（None なら 404。プラグインの server_info.py の代わり。#141）と
    # /v1/models のモデル名
    server_info: dict[str, Any] | None = None
    model_id: str = MODEL_ID
    requests: list[dict[str, Any]] = field(default_factory=list)
    # 受けた image[] の中身（sha256 → bytes）
    blobs: dict[str, bytes] = field(default_factory=dict)
    in_flight: int = 0
    max_in_flight: int = 0
    # 受け付けた動画（id → 受けた時刻と値）
    videos: dict[str, dict[str, Any]] = field(default_factory=dict)
    lock: threading.Lock = field(default_factory=threading.Lock)
    # reset() で戻す値（起動時の設定）
    base_delay: float = 0.0
    base_fail: int | None = None

    @classmethod
    def from_env(cls) -> MockState:
        fail = os.environ.get("MOCK_VLLM_FAIL")
        state = cls()
        state.configure(
            delay=float(os.environ.get("MOCK_VLLM_DELAY", "0") or 0),
            fail=int(fail) if fail else None,
        )
        return state

    def configure(self, *, delay: float, fail: int | None) -> None:
        """起動時の設定（reset で戻る値）も変える。"""
        self.delay = self.base_delay = delay
        self.fail = self.base_fail = fail

    def reset(self) -> None:
        """記録を消し、設定を起動時の値に戻す。"""
        with self.lock:
            self.delay = self.base_delay
            self.fail = self.base_fail
            self.health_status = 200
            self.describe_text = None
            self.describe_tokens = None
            self.stream_step = 0.02
            self.server_info = None
            self.model_id = MODEL_ID
            self.requests.clear()
            self.blobs.clear()
            self.videos.clear()
            self.in_flight = 0
            self.max_in_flight = 0

    def record(self, entry: dict[str, Any]) -> None:
        with self.lock:
            self.requests.append(entry)

    def paths(self, path: str) -> list[dict[str, Any]]:
        with self.lock:
            return [r for r in self.requests if r["path"] == path]

    @property
    def image_requests(self) -> list[dict[str, Any]]:
        with self.lock:
            return [
                r
                for r in self.requests
                if r["path"].startswith("/v1/images/") and r["path"] != "/v1/images/describe"
            ]


def seed_color(seed: int) -> tuple[int, int, int]:
    h = hashlib.sha256(str(seed).encode()).digest()
    return h[0], h[1], h[2]


def make_png(size: str, seed: int) -> bytes:
    try:
        w, h = (int(v) for v in size.lower().split("x"))
    except ValueError:
        w, h = 1024, 1024
    im = Image.new("RGB", (max(1, w // 64), max(1, h // 64)), seed_color(seed))
    buf = io.BytesIO()
    im.save(buf, format="PNG")
    return buf.getvalue()


def make_mp4(width: int, height: int, frames: int, seed: int, *, audio: bool = True) -> bytes:
    """小さい mp4（H.264。幅・高さは偶数にそろえる）。

    `audio` なら num_frames / 24 秒の無音の AAC も入れる。
    """
    import av
    import numpy as np

    w, h = max(2, width // 16 // 2 * 2), max(2, height // 16 // 2 * 2)
    buf = io.BytesIO()
    with av.open(buf, "w", format="mp4") as c:
        st = c.add_stream("libx264", rate=24)
        st.width, st.height, st.pix_fmt = w, h, "yuv420p"
        ast = c.add_stream("aac", rate=32000, layout="stereo") if audio else None
        for _ in range(max(1, frames // 20)):
            frame = av.VideoFrame.from_image(Image.new("RGB", (w, h), seed_color(seed)))
            for pkt in st.encode(frame):
                c.mux(pkt)
        for pkt in st.encode():
            c.mux(pkt)
        if ast is not None:
            n = round(frames / 24 * 32000)
            for start in range(0, n, 1024):
                af = av.AudioFrame.from_ndarray(
                    np.zeros((2, 1024), dtype=np.float32), format="fltp", layout="stereo"
                )
                af.sample_rate, af.pts = 32000, start
                for pkt in ast.encode(af):
                    c.mux(pkt)
            for pkt in ast.encode(None):
                c.mux(pkt)
    return buf.getvalue()


def create_mock_app(state: MockState | None = None) -> Starlette:
    state = state or MockState.from_env()

    async def _busy(entry: dict[str, Any]) -> None:
        with state.lock:
            state.in_flight += 1
            state.max_in_flight = max(state.max_in_flight, state.in_flight)
        state.record(entry)
        try:
            if state.delay:
                await asyncio.sleep(state.delay)
        finally:
            with state.lock:
                state.in_flight -= 1
                entry["finished_at"] = time.time()

    def _fail_response() -> Response | None:
        if state.fail is None:
            return None
        if state.fail == 507:
            body = {"error": {"message": OOM_MESSAGE, "type": "OutOfMemoryError", "code": 507}}
        else:
            body = {"error": {"message": f"mock failure {state.fail}", "code": state.fail}}
        return JSONResponse(body, status_code=state.fail)

    async def _form(request: Request) -> tuple[dict[str, str], list[dict[str, Any]]]:
        form = await request.form()
        fields: dict[str, str] = {}
        images: list[dict[str, Any]] = []
        for key, value in form.multi_items():
            if key in ("image[]", "input_reference") and not isinstance(value, str):
                data = await value.read()
                sha = hashlib.sha256(data).hexdigest()
                try:
                    with Image.open(io.BytesIO(data)) as im:
                        width, height = im.size
                except Exception:  # noqa: BLE001  画像でなくても記録はする
                    width = height = None
                with state.lock:
                    state.blobs[sha] = data
                images.append(
                    {
                        "field": key,
                        "filename": value.filename,
                        "content_type": value.content_type,
                        "sha256": sha,
                        "bytes": len(data),
                        "width": width,
                        "height": height,
                    }
                )
            elif isinstance(value, str):
                fields[key] = value
            else:
                # 潜在表現の編集（#165）: マスクは中身（JSON）、元の動画は大きさを残す
                data = await value.read()
                fields[key] = data.decode() if key.endswith("_mask") else f"<{len(data)} bytes>"
        return fields, images

    def _image_response(size: str, seed: int) -> JSONResponse:
        png = make_png(size, seed)
        return JSONResponse(
            {
                "created": int(time.time()),
                "data": [{"b64_json": base64.b64encode(png).decode()}],
                "metrics": {"peak_memory_mb": 1234.5},
            }
        )

    async def health(_: Request) -> Response:
        return Response(status_code=state.health_status)

    async def models(_: Request) -> JSONResponse:
        return JSONResponse({"object": "list", "data": [{"id": state.model_id, "object": "model"}]})

    async def atelier_server(_: Request) -> JSONResponse:
        if state.server_info is None:
            return JSONResponse({"error": {"message": "server.json がありません"}}, status_code=404)
        return JSONResponse(state.server_info)

    async def generations(request: Request) -> Response:
        body = await request.json()
        entry = {"path": request.url.path, "json": body, "images": [], "at": time.time()}
        await _busy(entry)
        if (fail := _fail_response()) is not None:
            return fail
        return _image_response(str(body.get("size", "1024x1024")), int(body.get("seed", 0)))

    async def edits(request: Request) -> Response:
        fields, images = await _form(request)
        entry = {"path": request.url.path, "form": fields, "images": images, "at": time.time()}
        await _busy(entry)
        if (fail := _fail_response()) is not None:
            return fail
        return _image_response(fields.get("size", "1024x1024"), int(fields.get("seed", "0")))

    async def describe(request: Request) -> Response:
        fields, images = await _form(request)
        entry = {"path": request.url.path, "form": fields, "images": images, "at": time.time()}
        await _busy(entry)
        text = state.describe_text or f"mock description of {len(images)} image(s)"
        tokens = state.describe_tokens if state.describe_tokens is not None else 5
        try:
            tokens = min(tokens, int(fields.get("max_tokens", tokens)))
        except ValueError:
            pass
        usage = {"prompt_tokens": 10, "completion_tokens": tokens, "total_tokens": 10 + tokens}
        done = {"text": text, "usage": usage, "seconds": 0.01}
        if str(fields.get("stream", "")).lower() not in ("1", "true"):
            return JSONResponse(done)

        async def events():
            words = text.split(" ")
            for i in range(1, len(words) + 1):
                partial = json.dumps({"text": " ".join(words[:i])}, ensure_ascii=False)
                yield f"event: partial\ndata: {partial}\n\n"
                await asyncio.sleep(state.stream_step)
            yield f"event: done\ndata: {json.dumps(done, ensure_ascii=False)}\n\n"

        return StreamingResponse(events(), media_type="text/event-stream")

    async def translate(request: Request) -> Response:
        body = await request.json()
        entry = {"path": request.url.path, "json": body, "images": [], "at": time.time()}
        await _busy(entry)
        text = f"[{body.get('target')}] {body.get('text')}"
        return JSONResponse(
            {"text": text, "usage": {"prompt_tokens": 7, "completion_tokens": 7}, "seconds": 0.01}
        )

    async def create_video(request: Request) -> Response:
        fields, images = await _form(request)
        entry = {"path": request.url.path, "form": fields, "images": images, "at": time.time()}
        state.record(entry)
        source = json.loads(fields.get("extra_params") or "{}").get("continue_from")
        if source is not None and source not in state.videos:
            msg = f"continue_from video {source!r} is unknown or has not completed."
            return JSONResponse(
                {"error": {"message": msg, "type": "Bad Request", "code": 400}}, status_code=400
            )
        vid = f"video_gen_{len(state.videos)}_{int(time.time() * 1000)}"
        with state.lock:
            state.videos[vid] = {"at": time.time(), "form": fields}
        return JSONResponse({"id": vid, "object": "video", "status": "queued", "progress": 0})

    def _video(request: Request) -> tuple[str, dict[str, Any] | None]:
        vid = request.path_params["vid"]
        with state.lock:
            return vid, state.videos.get(vid)

    async def video(request: Request) -> Response:
        vid, v = _video(request)
        if request.method == "DELETE":
            state.record({"path": f"DELETE /v1/videos/{vid}", "at": time.time()})
            with state.lock:
                state.videos.pop(vid, None)
            if v is None:
                return JSONResponse({"detail": "Video not found"}, status_code=404)
            return JSONResponse({"id": vid, "deleted": True})
        if v is None:
            return JSONResponse({"detail": "Video not found"}, status_code=404)
        if time.time() - v["at"] < state.delay:
            return JSONResponse({"id": vid, "status": "in_progress", "progress": 0})
        if state.fail is not None:
            msg = OOM_MESSAGE if state.fail == 507 else f"mock failure {state.fail}"
            return JSONResponse(
                {"id": vid, "status": "failed", "error": {"code": state.fail, "message": msg}},
                status_code=state.fail,
            )
        return JSONResponse({"id": vid, "status": "completed", "progress": 100})

    async def video_content(request: Request) -> Response:
        vid, v = _video(request)
        if v is None:
            return JSONResponse({"detail": "Video not found"}, status_code=404)
        f = v["form"]
        mp4 = make_mp4(
            int(f.get("width", 864)), int(f.get("height", 480)), int(f.get("num_frames", 107)),
            int(f.get("seed", 0)),
        )
        return Response(mp4, media_type="video/mp4")

    async def mock_requests(request: Request) -> Response:
        if request.method == "DELETE":
            state.reset()
            return Response(status_code=204)
        with state.lock:
            return JSONResponse(
                {"requests": list(state.requests), "max_in_flight": state.max_in_flight}
            )

    async def mock_config(request: Request) -> JSONResponse:
        body = await request.json()
        with state.lock:
            if "delay" in body:
                state.delay = float(body["delay"] or 0)
            if "fail" in body:
                state.fail = int(body["fail"]) if body["fail"] else None
            if "health_status" in body:
                state.health_status = int(body["health_status"])
            if "describe_text" in body:
                state.describe_text = body["describe_text"] or None
            if "describe_tokens" in body:
                v = body["describe_tokens"]
                state.describe_tokens = int(v) if v is not None else None
            if "stream_step" in body:
                state.stream_step = float(body["stream_step"] or 0)
            if "server_info" in body:
                state.server_info = body["server_info"] or None
            if "model_id" in body:
                state.model_id = body["model_id"] or MODEL_ID
            return JSONResponse(
                {
                    "delay": state.delay,
                    "fail": state.fail,
                    "health_status": state.health_status,
                    "describe_text": state.describe_text,
                    "describe_tokens": state.describe_tokens,
                    "stream_step": state.stream_step,
                }
            )

    app = Starlette(
        routes=[
            Route("/health", health),
            Route("/v1/models", models),
            Route("/v1/atelier/server", atelier_server),
            Route("/v1/images/generations", generations, methods=["POST"]),
            Route("/v1/images/edits", edits, methods=["POST"]),
            Route("/v1/images/describe", describe, methods=["POST"]),
            Route("/v1/text/translate", translate, methods=["POST"]),
            Route("/v1/videos", create_video, methods=["POST"]),
            Route("/v1/videos/{vid}", video, methods=["GET", "DELETE"]),
            Route("/v1/videos/{vid}/content", video_content),
            Route("/_mock/requests", mock_requests, methods=["GET", "DELETE"]),
            Route("/_mock/config", mock_config, methods=["POST"]),
        ]
    )
    app.state.mock = state
    return app


class MockVllm:
    """別スレッドで動くモック（pytest のフィクスチャ用）。`with MockVllm() as m: m.url`。"""

    def __init__(self, host: str = "127.0.0.1", port: int = 0) -> None:
        self.state = MockState()
        self.app = create_mock_app(self.state)
        self.sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        self.sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        self.sock.bind((host, port))
        self.host, self.port = self.sock.getsockname()[:2]
        self.server = uvicorn.Server(
            uvicorn.Config(self.app, log_level="warning", lifespan="off", access_log=False)
        )
        self.thread = threading.Thread(
            target=self.server.run, kwargs={"sockets": [self.sock]}, daemon=True
        )

    @property
    def url(self) -> str:
        return f"http://{self.host}:{self.port}"

    def start(self) -> MockVllm:
        self.thread.start()
        deadline = time.monotonic() + 10
        while not self.server.started:
            if time.monotonic() > deadline:
                raise RuntimeError("モック vLLM が起動しません")
            time.sleep(0.01)
        return self

    def stop(self) -> None:
        self.server.should_exit = True
        self.thread.join(timeout=10)
        self.sock.close()

    def __enter__(self) -> MockVllm:
        return self.start()

    def __exit__(self, *exc: object) -> None:
        self.stop()


def main() -> None:
    p = argparse.ArgumentParser(description="モック vLLM（e2e・手元の確認用）")
    p.add_argument("--host", default="127.0.0.1")
    p.add_argument("--port", type=int, default=8199)
    p.add_argument("--delay", type=float, help="1 件ごとの待ち秒数（既定 MOCK_VLLM_DELAY か 0）")
    p.add_argument("--fail", type=int, help="画像の口が返す HTTP の状態（507 で VRAM 不足）")
    args = p.parse_args()
    state = MockState.from_env()
    state.configure(
        delay=args.delay if args.delay is not None else state.delay,
        fail=args.fail if args.fail is not None else state.fail,
    )
    print(
        f"mock vLLM: http://{args.host}:{args.port}  delay={state.delay}s fail={state.fail}",
        flush=True,
    )
    uvicorn.run(create_mock_app(state), host=args.host, port=args.port, log_level="warning")


if __name__ == "__main__":
    main()
