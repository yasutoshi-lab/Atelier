"""待ち行列の実行係（設計 5.3 節）。プロセスに 1 つ（asyncio のタスク）。

- 起動時: running のジョブを failed（error_kind=server_restart）にする。queued はそのまま続ける
- `queued` を created_at 順に 1 件ずつ取り（SELECT … FOR UPDATE SKIP LOCKED）、vLLM へ送る。
  並列にはしない（GPU 1 枚・vLLM は --max-num-seqs 1）
- generate の n 枚は 1 枚ずつ n 回送る。1 枚ごとに画像を data/ と images に保存し、
  progress_done を進め、`job` と `queue` のイベントを出す
- edit は元画像と印から送る画像とプロンプトを作り（`app.service.edit.compose_edit`。
  scripts/imageedit.py の prepare_edit と同じ手順）、edits へ 1 枚送る。結果は images
  （kind=edited・parent_image_id=元画像）
- describe は画像を 1024² 相当に縮めて describe へ stream で送り、途中の文を `partial` のイベントで
  流す。終わったら descriptions に画像ごとに 1 行残す
- video（MiniMax-H3。#160）は vLLM の非同期の `/v1/videos` に受け付けさせ、VIDEO_POLL_SECONDS ごとに
  状態と取り消し要求を見る。取り消されたら vLLM 側も止める（DELETE）。できた mp4 は images
  （kind=video。縮小版は先頭のフレーム）に保存し、vLLM 側の分は消す
- 取り消し: 実行中のジョブは cancel_requested_at を見て、いまの 1 枚が終わった時点で
  cancelled にする（queued の取り消しはルートが即時に行う。動画は作っている途中でも止める）
- 新しいジョブはルートが `wake()` で知らせる。知らせが無くても POLL_SECONDS ごとに見る
- DB は `Database.session()` で短いトランザクションを開く（vLLM を待つ間は持たない）

使い方（main.py の lifespan）:
    worker = JobWorker(database, settings, events)
    await worker.start()
    ...
    await worker.stop()

テストは lifespan を通らないので、`JobWorker(...)` を自分で作って start / stop する。
"""

from __future__ import annotations

import asyncio
import json
import logging
import uuid
from collections.abc import Callable
from pathlib import Path
from typing import Any

from fastapi import FastAPI
from qwen_image_core import RefImage, pick_seed
from sqlalchemy import select, update

from app.config import Settings
from app.db.base import new_id
from app.db.enums import ImageKind, JobErrorKind, JobKind, JobStatus
from app.db.models import Description, Image, ImageRef, Job, Translation
from app.db.session import Database
from app.files.store import FileStore, inspect_image, inspect_video, shrink_for_describe
from app.files.video_concat import concat_mp4, last_frame_png
from app.service.edit import EditInputError, EditPayload, compose_edit, model_edit_prompt
from app.service.images import get_own_images_for, to_ref_images
from app.service.jobs import broadcast, utcnow
from app.service.video import LATENT_CACHE_CLIPS, fit_first_frame, frames_for
from app.service.server import (
    DEFAULT_MODEL_TYPE,
    ModelCapabilities,
    capabilities,
    model_type_of,
    running_info,
)
from app.worker.events import EventBus
from app.worker.vllm_client import VIDEO_TIMEOUT, VllmClient, VllmError

log = logging.getLogger(__name__)

POLL_SECONDS = 5.0
# 動画の状態を見る間隔
VIDEO_POLL_SECONDS = 5.0
# DB に届かないなどで回りが失敗したときの待ち
ERROR_BACKOFF_SECONDS = 2.0
_MAX_ERROR_MESSAGE = 2000


class JobCancelled(Exception):
    """取り消し要求を見て止めた。"""


