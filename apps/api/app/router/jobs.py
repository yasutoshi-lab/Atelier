"""ジョブ（設計 5.3 節・7 節）。生成・編集・説明・翻訳・動画の受付・自分のジョブ・待ち行列・SSE。

受付の口（generate・edit・describe・translate・video・retry）は
`{"job": JobOut, "queue": {"position", "eta_seconds"}, "warnings": [{"kind", "message"}]}`
を返す（201。warnings は編集の注意だけで、ほかは空）。
同じ利用者の queued＋running が MAX_QUEUED_PER_USER（5）件あれば 429 queue_full。
受け付けたら commit してから `job`・`queue` のイベントを出し、実行係を起こす。
"""

import asyncio
import base64
import json
import uuid
from collections.abc import AsyncIterator
from datetime import datetime
from typing import Annotated, Literal

from fastapi import APIRouter, File, Form, Query, Request, UploadFile
from pydantic import BaseModel, Field
from qwen_image_core import (
    AUTO_SIZE,
    DEFAULT_SIZE,
    MAX_REF_IMAGES,
    SEED_MAX,
    auto_size,
    build_prompt,
    edit_size,
    parse_size,
)
from sqlalchemy import and_, or_, select, update
from sqlalchemy.ext.asyncio import AsyncSession
from sse_starlette import EventSourceResponse, ServerSentEvent

from app.core.deps import AppSettings, CurrentUser, DbSession
from app.core.errors import ApiError
from app.db.enums import ACTIVE_JOB_STATUSES, ImageKind, JobKind, JobStatus
from app.db.models import Description, Job
from app.db.session import get_database
from app.router.images import get_store, read_upload
from app.service.delete import delete_job, remove_files
from app.service.edit import (
    EditInputError,
    check_instruction,
    check_method,
    edit_warnings,
    has_strokes,
    model_edit_prompt,
    normalize_mark,
)
from app.service.images import get_own_image, get_own_images, save_mark, save_upload
from app.service.jobs import (
    JobAccepted,
    JobOut,
    JobWarning,
    QueueOut,
    broadcast,
    create_job,
    ensure_capacity,
    estimate_new,
    get_own_job,
    images_by_job,
    job_out,
    load_queue,
    utcnow,
)
from app.service.video import (
    ASPECTS,
    DEFAULT_ASPECT,
    DEFAULT_EXTEND_SECONDS,
    DEFAULT_RESOLUTION,
    DEFAULT_SECONDS,
    EXTEND_MAX_SECONDS,
    EXTEND_MIN_SECONDS,
    FPS,
    MAX_AUDIO_REDO_FRAMES,
    MAX_SECONDS,
    MAX_TOTAL_SECONDS,
    MIN_SECONDS,
    RESOLUTIONS,
    SIZES,
    extend_frames,
    frames_for,
    nearest_aspect,
    video_size,
)
from app.service.video_prompt import MAX_FIELD, VideoPrompt
from app.service.server import (
    ModelCapabilities,
    capabilities,
    model_defaults,
    model_type_of,
    running_info,
)
from app.worker.queue import wake_worker
from app.worker.vllm_client import VllmClient


class _Running:
    """受け付けた時点で動いているモデル（無ければ qwen の Turbo 版とみなす）。#92

    読み方は `service.server.running_info`（この端末の server.json か、つなぎ先の vLLM。#141）。
    """

    def __init__(self, info: dict | None) -> None:
        model = info.get("model") if info else None
        self.model: str | None = model if isinstance(model, str) else None
        self.model_type = model_type_of(info)
        self.caps: ModelCapabilities = capabilities(self.model_type, info)
        self.defaults = model_defaults(self.model)

    @classmethod
    async def load(cls, settings) -> "_Running":
        async with VllmClient(settings.VLLM_URL) as client:
            return cls(await running_info(client, settings.VLLM_INFO_FILE, settings.VLLM_URL))

    def sampling(self, steps: int | None, cfg_scale: float | None) -> tuple[int, float]:
        """ステップ数・CFG。省けばモデルの既定値。変えられないモデルで違う値なら 400。"""
        if not self.caps.adjustable_sampling:
            if steps is not None and steps != self.defaults.steps:
                raise _invalid(
                    "steps", f"{self.caps.name} のステップ数は {self.defaults.steps} で固定です"
                )
            if cfg_scale is not None and cfg_scale != self.defaults.cfg_scale:
                raise _invalid(
                    "cfg_scale",
                    f"{self.caps.name} は CFG を使いません"
                    f"（{self.defaults.cfg_scale:g} で固定です）",
                )
        return (
            steps if steps is not None else self.defaults.steps,
            cfg_scale if cfg_scale is not None else self.defaults.cfg_scale,
        )

    def params(self) -> dict[str, str | None]:
        """ジョブに残すモデル（実行係がモデル名・送る値を決める。ライブラリにも残す）。"""
        return {"model": self.model, "model_type": self.caps.model_type}

    def require_output(self, output: str) -> None:
        """動いているモデルが、画像（image）か動画（video）を作れるか。作れなければ 409（#160）。"""
        if self.caps.output != output:
            what = "動画" if output == "video" else "画像の生成・編集"
            raise ApiError(
                409, "unsupported_by_model", f"いま動いている {self.caps.name} では、{what}は使えません"
            )

    def require_text_generation(self) -> None:
        if not self.caps.text_generation:
            raise ApiError(
                409,
                "unsupported_by_model",
                f"いま動いている {self.caps.name} では、説明文・翻訳は使えません"
                + ("（TE の残層を読まずに起動しています。doc/setup.md「MiniMax-H3-Image の説明文・翻訳」）"
                   if self.caps.model_type == "minimax" else ""),
            )


