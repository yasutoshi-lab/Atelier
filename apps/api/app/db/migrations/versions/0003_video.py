"""動画（MiniMax-H3。#160）: ジョブと画像の種類に video を足し、images に動画の長さを足す

種類の列は文字列＋CHECK（app/db/enums.py）なので、CHECK を作り直す。

Revision ID: 0003
Revises: 0002
Create Date: 2026-11-19 00:00:00

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0003"
down_revision: str | Sequence[str] | None = "0002"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

JOB_KINDS = ("generate", "edit", "describe", "translate")
IMAGE_KINDS = ("generated", "edited", "uploaded", "mark")


def _check(table: str, kinds: Sequence[str]) -> None:
    values = ", ".join(f"'{k}'" for k in kinds)
    op.drop_constraint(op.f(f"ck_{table}_kind"), table, type_="check")
    op.create_check_constraint(op.f(f"ck_{table}_kind"), table, f"kind IN ({values})")


def upgrade() -> None:
    _check("jobs", (*JOB_KINDS, "video"))
    _check("images", (*IMAGE_KINDS, "video"))
    op.add_column("images", sa.Column("duration", sa.Float(), nullable=True))


def downgrade() -> None:
    # 動画のジョブと動画は、種類を戻す前に消す（CHECK に合わなくなるため）
    op.execute("DELETE FROM image_refs WHERE image_id IN (SELECT id FROM images WHERE kind = 'video')")
    op.execute("UPDATE jobs SET source_image_id = NULL WHERE source_image_id IN (SELECT id FROM images WHERE kind = 'video')")
    op.execute("DELETE FROM images WHERE kind = 'video'")
    op.execute("DELETE FROM jobs WHERE kind = 'video'")
    op.drop_column("images", "duration")
    _check("images", IMAGE_KINDS)
    _check("jobs", JOB_KINDS)