class JobWorker:
    def __init__(
        self,
        database: Database,
        settings: Settings,
        events: EventBus,
        *,
        client_factory: Callable[[], VllmClient] | None = None,
        store: FileStore | None = None,
        poll_seconds: float = POLL_SECONDS,
        video_poll_seconds: float = VIDEO_POLL_SECONDS,
    ) -> None:
        self.database = database
        self.settings = settings
        self.events = events
        self.store = store or FileStore(settings.DATA_DIR)
        self._client_factory = client_factory or (lambda: VllmClient(settings.VLLM_URL))
        self.client: VllmClient | None = None
        self.poll_seconds = poll_seconds
        self.video_poll_seconds = video_poll_seconds
        self._wake = asyncio.Event()
        self._task: asyncio.Task[None] | None = None
        # いま処理しているジョブ（テストと状態表示用）
        self.current_job_id: uuid.UUID | None = None
        self._recovered = False

    # ------------------------------------------------------------ 起動・停止

    async def start(self) -> None:
        """起こす。DB に届かなければ起動は止めず、回りの中で recover をやり直す。"""
        self.client = self._client_factory()
        try:
            await self.recover()
            self._recovered = True
        except Exception:
            log.exception("起動時の後始末（running → failed）に失敗。実行係の中でやり直します")
        self._task = asyncio.create_task(self._run(), name="job-worker")

    async def stop(self) -> None:
        if self._task is not None:
            self._task.cancel()
            try:
                await self._task
            except asyncio.CancelledError:
                pass
            self._task = None
        if self.client is not None:
            await self.client.aclose()
            self.client = None

    def wake(self) -> None:
        self._wake.set()

    async def recover(self) -> list[uuid.UUID]:
        """前のプロセスで running のまま残ったジョブを failed(server_restart) にする。"""
        now = utcnow()
        async with self.database.session() as s, s.begin():
            jobs = (
                await s.scalars(
                    update(Job)
                    .where(Job.status == JobStatus.RUNNING)
                    .values(
                        status=JobStatus.FAILED,
                        error_kind=JobErrorKind.SERVER_RESTART,
                        error_message="Backend が再起動したため中断しました",
                        finished_at=now,
                    )
                    .returning(Job)
                )
            ).all()
        if jobs:
            log.warning("再起動で中断したジョブを failed にしました: %d 件", len(jobs))
            await self._broadcast(jobs)
        return [j.id for j in jobs]

    # ------------------------------------------------------------ 回り

    async def _run(self) -> None:
        while True:
            try:
                if not self._recovered:
                    await self.recover()
                    self._recovered = True
                processed = await self.run_once()
            except asyncio.CancelledError:
                raise
            except Exception:
                log.exception("実行係の回りでエラー。%.0f 秒後に続けます", ERROR_BACKOFF_SECONDS)
                await asyncio.sleep(ERROR_BACKOFF_SECONDS)
                continue
            if processed:
                continue
            try:
                await asyncio.wait_for(self._wake.wait(), timeout=self.poll_seconds)
            except TimeoutError:
                pass
            self._wake.clear()

    async def run_once(self) -> bool:
        """queued を 1 件取って最後まで処理する。無ければ False。"""
        job = await self._claim()
        if job is None:
            return False
        self.current_job_id = job.id
        try:
            await self._broadcast([job])
            await self._process(job)
        finally:
            self.current_job_id = None
        return True

    async def _claim(self) -> Job | None:
        async with self.database.session() as s, s.begin():
            job = await s.scalar(
                select(Job)
                .where(Job.status == JobStatus.QUEUED)
                .order_by(Job.created_at, Job.id)
                .limit(1)
                .with_for_update(skip_locked=True)
            )
            if job is None:
                return None
            job.status = JobStatus.RUNNING
            job.started_at = utcnow()
            await s.flush()
            return job

    async def _process(self, job: Job) -> None:
        t0 = asyncio.get_running_loop().time()
        try:
            if job.kind == JobKind.GENERATE:
                await self._generate(job)
            elif job.kind == JobKind.EDIT:
                await self._edit(job)
            elif job.kind == JobKind.DESCRIBE:
                await self._describe(job)
            elif job.kind == JobKind.TRANSLATE:
                await self._translate(job)
            elif job.kind == JobKind.VIDEO:
                await self._video(job)
            else:
                message = f"この種類のジョブはまだ扱えません: {job.kind}"
                raise VllmError(JobErrorKind.INVALID, message)
        except JobCancelled:
            await self._finish(job, JobStatus.CANCELLED, t0)
        except VllmError as e:
            log.info("ジョブ %s が失敗: %s %s", job.id, e.kind, e.message)
            await self._finish(job, JobStatus.FAILED, t0, error=(e.kind, e.message))
        except asyncio.CancelledError:
            # 停止（Backend の終了）。running のまま残し、次の起動で server_restart にする
            raise
        except Exception as e:
            log.exception("ジョブ %s の処理で想定外のエラー", job.id)
            await self._finish(
                job, JobStatus.FAILED, t0, error=(JobErrorKind.UNKNOWN, f"{type(e).__name__}: {e}")
            )
        else:
            await self._finish(job, JobStatus.DONE, t0)

    async def _finish(
        self,
        job: Job,
        status: JobStatus,
        t0: float,
        *,
        error: tuple[JobErrorKind, str] | None = None,
    ) -> None:
        async with self.database.session() as s, s.begin():
            row = await s.get(Job, job.id, with_for_update=True)
            assert row is not None
            row.status = status
            row.finished_at = utcnow()
            # 目安の時間の元。generate は vLLM の秒数の合計（result.vllm_seconds）、無ければ経過
            result = dict(row.result or {})
            row.seconds = float(
                result.get("vllm_seconds") or asyncio.get_running_loop().time() - t0
            )
            if error is not None:
                row.error_kind = error[0]
                row.error_message = error[1][:_MAX_ERROR_MESSAGE]
            await s.flush()
            job = row
        await self._broadcast([job])

    async def _is_cancel_requested(self, job_id: uuid.UUID) -> bool:
        async with self.database.session() as s:
            return (
                await s.scalar(select(Job.cancel_requested_at).where(Job.id == job_id))
            ) is not None

    async def _broadcast(self, jobs: list[Job]) -> None:
        try:
            async with self.database.session() as s:
                await broadcast(s, self.events, jobs)
        except Exception:
            log.exception("イベントの送信に失敗しました")

    def _client(self) -> VllmClient:
        if self.client is None:
            self.client = self._client_factory()
        return self.client

    # ------------------------------------------------------------ generate

    async def _job_capabilities(self, job: Job) -> ModelCapabilities:
        """ジョブを受け付けたときのモデル種別のできること（#92）。

        受け付けた後にサーバーのモデル種別が替わっていたら、送っても受け付けられないので失敗にする
        （動いているモデルが分からないときは確かめない）。
        つなぎ先が別の端末の vLLM でも同じように読む（#141）。
        """
        mt = (job.params or {}).get("model_type") or DEFAULT_MODEL_TYPE
        info = await running_info(
            self._client(), self.settings.VLLM_INFO_FILE, self.settings.VLLM_URL
        )
        now = model_type_of(info)
        if now is not None and now != mt:
            raise VllmError(
                JobErrorKind.INVALID,
                f"受け付けた後に、サーバーのモデルが {capabilities(now).name} に替わりました。"
                "もう一度作り直してください",
            )
        return capabilities(mt, info if now == mt else None)

    async def _generate(self, job: Job) -> None:
        p: dict[str, Any] = job.params
        caps = await self._job_capabilities(job)
        try:
            async with self.database.session() as s:
                refs_rows = await get_own_images_for(s, job.user_id, job.ref_image_ids or [])
            refs = await asyncio.to_thread(to_ref_images, self.store, refs_rows)
        except (LookupError, OSError, ValueError) as e:
            raise VllmError(JobErrorKind.INVALID, f"参考画像を読めません: {e}") from e

        total = job.progress_total
        base_seed = p.get("seed")
        vllm_seconds = 0.0
        peak = None
        for i in range(job.progress_done, total):
            if await self._is_cancel_requested(job.id):
                raise JobCancelled
            seed = pick_seed(base_seed, i)
            res = await self._client().generate_image(
                p["prompt"],
                size=p["size"],
                seed=seed,
                steps=p["steps"],
                cfg_scale=p["cfg_scale"] if caps.adjustable_sampling else None,
                negative_prompt=p.get("negative_prompt") if caps.negative_prompt else None,
                images=refs,
                model=caps.served_model,
            )
            vllm_seconds += res.seconds
            if isinstance(res.metrics.get("peak_memory_mb"), int | float):
                peak = max(peak or 0, res.metrics["peak_memory_mb"])
            await self._save_generated(job, i, seed, res.png, res.seconds, vllm_seconds, peak)
            await self._broadcast([job])

    async def _save_generated(
        self,
        job: Job,
        index: int,
        seed: int,
        png: bytes,
        seconds: float,
        vllm_seconds: float,
        peak: float | None,
        *,
        kind: ImageKind = ImageKind.GENERATED,
        fields: dict[str, Any] | None = None,
    ) -> None:
        try:
            info = await asyncio.to_thread(inspect_image, png)
        except ValueError as e:
            raise VllmError(JobErrorKind.UNKNOWN, f"vLLM の画像を読めません: {e}") from e
        image_id = new_id()
        now = utcnow()
        rel = self.store.image_rel(image_id, now)
        await asyncio.to_thread(self.store.write, rel, png)
        thumb = await asyncio.to_thread(self.store.save_thumb, image_id, png)
        p = job.params
        async with self.database.session() as s, s.begin():
            s.add(
                Image(
                    id=image_id,
                    user_id=job.user_id,
                    job_id=job.id,
                    kind=kind,
                    path=rel,
                    thumb_path=thumb,
                    sha256=info.sha256,
                    width=info.width,
                    height=info.height,
                    format=info.format,
                    bytes=len(png),
                    seed=seed,
                    index_in_job=index,
                    seconds=round(seconds, 3),
                    **{
                        "prompt": p.get("prompt"),
                        "prompt_ja": p.get("prompt_ja"),
                        "negative_prompt": p.get("negative_prompt"),
                        "size": p.get("size"),
                        "steps": p.get("steps"),
                        "cfg_scale": p.get("cfg_scale"),
                        "model": p.get("model"),
                        "model_type": p.get("model_type") or DEFAULT_MODEL_TYPE,
                        # edit は送ったプロンプト・指示・元画像などで上書きする
                        **(fields or {}),
                    },
                )
            )
            await s.flush()
            for pos, ref_id in enumerate(job.ref_image_ids or []):
                s.add(ImageRef(image_id=image_id, ref_image_id=ref_id, position=pos))
            row = await s.get(Job, job.id, with_for_update=True)
            assert row is not None
            row.progress_done = index + 1
            result = dict(row.result or {})
            result["image_ids"] = [*result.get("image_ids", []), str(image_id)]
            result["seeds"] = [*result.get("seeds", []), seed]
            result["vllm_seconds"] = round(vllm_seconds, 3)
            if peak is not None:
                result["peak_memory_mb"] = peak
            row.result = result
            await s.flush()
        job.progress_done = row.progress_done
        job.result = row.result
        job.updated_at = row.updated_at

    # ------------------------------------------------------------ edit

    async def _edit(self, job: Job) -> None:
        p: dict[str, Any] = job.params
        caps = await self._job_capabilities(job)
        if job.source_image_id is None:
            raise VllmError(JobErrorKind.INVALID, "編集の元画像がありません")
        ids = [job.source_image_id, *([job.mark_image_id] if job.mark_image_id else [])]
        try:
            async with self.database.session() as s:
                rows = await get_own_images_for(s, job.user_id, ids)
            source_data = await asyncio.to_thread(self.store.read, rows[0].path)
            mark_data = (
                await asyncio.to_thread(self.store.read, rows[1].path)
                if job.mark_image_id
                else None
            )
        except (LookupError, OSError, ValueError) as e:
            raise VllmError(JobErrorKind.INVALID, f"編集の元画像・印を読めません: {e}") from e
        try:
            payload: EditPayload = await asyncio.to_thread(
                compose_edit, source_data, mark_data, p["method"], p["instruction"]
            )
        except EditInputError as e:
            raise VllmError(JobErrorKind.INVALID, e.message) from e
        if await self._is_cancel_requested(job.id):
            raise JobCancelled
        seed = pick_seed(p.get("seed"), 0)
        prompt = model_edit_prompt(payload.prompt, caps.model_type)
        res = await self._client().generate_image(
            prompt,
            size=payload.size,
            seed=seed,
            steps=p["steps"],
            cfg_scale=p["cfg_scale"] if caps.adjustable_sampling else None,
            negative_prompt=None,
            images=[payload.ref()],
            model=caps.served_model,
        )
        peak = res.metrics.get("peak_memory_mb")
        await self._save_generated(
            job,
            0,
            seed,
            res.png,
            res.seconds,
            res.seconds,
            peak if isinstance(peak, int | float) else None,
            kind=ImageKind.EDITED,
            fields={
                "prompt": prompt,
                "prompt_ja": p.get("instruction_ja"),
                "size": payload.size,
                "edit_method": p["method"],
                "edit_instruction": p["instruction"],
                "parent_image_id": job.source_image_id,
            },
        )

    # ------------------------------------------------------------ video（#160）

    async def _video(self, job: Job) -> None:
        p: dict[str, Any] = job.params
        if p.get("audio_redo"):
            await self._redo_audio(job)
            return
        if job.source_image_id is not None:
            await self._extend_video(job)
            return
        caps = await self._job_capabilities(job)
        w, h = (int(x) for x in p["size"].split("x"))
        first: RefImage | None = None
        if job.ref_image_ids:
            try:
                async with self.database.session() as s:
                    rows = await get_own_images_for(s, job.user_id, job.ref_image_ids[:1])
                data = await asyncio.to_thread(self.store.read, rows[0].path)
                png = await asyncio.to_thread(fit_first_frame, data, (w, h))
            except (LookupError, OSError, ValueError) as e:
                raise VllmError(JobErrorKind.INVALID, f"先頭のフレームを読めません: {e}") from e
            first = RefImage(Path("first.png"), png, "", w, h, ".png")
        if await self._is_cancel_requested(job.id):
            raise JobCancelled
        seed = pick_seed(p.get("seed"), 0)
        extra: dict[str, Any] = {}
        if first is None:
            # 文字からの動画（t2va）は向きの指定が要る（幅・高さを渡しても）
            extra["aspect_ratio"] = p["aspect"]
        fields = self._video_fields(caps.served_model, p, w, h, p["frames"], seed, extra)
        video_id, mp4, seconds = await self._run_video(job, fields, first)
        await self._save_video(job, seed, mp4, seconds, video_id=video_id)

    @staticmethod
    def _video_fields(
        model: str,
        p: dict[str, Any],
        w: int,
        h: int,
        frames: int,
        seed: int,
        extra: dict[str, Any],
    ) -> dict[str, Any]:
        return {
            "model": model,
            "prompt": p["prompt"],
            "width": w,
            "height": h,
            "num_frames": frames,
            "fps": p["fps"],
            "num_inference_steps": p["steps"],
            "guidance_scale": p["cfg_scale"],
            "seed": seed,
            "extra_params": json.dumps({"generator_device": "cpu", **extra}),
        }

    async def _run_video(
        self, job: Job, fields: dict[str, Any], first: RefImage | None, **edit: Any
    ) -> tuple[str, bytes, float]:
        """vLLM に動画を頼み、できるまで待って mp4 を受け取る（vLLM の動画 id・mp4・秒）。

        できた動画は vLLM 側に残す（あとで続きを作るときに `continue_from` で使う。#163）。
        取り消し・失敗なら止めて消す。残す本数は `_release_old_videos` で絞る。
        """
        client = self._client()
        loop = asyncio.get_running_loop()
        t0 = loop.time()
        video_id = await client.create_video(fields, first, **edit)
        done = False
        try:
            while True:
                if await self._is_cancel_requested(job.id):
                    raise JobCancelled
                status = await client.video_status(video_id)
                if status.get("status") == "completed":
                    break
                if loop.time() - t0 > VIDEO_TIMEOUT:
                    raise VllmError(JobErrorKind.TIMEOUT, "動画が時間内にできませんでした")
                await asyncio.sleep(self.video_poll_seconds)
            mp4 = await client.video_content(video_id)
            done = True
        finally:
            if not done:
                await client.delete_video(video_id)
        return video_id, mp4, loop.time() - t0

    async def _extend_video(self, job: Job) -> None:
        """元の動画の続きを作り、後ろにつないで新しい動画として保存する（#163）。

        vLLM が元の動画の続きの情報（潜在表現）を持っていれば `continue_from` で続きを作る。
        持っていなければ（vLLM の再起動・入れ替わりのあと、古くて消えた）、
        元の動画の最後のフレームを先頭のフレームにして作り直す
        （映像はつながるが、動きと音のつながりは切れることがある）。
        """
        p: dict[str, Any] = job.params
        caps = await self._job_capabilities(job)
        w, h = (int(x) for x in p["size"].split("x"))
        try:
            async with self.database.session() as s:
                (source,) = await get_own_images_for(s, job.user_id, [job.source_image_id])
                source_job = await s.get(Job, source.job_id) if source.job_id else None
            source_mp4 = await asyncio.to_thread(self.store.read, source.path)
        except (LookupError, OSError, ValueError) as e:
            raise VllmError(JobErrorKind.INVALID, f"元の動画を読めません: {e}") from e
        if source.kind != ImageKind.VIDEO:
            raise VllmError(JobErrorKind.INVALID, "続きを作れるのは動画だけです")
        result = (source_job.result or {}) if source_job else {}
        source_vid = result.get("vllm_video_id")
        if result.get("vllm_released"):
            source_vid = None
        if await self._is_cancel_requested(job.id):
            raise JobCancelled
        seed = pick_seed(p.get("seed"), 0)
        method = "continue"
        run: tuple[str, bytes, float] | None = None
        if isinstance(source_vid, str) and source_vid:
            extra = {"aspect_ratio": p["aspect"], "continue_from": source_vid}
            fields = self._video_fields(caps.served_model, p, w, h, p["frames"], seed, extra)
            try:
                run = await self._run_video(job, fields, None)
            except VllmError as e:
                if not _is_missing_continuation(e):
                    raise
                log.info(
                    "job %s: continue_from %s を使えないので最後のフレームから", job.id, source_vid
                )
        if run is None:
            method = "last_frame"
            try:
                last = await asyncio.to_thread(last_frame_png, source_mp4)
                png = await asyncio.to_thread(fit_first_frame, last, (w, h))
            except ValueError as e:
                raise VllmError(
                    JobErrorKind.INVALID, f"元の動画の最後のフレームを読めません: {e}"
                ) from e
            first = RefImage(Path("first.png"), png, "", w, h, ".png")
            frames = frames_for(p["seconds"])
            fields = self._video_fields(caps.served_model, p, w, h, frames, seed, {})
            run = await self._run_video(job, fields, first)
        video_id, part, seconds = run
        try:
            joined = await asyncio.to_thread(concat_mp4, [source_mp4, part])
        except ValueError as e:
            raise VllmError(JobErrorKind.UNKNOWN, f"動画をつなげません: {e}") from e
        await self._save_video(
            job,
            seed,
            joined,
            seconds,
            video_id=video_id,
            parent_image_id=source.id,
            extra_result={"extend_method": method, "added_seconds": round(_mp4_seconds(part), 3)},
        )

    async def _redo_audio(self, job: Job) -> None:
        """元の動画の映像はそのままに、音声だけを作り直して新しい動画として保存する（#165）。

        vLLM-Omni の潜在表現の編集: 元の動画を `source_video` で渡し、映像のマスク 0（元のまま）・
        音声のマスク 1（作り直す）。フレーム数は元の動画と同じ
        （17n+5。延長した動画も 17 の倍数を足すので同じ並び）。
        """
        p: dict[str, Any] = job.params
        caps = await self._job_capabilities(job)
        w, h = (int(x) for x in p["size"].split("x"))
        try:
            async with self.database.session() as s:
                (source,) = await get_own_images_for(s, job.user_id, [job.source_image_id])
            source_mp4 = await asyncio.to_thread(self.store.read, source.path)
        except (LookupError, OSError, ValueError) as e:
            raise VllmError(JobErrorKind.INVALID, f"元の動画を読めません: {e}") from e
        frames = await asyncio.to_thread(_mp4_frames, source_mp4)
        if frames <= 0:
            raise VllmError(JobErrorKind.INVALID, "元の動画のフレーム数を読めません")
        if await self._is_cancel_requested(job.id):
            raise JobCancelled
        seed = pick_seed(p.get("seed"), 0)
        fields = self._video_fields(
            caps.served_model, p, w, h, frames, seed, {"aspect_ratio": p["aspect"]}
        )
        video_id, mp4, seconds = await self._run_video(
            job, fields, None, source_video=source_mp4, video_mask=0.0, audio_mask=1.0
        )
        await self._save_video(
            job,
            seed,
            mp4,
            seconds,
            video_id=video_id,
            parent_image_id=source.id,
            extra_result={"audio_redo": True},
        )

    async def _release_old_videos(self) -> None:
        """vLLM 側に残した動画を、続きに使える新しい `LATENT_CACHE_CLIPS` 本だけにする。

        それより古いものは vLLM の中でも潜在表現が消えているので、mp4 ごと消す（#163）。
        """
        async with self.database.session() as s:
            rows = (
                await s.scalars(
                    select(Job)
                    .where(
                        Job.kind == JobKind.VIDEO,
                        Job.status == JobStatus.DONE,
                        Job.result.is_not(None),
                    )
                    .order_by(Job.finished_at.desc().nulls_first(), Job.created_at.desc())
                    .limit(LATENT_CACHE_CLIPS + 64)
                )
            ).all()
        kept = 1  # いま保存しているジョブ（まだ running なので rows に入らない）の分
        stale: list[Job] = []
        for row in rows:
            r = row.result or {}
            if not r.get("vllm_video_id") or r.get("vllm_released"):
                continue
            kept += 1
            if kept > LATENT_CACHE_CLIPS:
                stale.append(row)
        if not stale:
            return
        client = self._client()
        for row in stale:
            await client.delete_video(str(row.result["vllm_video_id"]))
        async with self.database.session() as s, s.begin():
            for row in stale:
                fresh = await s.get(Job, row.id, with_for_update=True)
                if fresh is not None and fresh.result:
                    fresh.result = {**fresh.result, "vllm_released": True}

    async def _save_video(
        self,
        job: Job,
        seed: int,
        mp4: bytes,
        seconds: float,
        *,
        video_id: str | None = None,
        parent_image_id: uuid.UUID | None = None,
        extra_result: dict[str, Any] | None = None,
    ) -> None:
        try:
            info = await asyncio.to_thread(inspect_video, mp4)
        except ValueError as e:
            raise VllmError(JobErrorKind.UNKNOWN, f"vLLM の動画を読めません: {e}") from e
        image_id = new_id()
        now = utcnow()
        rel = self.store.video_rel(image_id, now)
        await asyncio.to_thread(self.store.write, rel, mp4)
        thumb = await asyncio.to_thread(self.store.save_thumb, image_id, info.poster_png)
        p = job.params
        async with self.database.session() as s, s.begin():
            s.add(
                Image(
                    id=image_id,
                    user_id=job.user_id,
                    job_id=job.id,
                    kind=ImageKind.VIDEO,
                    path=rel,
                    thumb_path=thumb,
                    sha256=info.sha256,
                    width=info.width,
                    height=info.height,
                    format="mp4",
                    bytes=len(mp4),
                    seed=seed,
                    index_in_job=0,
                    seconds=round(seconds, 3),
                    prompt=p.get("prompt"),
                    prompt_ja=p.get("prompt_ja"),
                    size=p.get("size"),
                    steps=p.get("steps"),
                    cfg_scale=p.get("cfg_scale"),
                    model=p.get("model"),
                    model_type=p.get("model_type"),
                    duration=info.duration,
                    parent_image_id=parent_image_id,
                )
            )
            await s.flush()
            for pos, ref_id in enumerate(job.ref_image_ids or []):
                s.add(ImageRef(image_id=image_id, ref_image_id=ref_id, position=pos))
            row = await s.get(Job, job.id, with_for_update=True)
            assert row is not None
            row.progress_done = 1
            row.result = {
                "image_ids": [str(image_id)],
                "seeds": [seed],
                "vllm_seconds": round(seconds, 3),
                "duration": info.duration,
                **({"vllm_video_id": video_id} if video_id else {}),
                **(extra_result or {}),
            }
            await s.flush()
        job.progress_done = row.progress_done
        job.result = row.result
        if video_id:
            try:
                await self._release_old_videos()
            except Exception:  # noqa: BLE001  後片付けの失敗で、できた動画を失敗にしない
                log.warning("vLLM に残した古い動画を消せませんでした", exc_info=True)

    # ------------------------------------------------------------ describe

    async def _describe(self, job: Job) -> None:
        p: dict[str, Any] = job.params
        image_ids = list(job.ref_image_ids or [])
        try:
            async with self.database.session() as s:
                rows = await get_own_images_for(s, job.user_id, image_ids)
            refs = await asyncio.to_thread(_describe_refs, self.store, rows)
        except (LookupError, OSError, ValueError) as e:
            raise VllmError(JobErrorKind.INVALID, f"画像を読めません: {e}") from e
        if not refs:
            raise VllmError(JobErrorKind.INVALID, "画像がありません")
        max_tokens = int(p["max_tokens"])

        async def on_partial(text: str) -> None:
            # 書いている途中の文は画面へ流すだけで、DB には残さない
            self.events.publish_partial(job.user_id, job.id, text)

        res = await self._client().describe(
            refs,
            p["prompt"],
            max_tokens=max_tokens,
            temperature=float(p["temperature"]),
            on_partial=on_partial,
        )
        usage = res.get("usage") if isinstance(res.get("usage"), dict) else None
        completion = (usage or {}).get("completion_tokens")
        truncated = isinstance(completion, int) and completion >= max_tokens
        async with self.database.session() as s, s.begin():
            descs = [
                Description(
                    image_id=iid,
                    job_id=job.id,
                    prompt=p["prompt"],
                    text=res["text"],
                    max_tokens=max_tokens,
                    temperature=float(p["temperature"]),
                    truncated=truncated,
                    usage=usage,
                )
                for iid in image_ids
            ]
            s.add_all(descs)
            await s.flush()
            row = await s.get(Job, job.id, with_for_update=True)
            assert row is not None
            row.progress_done = 1
            row.result = {
                "text": res["text"],
                "truncated": truncated,
                "usage": usage,
                "prompt": p["prompt"],
                "max_tokens": max_tokens,
                "temperature": float(p["temperature"]),
                "image_ids": [str(i) for i in image_ids],
                "description_ids": [str(d.id) for d in descs],
                "sent_sizes": [f"{r.width}x{r.height}" for r in refs],
                "vllm_seconds": res.get("seconds"),
            }
            await s.flush()

    # ------------------------------------------------------------ translate

    async def _translate(self, job: Job) -> None:
        p = job.params
        res = await self._client().translate(p["text"], p["target"])
        async with self.database.session() as s, s.begin():
            tr = Translation(
                job_id=job.id,
                user_id=job.user_id,
                source_text=p["text"],
                target=p["target"],
                text=res["text"],
                usage=res.get("usage") if isinstance(res.get("usage"), dict) else None,
            )
            s.add(tr)
            await s.flush()
            row = await s.get(Job, job.id, with_for_update=True)
            assert row is not None
            row.progress_done = 1
            row.result = {
                "text": res["text"],
                "source_text": p["text"],
                "target": p["target"],
                "usage": res.get("usage"),
                "translation_id": str(tr.id),
                "vllm_seconds": res.get("seconds"),
            }
            await s.flush()