router = APIRouter(prefix="/api/jobs", tags=["jobs"])

# 1 つのジョブで作る枚数の上限（使用量の上限は M2）
MAX_IMAGES_PER_JOB = 100
MAX_SIDE = 4096
MAX_PROMPT = 4000
MAX_STEPS = 200
MAX_CFG = 20.0
SSE_PING_SECONDS = 15
# 説明文（vLLM 側の plugin/qwen21_gguf_patch/describe.py と同じ既定と上限）
DESCRIBE_DEFAULT_PROMPT = "この画像を詳しく説明してください。"
DESCRIBE_DEFAULT_MAX_TOKENS = 2048
DESCRIBE_MAX_TOKENS = 4096
# 直した説明文の長さの上限（文字数。最大トークン数の上限で作れる長さより十分に大きく）
DESCRIBE_TEXT_MAX = 20_000
MAX_TEMPERATURE = 2.0


def _invalid(field: str, message: str) -> ApiError:
    fields = [{"loc": [field], "message": message}]
    return ApiError(422, "invalid", message, extra={"fields": fields})


def _edit_error(e: EditInputError) -> ApiError:
    fields = [{"loc": [e.field], "message": e.message}]
    return ApiError(422, e.kind, e.message, extra={"fields": fields})


async def _accept(
    request: Request, db: AsyncSession, job: Job, warnings: list[JobWarning] | None = None
) -> JobAccepted:
    """commit → イベント → 実行係を起こす → 応答。"""
    await db.commit()
    snapshot = await broadcast(db, request.app.state.events, [job])
    wake_worker(request.app)
    out = await job_out(db, job, snapshot)
    queue = out.queue or await estimate_new(db, job, snapshot)
    return JobAccepted(job=out, queue=queue, warnings=warnings or [])


# ---------------------------------------------------------------- 受付


@router.post("/generate", status_code=201)
async def generate(
    request: Request,
    user: CurrentUser,
    db: DbSession,
    settings: AppSettings,
    prompt: Annotated[str, Form()],
    prompt_ja: Annotated[str | None, Form()] = None,
    negative_prompt: Annotated[str | None, Form()] = None,
    size: Annotated[str, Form()] = AUTO_SIZE,
    n: Annotated[int, Form(ge=1, le=MAX_IMAGES_PER_JOB)] = 1,
    steps: Annotated[int | None, Form(ge=1, le=MAX_STEPS)] = None,
    cfg_scale: Annotated[float | None, Form(ge=0, le=MAX_CFG)] = None,
    seed: Annotated[int | None, Form(ge=0, le=SEED_MAX)] = None,
    ref_image_ids: Annotated[list[uuid.UUID] | None, Form(alias="ref_image_ids[]")] = None,
    ref_images: Annotated[list[UploadFile] | None, File(alias="ref_images[]")] = None,
) -> JobAccepted:
    """生成を受け付ける（multipart/form-data）。

    - 参考画像は `ref_image_ids[]`（アップロード済みの画像）と `ref_images[]`（ファイル）で渡す。
      両方あれば ids → ファイルの順に並べる。合わせて 4 枚まで。並びがそのまま vLLM の `image[]`
    - ファイルは images（kind=uploaded）に保存してからジョブを作る
    - `size` は `幅x高さ`（32 の倍数）か `auto`（参考画像があれば最後の 1 枚の縦横比で約 1024²、
      無ければ 1024x1024）
    - `steps`・`cfg_scale` を省けば、動いているモデルの既定値
      （Turbo 8・1.0、UC 50・4.0、H3 6・1.0）。
      MiniMax-H3-Image ではこの値で固定で、違う値やネガティブプロンプトは 400（#92）
    - `seed` を省けば 1 枚ごとにランダム。指定すれば i 枚目は seed+i
    """
    prompt = prompt.strip()
    if not prompt:
        raise _invalid("prompt", "プロンプトを入れてください")
    if len(prompt) > MAX_PROMPT:
        raise _invalid("prompt", f"プロンプトは {MAX_PROMPT} 文字までです")
    running = await _Running.load(settings)
    running.require_output("image")
    negative_prompt = (negative_prompt or "").strip() or None
    if negative_prompt and not running.caps.negative_prompt:
        raise _invalid("negative_prompt", f"{running.caps.name} はネガティブプロンプトを使えません")
    steps, cfg_scale = running.sampling(steps, cfg_scale)
    ids = list(ref_image_ids or [])
    files = [f for f in (ref_images or []) if f.filename or f.size]
    if len(ids) + len(files) > MAX_REF_IMAGES:
        raise _invalid("ref_images", f"参考画像は {MAX_REF_IMAGES} 枚までです")

    size = (size or AUTO_SIZE).strip().lower()
    if size != AUTO_SIZE:
        try:
            w, h = parse_size(size)
        except ValueError as e:
            raise _invalid("size", str(e)) from None
        if w > MAX_SIDE or h > MAX_SIDE:
            raise _invalid("size", f"幅・高さは {MAX_SIDE} までです")
        size = f"{w}x{h}"

    await ensure_capacity(db, user, settings)

    refs = await get_own_images(db, user, ids)
    if files:
        store = get_store(request)
        for f in files:
            refs.append(await save_upload(db, store, user, await read_upload(f)))
        await db.flush()
    if size == AUTO_SIZE:
        size = auto_size(refs) if refs else DEFAULT_SIZE  # type: ignore[arg-type]

    params = {
        "prompt": prompt,
        "prompt_ja": (prompt_ja or "").strip() or None,
        "negative_prompt": negative_prompt or None,
        "size": size,
        "n": n,
        "steps": steps,
        "cfg_scale": cfg_scale,
        "seed": seed,
        **running.params(),
    }
    job = await create_job(
        db, user, kind=JobKind.GENERATE, params=params, ref_image_ids=[r.id for r in refs], total=n
    )
    return await _accept(request, db, job)


