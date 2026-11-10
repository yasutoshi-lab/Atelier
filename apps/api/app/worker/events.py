"""プロセス内の pub/sub（設計 5.3 節の「通知」）。`GET /api/jobs/events` の SSE が購読する。

イベント:
- `job`: 自分のジョブの状態・進み具合。data はジョブの JSON（`app.service.jobs.job_out`）。
  持ち主の購読者にだけ届く
- `partial`: 書いている途中の説明文。data は `{"job_id", "text"}`（途中の全文）。持ち主にだけ届く。
  DB には残さない（つなぎ直したら、次の `partial` か完了の `job` で追いつく）
- `queue`: サーバー全体の行列の変化。data は `GET /api/jobs/queue` と同じ形。
  全員に届くが、中身は購読者ごとに作る（他人のジョブは種類と目安だけ。
  `mine` と `job_id` は自分の分だけ）

`EventBus` は `create_app` が `app.state.events` に置く（テストでも lifespan なしで使える）。
1 つのイベントループの中だけで使う（asyncio.Queue）。
"""

from __future__ import annotations

import asyncio
import logging
import uuid
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

log = logging.getLogger(__name__)

# 購読者 1 人の未送信の上限。溢れたら接続を閉じる（ブラウザの EventSource が繋ぎ直し、
# 接続時の「現在の状態」で追いつく）
SUBSCRIBER_BUFFER = 256


@dataclass(frozen=True)
class Event:
    event: str  # "job" / "partial" / "queue"
    data: dict[str, Any]


# 行列の生データ（持ち主の id 入り）を、購読者ごとの JSON にする関数
QueueRenderer = Callable[[uuid.UUID], dict[str, Any]]


@dataclass(eq=False)
class Subscriber:
    user_id: uuid.UUID
    queue: asyncio.Queue[Event | None] = field(
        default_factory=lambda: asyncio.Queue(SUBSCRIBER_BUFFER)
    )
    closed: bool = False

    def put(self, event: Event | None) -> None:
        if self.closed:
            return
        try:
            self.queue.put_nowait(event)
        except asyncio.QueueFull:
            log.warning("SSE の購読者が追いつかないので閉じます（user=%s）", self.user_id)
            self.close()

    def close(self) -> None:
        if self.closed:
            return
        self.closed = True
        # 待っている get を起こす（溢れていても None を入れる余地を作る）
        while True:
            try:
                self.queue.put_nowait(None)
                return
            except asyncio.QueueFull:
                self.queue.get_nowait()

    async def get(self) -> Event | None:
        """次のイベント。閉じたら None。"""
        if self.closed and self.queue.empty():
            return None
        return await self.queue.get()


class EventBus:
    def __init__(self) -> None:
        self._subs: set[Subscriber] = set()

    def subscribe(self, user_id: uuid.UUID) -> Subscriber:
        sub = Subscriber(user_id)
        self._subs.add(sub)
        return sub

    def unsubscribe(self, sub: Subscriber) -> None:
        self._subs.discard(sub)
        sub.close()

    @property
    def subscriber_count(self) -> int:
        return len(self._subs)

    def publish_job(self, user_id: uuid.UUID, job: dict[str, Any]) -> None:
        event = Event("job", job)
        for sub in list(self._subs):
            if sub.user_id == user_id:
                sub.put(event)

    def publish_partial(self, user_id: uuid.UUID, job_id: uuid.UUID, text: str) -> None:
        event = Event("partial", {"job_id": str(job_id), "text": text})
        for sub in list(self._subs):
            if sub.user_id == user_id:
                sub.put(event)

    def publish_queue(self, render: QueueRenderer) -> None:
        for sub in list(self._subs):
            sub.put(Event("queue", render(sub.user_id)))

    def close_all(self) -> None:
        for sub in list(self._subs):
            self.unsubscribe(sub)