def _describe_refs(store: FileStore, images: list[Image]) -> list[RefImage]:
    """説明文に送る画像（1024² 相当まで縮める。同期。to_thread で呼ぶ）。"""
    refs = []
    for img in images:
        data, ext, w, h = shrink_for_describe(store.read(img.path))
        refs.append(RefImage(Path(img.path), data, img.sha256, w, h, ext))
    return refs


# ---------------------------------------------------------------- アプリとの接続


async def start_worker(app: FastAPI) -> JobWorker | None:
    """lifespan から呼ぶ。DB が無ければ起こさない。"""
    database: Database | None = getattr(app.state, "db", None)
    if database is None:
        log.warning("DB が無いので実行係を起こしません")
        return None
    worker = JobWorker(database, app.state.settings, app.state.events)
    await worker.start()
    app.state.worker = worker
    return worker


async def stop_worker(app: FastAPI) -> None:
    worker: JobWorker | None = getattr(app.state, "worker", None)
    if worker is not None:
        await worker.stop()
        app.state.worker = None


def wake_worker(app: FastAPI) -> None:
    worker: JobWorker | None = getattr(app.state, "worker", None)
    if worker is not None:
        worker.wake()


def _is_missing_continuation(e: VllmError) -> bool:
    """vLLM が continue_from の元を知らない（再起動・入れ替わり・古くて消えた）ときの失敗か。"""
    msg = e.message
    return "continue_from" in msg and (
        "unknown or has not completed" in msg or "no cached latents" in msg
    )


def _mp4_seconds(data: bytes) -> float:
    try:
        return inspect_video(data).duration
    except ValueError:
        return 0.0


def _mp4_frames(data: bytes) -> int:
    """mp4 の映像のフレーム数（入れ物に書かれていなければ数える）。"""
    import io

    import av

    try:
        with av.open(io.BytesIO(data)) as c:
            stream = c.streams.video[0]
            if stream.frames:
                return int(stream.frames)
            return sum(1 for pkt in c.demux(stream) if pkt.size)
    except Exception:  # noqa: BLE001
        return 0