@router.post("/edit", status_code=201)
async def edit(
    request: Request,
    user: CurrentUser,
    db: DbSession,
    settings: AppSettings,
    source_image_id: Annotated[uuid.UUID, Form()],
    instruction: Annotated[str, Form()],
    method: Annotated[str, Form()] = "whole",
    instruction_ja: Annotated[str | None, Form()] = None,
    mark: Annotated[UploadFile | None, File()] = None,
    steps: Annotated[int | None, Form(ge=1, le=MAX_STEPS)] = None,
    cfg_scale: Annotated[float | None, Form(ge=0, le=MAX_CFG)] = None,
    seed: Annotated[int | None, Form(ge=0, le=SEED_MAX)] = None,
) -> JobAccepted:
    """編集を受け付ける（multipart/form-data）。

    手順は `scripts/imageedit.py` の prepare_edit と同じ。

    - `source_image_id`: 自分の画像（生成・編集・アップロード）。アップロードした画像を元に
      するときは先に `POST /api/images/upload` で id を得る。他人の・消した画像は 404
    - `method`: `whole`（全体）/ `mark`（赤い印で囲んだ場所だけ）
    - `instruction`: 送る指示（英語）。`instruction_ja` は訳す前の日本語（記録と検索用）
    - `mark`: ストロークだけの透過 PNG（method=mark のとき必須）。描いた画素（alpha>0）が印。
      色は赤に揃え、元画像の大きさに直して images（kind=mark）に残す（`job.mark_image_id`）。
      縦横比は元画像と同じにする（2% までのずれは許す）
    - 送るプロンプトは `build_prompt`（mark なら指示の後ろに定型文）で `job.params.prompt`。
      出力サイズは `edit_size`（元画像の縦横比・約 1.5 MP まで）で `job.params.size`
    - `steps`・`cfg_scale` を省けばモデルの既定値。`seed` を省けばランダム
    - 応答の `warnings`: `mark_not_circled`（mark なのに指示が circle / circled で物を
      指していない）・`mark_ignored`（whole なのに印が描いてある）
    """
    try:
        method = check_method(method)
        instruction = check_instruction(instruction)
    except EditInputError as e:
        raise _edit_error(e) from None
    if len(instruction) > MAX_PROMPT:
        raise _invalid("instruction", f"指示は {MAX_PROMPT} 文字までです")
    running = await _Running.load(settings)
    running.require_output("image")
    steps, cfg_scale = running.sampling(steps, cfg_scale)

    source = await get_own_image(db, user, source_image_id)
    if source.kind in (ImageKind.MARK, ImageKind.VIDEO):
        raise _invalid("source_image_id", "印の画像・動画は編集の元にできません")
    await ensure_capacity(db, user, settings)

    source_size = (source.width, source.height)
    mark_data = (
        await read_upload(mark) if mark is not None and (mark.filename or mark.size) else None
    )
    mark_image = None
    ignored_mark = False
    if method == "mark":
        if mark_data is None:
            raise _edit_error(
                EditInputError(
                    "mark",
                    "赤い印で指定するときは、画像の上に編集したい場所を赤いブラシで囲んでください",
                    "empty_mark",
                )
            )
        try:
            png = await asyncio.to_thread(normalize_mark, mark_data, source_size)
        except EditInputError as e:
            raise _edit_error(e) from None
        mark_image = await save_mark(db, get_store(request), user, png, *source_size)
    elif mark_data is not None:
        ignored_mark = await asyncio.to_thread(has_strokes, mark_data, source_size)

    params = {
        "prompt": model_edit_prompt(build_prompt(method, instruction), running.caps.model_type),
        "method": method,
        "instruction": instruction,
        "instruction_ja": (instruction_ja or "").strip() or None,
        "size": edit_size(*source_size),
        "n": 1,
        "steps": steps,
        "cfg_scale": cfg_scale,
        "seed": seed,
        **running.params(),
    }
    job = await create_job(
        db,
        user,
        kind=JobKind.EDIT,
        params=params,
        source_image_id=source.id,
        mark_image_id=mark_image.id if mark_image else None,
    )
    if mark_image is not None:
        mark_image.job_id = job.id
        await db.flush()
    warnings = [
        JobWarning(kind=w.kind, message=w.message)
        for w in edit_warnings(method, instruction, ignored_mark=ignored_mark)
    ]
    return await _accept(request, db, job, warnings)


