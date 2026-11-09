"""モデルの土台: DeclarativeBase・UUIDv7 の主キー・作成／更新の時刻。

- 主キーは UUIDv7（時刻順に並ぶ）。Python 側で `new_id()` が採番する
- `created_at` / `updated_at` は timestamptz。DB の now() が入れる
- 制約名は naming convention で決める（Alembic のリビジョンで名前が揺れないように）
"""

import enum
import uuid
from datetime import datetime

import sqlalchemy as sa
import uuid_utils.compat
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

NAMING_CONVENTION = {
    "ix": "ix_%(table_name)s_%(column_0_N_name)s",
    "uq": "uq_%(table_name)s_%(column_0_N_name)s",
    "ck": "ck_%(table_name)s_%(constraint_name)s",
    "fk": "fk_%(table_name)s_%(column_0_name)s_%(referred_table_name)s",
    "pk": "pk_%(table_name)s",
}


def new_id() -> uuid.UUID:
    """UUIDv7 を標準の uuid.UUID で返す。"""
    return uuid_utils.compat.uuid7()


def str_enum(enum_cls: type[enum.StrEnum], name: str) -> sa.Enum:
    """StrEnum を「文字列＋CHECK」の列型にする（PostgreSQL の enum 型は使わない）。

    CHECK の名前は `ck_<表>_<name>`。
    """
    return sa.Enum(
        enum_cls,
        name=name,
        native_enum=False,
        create_constraint=True,
        length=32,
        validate_strings=True,
        values_callable=lambda cls: [m.value for m in cls],
    )


class Base(DeclarativeBase):
    metadata = sa.MetaData(naming_convention=NAMING_CONVENTION)

    # INSERT / UPDATE のあとに DB が入れた値（created_at・updated_at）を RETURNING で取り直す。
    # async では期限切れの属性を後から読むと MissingGreenlet になるため。
    __mapper_args__ = {"eager_defaults": True}

    type_annotation_map = {
        datetime: sa.DateTime(timezone=True),
        dict: JSONB,
    }


class IdMixin:
    id: Mapped[uuid.UUID] = mapped_column(
        sa.Uuid, primary_key=True, default=new_id, sort_order=-100
    )


class TimestampMixin:
    # sort_order: 表の列の並びで id を先頭、時刻を末尾にする
    created_at: Mapped[datetime] = mapped_column(server_default=sa.func.now(), sort_order=100)
    updated_at: Mapped[datetime] = mapped_column(
        server_default=sa.func.now(), onupdate=sa.func.now(), sort_order=100
    )
