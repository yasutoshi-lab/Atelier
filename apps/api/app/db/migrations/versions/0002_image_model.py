"""images に作ったモデル（model・model_type）を足す（#92）

MiniMax-H3-Image を足し、ライブラリでどのモデルで作った画像かを分かるようにする。
それより前の画像は null（どのモデルだったかは残っていない）。

Revision ID: 0002
Revises: 0001
Create Date: 2026-11-17 00:00:00

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0002"
down_revision: str | Sequence[str] | None = "0001"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("images", sa.Column("model", sa.String(length=32), nullable=True))
    op.add_column("images", sa.Column("model_type", sa.String(length=16), nullable=True))


def downgrade() -> None:
    op.drop_column("images", "model_type")
    op.drop_column("images", "model")