@router.post("/describe", status_code=201)
async def describe(
    request: Request,
    user: CurrentUser,
    db: DbSession,
    settings: AppSettings,
    prompt: Annotated[str | None, Form()] = None,
    max_tokens: Annotated[int, Form(ge=1, le=DESCRIBE_MAX_TOKENS)] = DESCRIBE_DEFAULT_MAX_TOKENS,
    temperature: Annotated[float, Form(ge=0, le=MAX_TEMPERATURE)] = 0.0,
    image_ids: Annotated[list[uuid.UUID] | None, Form(alias="image_ids[]")] = None,
    images: Annotated[list[UploadFile] | None, File(alias="images[]")] = None,
) -> JobAccepted:
    """説明文を受け付ける（multipart/form-data）。

    - 画像は `image_ids[]`（自分の画像）と `images[]`（ファイル。images の uploaded に保存）で
      合わせて 1〜4 枚。並びは ids → ファイル。2 枚以上は**まとめて 1 つの説明文**（比較など）
    - `prompt` の既定「この画像を詳しく説明してください。」、`max_tokens` 2048（〜4096）、
      `temperature` 0（〜2）
    - 結果は `job.result`（`text`・`truncated`・`usage`・`description_ids`）と、descriptions
      （渡した画像ごとに 1 行。同じ文）。`truncated` は usage.completion_tokens >= max_tokens
    - 送る画像は 1024×1024 相当まで縮める（vLLM 側と同じ）
    """
    (await _Running.load(settings)).require_text_generation()
    ids = list(image_ids or [])
    files = [f for f in (images or []) if f.filename or f.size]
    if not ids and not files:
        raise _invalid("images", "画像を 1 枚以上指定してください")
    if len(ids) + len(files) > MAX_REF_IMAGES:
        raise _invalid("images", f"画像は {MAX_REF_IMAGES} 枚までです")
    prompt = (prompt or "").strip() or DESCRIBE_DEFAULT_PROMPT
    if len(prompt) > MAX_PROMPT:
        raise _invalid("prompt", f"指示は {MAX_PROMPT} 文字までです")

    await ensure_capacity(db, user, settings)
    refs = await get_own_images(db, user, ids)
    if files:
        store = get_store(request)
        for f in files:
            refs.append(await save_upload(db, store, user, await read_upload(f)))
        await db.flush()
    params = {"prompt": prompt, "max_tokens": max_tokens, "temperature": temperature}
    job = await create_job(
        db, user, kind=JobKind.DESCRIBE, params=params, ref_image_ids=[r.id for r in refs]
    )
    return await _accept(request, db, job)


