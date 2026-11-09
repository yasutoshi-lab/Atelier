"""使用量（設計 5.3 節「ジョブの完了時に images の件数を数える」、#33 の 5.2 節）。

数え方:
    - 数えるのは生成（generated）と編集（edited）の画像の枚数。
      アップロード・印・説明文・訳文は数えない
    - 画像の行はジョブが 1 枚終えるたびに作られる（queue.py）ので、`images.created_at` を
      「その 1 枚が終わった時刻」とみなす。取り消し・失敗したジョブでも、できた分は数える
      （GPU を使った分なので）
    - ライブラリから削除した画像（`deleted_at`）も数える（消せば枠が戻る、にしないため）
    - 区切りは日本時間（UTC+9。夏時間が無いので固定の差で持ち、tzdata に頼らない）。
      今日は 0:00 から、今週は月曜 0:00 から（ISO 8601 の週）

上限（`users.daily_limit` / `weekly_limit`）による受付の制限は M2。ここは数えるだけ。
"""

from __future__ import annotations

import uuid
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import utcnow
from app.db.enums import ImageKind
from app.db.models import Image

USAGE_TZ = timezone(timedelta(hours=9), "JST")
COUNTED_KINDS = (ImageKind.GENERATED, ImageKind.EDITED)


@dataclass(frozen=True)
class UsageCount:
    today: int = 0
    week: int = 0


def usage_windows(now: datetime) -> tuple[datetime, datetime]:
    """(今日の始まり, 今週の始まり)。どちらも日本時間の 0:00 を aware な datetime で返す。"""
    local = now.astimezone(USAGE_TZ)
    day = local.replace(hour=0, minute=0, second=0, microsecond=0)
    week = day - timedelta(days=day.weekday())
    return day, week


async def count_usage(
    db: AsyncSession, user_ids: Iterable[uuid.UUID], *, now: datetime | None = None
) -> dict[uuid.UUID, UsageCount]:
    """利用者ごとの今日・今週の枚数。画像の無い利用者は結果に含めない（0 として扱う）。"""
    ids = list(dict.fromkeys(user_ids))
    if not ids:
        return {}
    day, week = usage_windows(now or utcnow())
    rows = (
        await db.execute(
            select(
                Image.user_id,
                func.count().filter(Image.created_at >= day).label("today"),
                func.count().label("week"),
            )
            .where(
                Image.user_id.in_(ids),
                Image.kind.in_(COUNTED_KINDS),
                Image.created_at >= week,
            )
            .group_by(Image.user_id)
        )
    ).all()
    return {r.user_id: UsageCount(today=r.today, week=r.week) for r in rows}


async def user_usage(
    db: AsyncSession, user_id: uuid.UUID, *, now: datetime | None = None
) -> UsageCount:
    return (await count_usage(db, [user_id], now=now)).get(user_id, UsageCount())