@router.post("/video", status_code=201)
async def video(
    request: Request,
    user: CurrentUser,
    db: DbSession,
    settings: AppSettings,
    prompt: Annotated[str, Form()],
    prompt_ja: Annotated[str | None, Form()] = None,
    sound: Annotated[str | None, Form()] = None,
    music: Annotated[str | None, Form()] = None,
    dialogue: Annotated[str | None, Form()] = None,
    speaker: Annotated[str | None, Form()] = None,
    seconds: Annotated[float, Form(ge=MIN_SECONDS, le=MAX_SECONDS)] = DEFAULT_SECONDS,
    aspect: Annotated[str | None, Form()] = None,
    resolution: Annotated[str, Form()] = DEFAULT_RESOLUTION,
    seed: Annotated[int | None, Form(ge=0, le=SEED_MAX)] = None,
    first_frame_id: Annotated[uuid.UUID | None, Form()] = None,
    first_frame: Annotated[UploadFile | None, File()] = None,
) -> JobAccepted:
    """動画（音声つき）を受け付ける（multipart/form-data。MiniMax-H3 で動かしているときだけ。#160）。

    - `seconds`: 長さ（4〜15 秒）。フレーム数は 24 fps で 17n+5 に揃える（4 秒なら 107 フレーム）
    - `aspect`: 向き（16:9・9:16・4:3・3:4・1:1・21:9）。省けば、先頭のフレームがあればその縦横比に
      近いもの、無ければ 16:9
    - `resolution`: `480p`（既定。VRAM 16 GB で動いた大きさ）か `768p`（VRAM の大きい GPU 向け）
    - 先頭のフレーム（任意）は `first_frame_id`（自分の画像）か `first_frame`（ファイル。uploaded に保存）。
      動画の縦横比に中央で切り抜いて送る
    - ステップ数・CFG はモデルの既定（20・CFG なし）で固定
    - `prompt` は映像の説明。`sound`（環境音・効果音）・`music`（BGM。空ならなし）・
      `dialogue`（台詞。1 行に 1 つ）・`speaker`（話す人）と合わせて、
      公式の構造化した形に組み立てて送る（#165）
    """
    vp = _video_prompt(prompt, sound, music, dialogue, speaker)
    if resolution not in RESOLUTIONS:
        raise _invalid("resolution", f"解像度は {' / '.join(RESOLUTIONS)} のどれかです")
    if aspect is not None and aspect not in ASPECTS:
        raise _invalid("aspect", f"向きは {' / '.join(ASPECTS)} のどれかです")
    running = await _Running.load(settings)
    running.require_output("video")
    steps, cfg_scale = running.sampling(None, None)
    await ensure_capacity(db, user, settings)

    first = None
    if first_frame_id is not None:
        first = await get_own_image(db, user, first_frame_id)
        if first.kind in (ImageKind.MARK, ImageKind.VIDEO):
            raise _invalid("first_frame_id", "印の画像・動画は先頭のフレームにできません")
    elif first_frame is not None and (first_frame.filename or first_frame.size):
        first = await save_upload(db, get_store(request), user, await read_upload(first_frame))
        await db.flush()
    if aspect is None:
        aspect = nearest_aspect(first.width, first.height) if first else DEFAULT_ASPECT
    w, h = video_size(aspect, resolution)
    frames = frames_for(seconds)
    params = {
        "prompt": vp.build(),
        "prompt_ja": (prompt_ja or "").strip() or None,
        "video_prompt": vp.to_params(),
        "size": f"{w}x{h}",
        "aspect": aspect,
        "resolution": resolution,
        "seconds": seconds,
        "frames": frames,
        "fps": FPS,
        "n": 1,
        "steps": steps,
        "cfg_scale": cfg_scale,
        "seed": seed,
        **running.params(),
    }
    job = await create_job(
        db,
        user,
        kind=JobKind.VIDEO,
        params=params,
        ref_image_ids=[first.id] if first else [],
    )
    return await _accept(request, db, job)


@router.post("/video/extend", status_code=201)
async def video_extend(
    request: Request,
    user: CurrentUser,
    db: DbSession,
    settings: AppSettings,
    source_id: Annotated[uuid.UUID, Form()],
    prompt: Annotated[str, Form()],
    prompt_ja: Annotated[str | None, Form()] = None,
    sound: Annotated[str | None, Form()] = None,
    music: Annotated[str | None, Form()] = None,
    dialogue: Annotated[str | None, Form()] = None,
    speaker: Annotated[str | None, Form()] = None,
    seconds: Annotated[float, Form(ge=EXTEND_MIN_SECONDS, le=EXTEND_MAX_SECONDS)] = (
        DEFAULT_EXTEND_SECONDS
    ),
    seed: Annotated[int | None, Form(ge=0, le=SEED_MAX)] = None,
) -> JobAccepted:
    """作った動画の続きを作って長くする（シーン拡張。multipart/form-data。#163）。

    - `source_id`: 続きを作る元の動画（自分の動画）。大きさ・向きは元の動画に合わせる
    - `prompt`: 続きの内容（元の動画のプロンプトを続けて書くか、展開を変える）
    - `seconds`: 延ばす長さ（4〜13 秒）。つないだ全体は 300 秒まで
    - 結果は、元の動画の後ろに続きをつないだ新しい動画（元の動画はそのまま残る）。
      vLLM が元の動画の続きの情報を持っていなければ（vLLM の再起動のあとなど）、
      元の動画の最後のフレームから作り直してつなぐ
      （結果の `extend_method` が `last_frame`。音のつながりが切れることがある）
    - 音の欄（`sound`・`music`・`dialogue`・`speaker`）は `POST /video` と同じ
    """
    vp = _video_prompt(prompt, sound, music, dialogue, speaker)
    running = await _Running.load(settings)
    running.require_output("video")
    source = await get_own_image(db, user, source_id)
    if source.kind != ImageKind.VIDEO:
        raise _invalid("source_id", "続きを作れるのは動画だけです")
    frames = extend_frames(seconds)
    total = (source.duration or 0) + frames / FPS
    if total > MAX_TOTAL_SECONDS:
        raise _invalid(
            "seconds",
            f"つないだ動画は {MAX_TOTAL_SECONDS} 秒までです"
            f"（いまは {source.duration or 0:.1f} 秒）",
        )
    steps, cfg_scale = running.sampling(None, None)
    await ensure_capacity(db, user, settings)
    # 大きさは元の動画を頼んだときの値（無ければ動画の実際の大きさ）
    w, h = source.width, source.height
    if source.size and "x" in source.size:
        w, h = (int(x) for x in source.size.split("x"))
    params = {
        "prompt": vp.build(),
        "prompt_ja": (prompt_ja or "").strip() or None,
        "video_prompt": vp.to_params(),
        "size": f"{w}x{h}",
        "aspect": nearest_aspect(w, h),
        "resolution": _resolution_of(w, h),
        "seconds": seconds,
        "frames": frames,
        "fps": FPS,
        "n": 1,
        "steps": steps,
        "cfg_scale": cfg_scale,
        "seed": seed,
        "extend": True,
        **running.params(),
    }
    job = await create_job(db, user, kind=JobKind.VIDEO, params=params, source_image_id=source.id)
    return await _accept(request, db, job)


@router.post("/video/audio", status_code=201)
async def video_audio(
    request: Request,
    user: CurrentUser,
    db: DbSession,
    settings: AppSettings,
    source_id: Annotated[uuid.UUID, Form()],
    prompt: Annotated[str | None, Form()] = None,
    sound: Annotated[str | None, Form()] = None,
    music: Annotated[str | None, Form()] = None,
    dialogue: Annotated[str | None, Form()] = None,
    speaker: Annotated[str | None, Form()] = None,
    seed: Annotated[int | None, Form(ge=0, le=SEED_MAX)] = None,
) -> JobAccepted:
    """作った動画の映像はそのままに、音声だけを作り直す（multipart/form-data。#165）。

    - `source_id`: 元の動画（自分の動画、15 秒まで）。結果は新しい動画として保存し、元の動画は残る
    - 音の欄（`sound`・`music`・`dialogue`・`speaker`）から、公式の構造化した形の
      プロンプトを組み立てる。映像の説明（`prompt`）を省けば、元の動画を作ったときの映像の説明を使う
    - vLLM-Omni の潜在表現の編集（`source_video`、映像のマスク 0・音声のマスク 1）。
      映像も一度作り直して符号化し直すので、細部がわずかに変わる（PSNR 32〜33 dB）
    """
    running = await _Running.load(settings)
    running.require_output("video")
    source = await get_own_image(db, user, source_id)
    if source.kind != ImageKind.VIDEO:
        raise _invalid("source_id", "音声を作り直せるのは動画だけです")
    frames = round((source.duration or 0) * FPS)
    if frames > MAX_AUDIO_REDO_FRAMES:
        raise _invalid(
            "source_id",
            f"音声を作り直せるのは {MAX_AUDIO_REDO_FRAMES / FPS:.1f} 秒までの動画です"
            f"（この動画は {source.duration or 0:.1f} 秒）",
        )
    visual = (prompt or "").strip()
    if not visual:
        visual = await _source_visual(db, source)
    vp = _video_prompt(visual, sound, music, dialogue, speaker)
    steps, cfg_scale = running.sampling(None, None)
    await ensure_capacity(db, user, settings)
    w, h = source.width, source.height
    if source.size and "x" in source.size:
        w, h = (int(x) for x in source.size.split("x"))
    params = {
        "prompt": vp.build(),
        "prompt_ja": None,
        "video_prompt": vp.to_params(),
        "size": f"{w}x{h}",
        "aspect": nearest_aspect(w, h),
        "resolution": _resolution_of(w, h),
        "seconds": round((source.duration or 0), 3),
        "fps": FPS,
        "n": 1,
        "steps": steps,
        "cfg_scale": cfg_scale,
        "seed": seed,
        "audio_redo": True,
        **running.params(),
    }
    job = await create_job(db, user, kind=JobKind.VIDEO, params=params, source_image_id=source.id)
    return await _accept(request, db, job)


def _video_prompt(
    visual: str,
    sound: str | None,
    music: str | None,
    dialogue: str | None,
    speaker: str | None,
) -> VideoPrompt:
    """動画の欄を確かめて VideoPrompt にする。"""
    visual = visual.strip()
    if not visual:
        raise _invalid("prompt", "映像の説明を入れてください")
    if len(visual) > MAX_PROMPT:
        raise _invalid("prompt", f"映像の説明は {MAX_PROMPT} 文字までです")
    fields = {"sound": sound, "music": music, "dialogue": dialogue, "speaker": speaker}
    for name, value in fields.items():
        if value and len(value) > MAX_FIELD:
            raise _invalid(name, f"{MAX_FIELD} 文字までです")
    return VideoPrompt(visual, **{k: (v or "").strip() for k, v in fields.items()})


async def _source_visual(db: AsyncSession, source) -> str:
    """元の動画を作ったときの映像の説明（構造化より前の動画は、送ったプロンプト）。"""
    job = await db.get(Job, source.job_id) if source.job_id else None
    vp = VideoPrompt.from_params((job.params or {}).get("video_prompt")) if job else None
    if vp and vp.visual:
        return vp.visual
    return (source.prompt or "").strip()


def _resolution_of(width: int, height: int) -> str | None:
    for name, sizes in SIZES.items():
        if (width, height) in sizes.values():
            return name
    return None


class TranslateIn(BaseModel):
    text: str = Field(min_length=1, max_length=MAX_PROMPT)
    target: Literal["en", "ja"]


@router.post("/translate", status_code=201)
async def translate(
    request: Request, body: TranslateIn, user: CurrentUser, db: DbSession, settings: AppSettings
) -> JobAccepted:
    """翻訳を受け付ける（JSON `{text, target: "en"|"ja"}`）。訳文はジョブの `result.text`。"""
    (await _Running.load(settings)).require_text_generation()
    text = body.text.strip()
    if not text:
        raise _invalid("text", "訳す文を入れてください")
    await ensure_capacity(db, user, settings)
    job = await create_job(
        db, user, kind=JobKind.TRANSLATE, params={"text": text, "target": body.target}
    )
    return await _accept(request, db, job)


@router.post("/{job_id}/retry", status_code=201)
async def retry(
    request: Request, job_id: uuid.UUID, user: CurrentUser, db: DbSession, settings: AppSettings
) -> JobAccepted:
    """失敗・取り消したジョブを同じ条件で出し直す（新しいジョブを作る）。"""
    old = await get_own_job(db, user, job_id)
    if old.status not in (JobStatus.FAILED, JobStatus.CANCELLED):
        raise ApiError(409, "not_retryable", "失敗か取り消したジョブだけやり直せます")
    running = await _Running.load(settings)
    old_type = (old.params or {}).get("model_type") or "qwen"
    if old.kind in (JobKind.DESCRIBE, JobKind.TRANSLATE):
        running.require_text_generation()
    elif old_type != running.caps.model_type:
        raise ApiError(
            409,
            "model_changed",
            f"このジョブは {capabilities(old_type).name} で受け付けたものです。"
            f"いまは {running.caps.name} が"
            "動いているので、同じ条件ではやり直せません。作り直してください",
        )
    await ensure_capacity(db, user, settings)
    refs = await get_own_images(db, user, list(old.ref_image_ids or []))
    if old.source_image_id is not None:
        # 編集の元を消していれば 404（印は元のジョブのものを使い回す）
        await get_own_image(db, user, old.source_image_id)
    elif old.kind == JobKind.EDIT:
        raise ApiError.not_found("編集の元画像が見つかりません")
    job = await create_job(
        db,
        user,
        kind=old.kind,
        params=dict(old.params or {}),
        ref_image_ids=[r.id for r in refs],
        total=old.progress_total,
        source_image_id=old.source_image_id,
        mark_image_id=old.mark_image_id,
    )
    return await _accept(request, db, job)


# ---------------------------------------------------------------- 取り消し


@router.post("/{job_id}/cancel")
async def cancel(request: Request, job_id: uuid.UUID, user: CurrentUser, db: DbSession) -> JobOut:
    """待ち（queued）なら即時に cancelled。実行中なら取り消し要求を立て、いまの 1 枚が
    終わった時点で止まる（応答の status は running のまま、`cancel_requested: true`）。"""
    job = await get_own_job(db, user, job_id)
    now = utcnow()
    # 実行係が同時に取ろうとしていても、行のロックで片方だけが勝つ
    done = await db.scalar(
        update(Job)
        .where(Job.id == job.id, Job.status == JobStatus.QUEUED)
        .values(status=JobStatus.CANCELLED, cancel_requested_at=now, finished_at=now)
        .returning(Job.id)
    )
    if done is None:
        await db.refresh(job)
        if job.status != JobStatus.RUNNING:
            raise ApiError(409, "not_cancellable", "終わったジョブは取り消せません")
        if job.cancel_requested_at is None:
            job.cancel_requested_at = now
    await db.commit()
    await db.refresh(job)
    snapshot = await broadcast(db, request.app.state.events, [job])
    return await job_out(db, job, snapshot)


class DescribeTextIn(BaseModel):
    text: str = Field(max_length=DESCRIBE_TEXT_MAX)


@router.patch("/{job_id}/text")
async def edit_describe_text(
    request: Request, job_id: uuid.UUID, body: DescribeTextIn, user: CurrentUser, db: DbSession
) -> JobOut:
    """説明文のジョブの文を直す（完了したものだけ）。

    `job.result.text` と、そのジョブの descriptions の行の `text` を書き換える。
    最初に作った文は `job.result.generated_text` に残し、直した日時を `edited_at` に入れる。
    """
    job = await get_own_job(db, user, job_id)
    if job.kind != JobKind.DESCRIBE or job.status != JobStatus.DONE or not job.result:
        raise ApiError(409, "not_editable", "直せるのは、完了した説明文だけです")
    text = body.text.strip()
    if not text:
        raise _invalid("text", "説明文を入れてください")
    result = dict(job.result)
    result.setdefault("generated_text", result.get("text"))
    result["text"] = text
    result["edited_at"] = utcnow().isoformat()
    job.result = result
    await db.execute(update(Description).where(Description.job_id == job.id).values(text=text))
    await db.commit()
    await db.refresh(job)
    snapshot = await broadcast(db, request.app.state.events, [job], queue=False)
    return await job_out(db, job, snapshot)


# ---------------------------------------------------------------- 読み出し


class JobList(BaseModel):
    items: list[JobOut]
    next_cursor: str | None


def _encode_cursor(job: Job) -> str:
    raw = f"{job.created_at.isoformat()}|{job.id}"
    return base64.urlsafe_b64encode(raw.encode()).decode().rstrip("=")


def _decode_cursor(cursor: str) -> tuple[datetime, uuid.UUID]:
    try:
        raw = base64.urlsafe_b64decode(cursor + "=" * (-len(cursor) % 4)).decode()
        at, _, jid = raw.partition("|")
        return datetime.fromisoformat(at), uuid.UUID(jid)
    except ValueError:
        raise _invalid("cursor", "cursor が正しくありません") from None


@router.get("")
async def list_jobs(
    user: CurrentUser,
    db: DbSession,
    status: Annotated[str | None, Query(description="カンマ区切り（queued,running）")] = None,
    kind: Annotated[str | None, Query(description="カンマ区切り（generate,translate）")] = None,
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
    cursor: str | None = None,
) -> JobList:
    """自分のジョブ（新しい順）。続きは `next_cursor` を `cursor` に渡す。"""
    q = select(Job).where(Job.user_id == user.id)
    if status:
        try:
            statuses = [JobStatus(s.strip()) for s in status.split(",") if s.strip()]
        except ValueError:
            raise _invalid("status", f"status が正しくありません: {status}") from None
        q = q.where(Job.status.in_(statuses))
    if kind:
        try:
            kinds = [JobKind(s.strip()) for s in kind.split(",") if s.strip()]
        except ValueError:
            raise _invalid("kind", f"kind が正しくありません: {kind}") from None
        q = q.where(Job.kind.in_(kinds))
    if cursor:
        at, jid = _decode_cursor(cursor)
        q = q.where(or_(Job.created_at < at, and_(Job.created_at == at, Job.id < jid)))
    q = q.order_by(Job.created_at.desc(), Job.id.desc()).limit(limit + 1)
    jobs = (await db.scalars(q)).all()
    more = len(jobs) > limit
    jobs = jobs[:limit]
    images = await images_by_job(db, [j.id for j in jobs])
    snapshot = await load_queue(db) if any(j.status in ACTIVE_JOB_STATUSES for j in jobs) else None
    items = [
        JobOut.of(j, images[j.id], snapshot.position(j.id) if snapshot else None) for j in jobs
    ]
    return JobList(items=items, next_cursor=_encode_cursor(jobs[-1]) if more else None)


@router.get("/queue")
async def get_queue(user: CurrentUser, db: DbSession) -> QueueOut:
    """サーバー全体の行列。他人のジョブは kind・status・eta_seconds だけ（job_id は null）。"""
    return (await load_queue(db)).out(user.id)


@router.get("/events")
async def events(request: Request, user: CurrentUser) -> EventSourceResponse:
    """SSE。接続したらまず `queue`（行列）と、自分の待ち・実行中のジョブの `job` を 1 度ずつ送る。

    以降は `job`（自分のジョブの変化）と `queue`（行列の変化）。data はどちらも JSON。
    """
    bus = request.app.state.events
    database = get_database(request)
    user_id = user.id

    async def stream() -> AsyncIterator[ServerSentEvent]:
        # 先に購読してから現在の状態を読む（間の変化を取りこぼさない）
        sub = bus.subscribe(user_id)
        try:
            async with database.session() as s:
                snapshot = await load_queue(s)
                yield _sse("queue", snapshot.render(user_id))
                active = (
                    await s.scalars(
                        select(Job)
                        .where(Job.user_id == user_id, Job.status.in_(ACTIVE_JOB_STATUSES))
                        .order_by(Job.created_at)
                    )
                ).all()
                for job in active:
                    out = await job_out(s, job, snapshot)
                    yield _sse("job", out.model_dump(mode="json"))
            while True:
                ev = await sub.get()
                if ev is None:
                    return
                yield _sse(ev.event, ev.data)
        finally:
            bus.unsubscribe(sub)

    return EventSourceResponse(
        stream(),
        ping=SSE_PING_SECONDS,
        headers={"Cache-Control": "no-cache, no-transform", "X-Accel-Buffering": "no"},
    )


def _sse(event: str, data: dict) -> ServerSentEvent:
    return ServerSentEvent(data=json.dumps(data, ensure_ascii=False), event=event)


@router.get("/{job_id}")
async def get_job(job_id: uuid.UUID, user: CurrentUser, db: DbSession) -> JobOut:
    return await job_out(db, await get_own_job(db, user, job_id))


class JobDeleted(BaseModel):
    """消したリクエスト。`images` は一緒に消した画像の数（結果と、ほかで使っていない入力）。"""

    id: uuid.UUID
    images: int


@router.delete("/{job_id}")
async def delete_job_route(
    request: Request, job_id: uuid.UUID, user: CurrentUser, db: DbSession
) -> JobDeleted:
    """リクエストを消す（#70）。作った画像（実体のファイルも）・説明文・訳文を一緒に消す。

    入力（参考画像・編集の元画像・説明の対象）は、ほかで使っていないアップロードと印だけを消す。
    待ち・実行中は 409 `job_active`（先に取り消す）。中身は `app.service.delete`。"""
    job = await get_own_job(db, user, job_id)
    files, count = await delete_job(db, job)
    await db.commit()
    await remove_files(get_store(request), files)
    return JobDeleted(id=job_id, images=count)
