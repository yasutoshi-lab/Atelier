"""DB の表（doc/design/app-architecture.md の 6 節）。

決めごと:
- 主キーはすべて UUIDv7（`IdMixin`）。時刻は timestamptz（`TimestampMixin`）
- 種類・状態の列は `app.db.enums` の StrEnum を文字列＋CHECK で持つ
- メールアドレスと許可一覧の GitHub ユーザー名は小文字で入れる（CHECK で強制）。
  比べる側も小文字にする
- 利用者は消さずに無効化する（`disabled_at`）。利用者の持ち物（ジョブ・画像）は ON DELETE で消さない
- 画像の削除は論理削除（`images.deleted_at`）
- async では遅延読み込みが使えないので relationship は置いていない。結合は select で書く
"""

import uuid
from datetime import datetime
from typing import Any

import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import ARRAY, JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, IdMixin, TimestampMixin, str_enum
from app.db.enums import (
    ImageKind,
    JobErrorKind,
    JobKind,
    JobStatus,
    ResetIssuedBy,
    ResetTokenKind,
    UserRole,
)

EMPTY_JSON = sa.text("'{}'::jsonb")


def _user_fk(ondelete: str | None = None) -> sa.ForeignKey:
    return sa.ForeignKey("users.id", ondelete=ondelete)


# ---------------------------------------------------------------- 利用者・認証


class User(IdMixin, TimestampMixin, Base):
    __tablename__ = "users"
    __table_args__ = (
        # GitHub だけ・パスワードだけ・両方の 3 通り。どちらも無い利用者は作れない
        sa.CheckConstraint(
            "github_id IS NOT NULL OR password_hash IS NOT NULL", name="login_method"
        ),
        sa.CheckConstraint("email = lower(email)", name="email_lower"),
    )

    display_name: Mapped[str] = mapped_column(sa.String(100))
    email: Mapped[str | None] = mapped_column(sa.String(320), unique=True)
    role: Mapped[UserRole] = mapped_column(
        str_enum(UserRole, "role"), default=UserRole.USER, server_default=UserRole.USER.value
    )
    disabled_at: Mapped[datetime | None]

    github_id: Mapped[int | None] = mapped_column(sa.BigInteger, unique=True)
    github_login: Mapped[str | None] = mapped_column(sa.String(39), index=True)
    github_avatar_url: Mapped[str | None] = mapped_column(sa.Text)

    password_hash: Mapped[str | None] = mapped_column(sa.Text)
    password_changed_at: Mapped[datetime | None]
    # 管理者が一時パスワードを発行したら true。次のログインで変更を求める
    must_change_password: Mapped[bool] = mapped_column(default=False, server_default=sa.false())

    agreed_license_at: Mapped[datetime | None]
    agreed_responsibility_at: Mapped[datetime | None]

    daily_limit: Mapped[int | None]
    weekly_limit: Mapped[int | None]
    # テーマ・既定値・通知（PUT /api/me/settings）
    settings: Mapped[dict] = mapped_column(default=dict, server_default=EMPTY_JSON)

    last_login_at: Mapped[datetime | None]


class UserSession(IdMixin, TimestampMixin, Base):
    """ログインのセッション。Cookie `atelier_session` の値の SHA-256 を token_hash に持つ。"""

    __tablename__ = "sessions"

    user_id: Mapped[uuid.UUID] = mapped_column(_user_fk("CASCADE"), index=True)
    token_hash: Mapped[str] = mapped_column(sa.String(64), unique=True)
    remember: Mapped[bool] = mapped_column(default=False, server_default=sa.false())
    expires_at: Mapped[datetime]
    last_used_at: Mapped[datetime] = mapped_column(server_default=sa.func.now())
    reauth_at: Mapped[datetime | None]
    user_agent: Mapped[str | None] = mapped_column(sa.Text)
    ip: Mapped[str | None] = mapped_column(sa.String(45))
    revoked_at: Mapped[datetime | None]


class LoginFailure(IdMixin, Base):
    """パスワードログインの失敗（同じメール宛て 10 回／15 分の判定）。古い行は定期に消す。"""

    __tablename__ = "login_failures"
    __table_args__ = (sa.Index(None, "email", "failed_at"),)

    email: Mapped[str] = mapped_column(sa.String(320))
    failed_at: Mapped[datetime] = mapped_column(server_default=sa.func.now())


class PasswordResetToken(IdMixin, TimestampMixin, Base):
    """再設定リンク（kind=reset_link）と管理者の一時パスワード（kind=temp_password）。"""

    __tablename__ = "password_reset_tokens"

    user_id: Mapped[uuid.UUID] = mapped_column(_user_fk("CASCADE"), index=True)
    kind: Mapped[ResetTokenKind] = mapped_column(str_enum(ResetTokenKind, "kind"))
    token_hash: Mapped[str] = mapped_column(sa.String(64), unique=True)
    expires_at: Mapped[datetime]
    used_at: Mapped[datetime | None]
    issued_by: Mapped[ResetIssuedBy] = mapped_column(str_enum(ResetIssuedBy, "issued_by"))
    # issued_by=admin のとき、発行した管理者
    issued_by_user_id: Mapped[uuid.UUID | None] = mapped_column(_user_fk("SET NULL"))


class AllowlistEntry(IdMixin, TimestampMixin, Base):
    __tablename__ = "allowlist"
    __table_args__ = (sa.CheckConstraint("github_login = lower(github_login)", name="login_lower"),)

    github_login: Mapped[str] = mapped_column(sa.String(39), unique=True)
    added_by: Mapped[uuid.UUID | None] = mapped_column(_user_fk("SET NULL"))
    note: Mapped[str | None] = mapped_column(sa.Text)


class Invite(IdMixin, TimestampMixin, Base):
    __tablename__ = "invites"
    __table_args__ = (
        sa.CheckConstraint("max_uses >= 1", name="max_uses_positive"),
        sa.CheckConstraint("used_count >= 0 AND used_count <= max_uses", name="used_count_range"),
    )

    code_hash: Mapped[str] = mapped_column(sa.String(64), unique=True)
    created_by: Mapped[uuid.UUID | None] = mapped_column(_user_fk("SET NULL"))
    expires_at: Mapped[datetime]
    max_uses: Mapped[int] = mapped_column(default=1, server_default="1")
    used_count: Mapped[int] = mapped_column(default=0, server_default="0")
    revoked_at: Mapped[datetime | None]
    note: Mapped[str | None] = mapped_column(sa.Text)


# ---------------------------------------------------------------- ジョブ・画像


class Job(IdMixin, TimestampMixin, Base):
    """待ち行列の正本（5.3 節）。"""

    __tablename__ = "jobs"
    __table_args__ = (
        sa.Index(None, "status", "created_at"),
        sa.Index(None, "user_id", "created_at"),
        sa.CheckConstraint(
            "progress_done >= 0 AND progress_total >= 0 AND progress_done <= progress_total",
            name="progress_range",
        ),
    )

    user_id: Mapped[uuid.UUID] = mapped_column(_user_fk())
    kind: Mapped[JobKind] = mapped_column(str_enum(JobKind, "kind"))
    status: Mapped[JobStatus] = mapped_column(
        str_enum(JobStatus, "status"),
        default=JobStatus.QUEUED,
        server_default=JobStatus.QUEUED.value,
    )
    # プロンプト・訳す前の日本語・サイズ・枚数・steps・cfg・negative・seed・method・instruction・
    # max_tokens・temperature
    params: Mapped[dict] = mapped_column(default=dict, server_default=EMPTY_JSON)
    # 渡した順。FK は張れない（配列）ので、存在と所有はジョブの受付で確かめる
    ref_image_ids: Mapped[list[uuid.UUID]] = mapped_column(
        ARRAY(sa.Uuid), default=list, server_default=sa.text("'{}'::uuid[]")
    )
    # images.job_id と循環するので、FK は表を作ったあとに ALTER で足す（use_alter）
    source_image_id: Mapped[uuid.UUID | None] = mapped_column(
        sa.ForeignKey("images.id", ondelete="SET NULL", use_alter=True)
    )
    mark_image_id: Mapped[uuid.UUID | None] = mapped_column(
        sa.ForeignKey("images.id", ondelete="SET NULL", use_alter=True)
    )
    progress_done: Mapped[int] = mapped_column(default=0, server_default="0")
    progress_total: Mapped[int] = mapped_column(default=0, server_default="0")
    cancel_requested_at: Mapped[datetime | None]
    started_at: Mapped[datetime | None]
    finished_at: Mapped[datetime | None]
    seconds: Mapped[float | None]
    error_kind: Mapped[JobErrorKind | None] = mapped_column(str_enum(JobErrorKind, "error_kind"))
    error_message: Mapped[str | None] = mapped_column(sa.Text)
    # 説明文・訳文・usage・peak_memory_mb
    result: Mapped[dict | None]


class Image(IdMixin, TimestampMixin, Base):
    """生成・編集・アップロード・印の画像と、生成した動画（kind=video。#160）。

    ライブラリの一覧はこの表だけで出す。
    """

    __tablename__ = "images"
    __table_args__ = (
        # ライブラリのカーソル（created_at, id）
        sa.Index(None, "user_id", "created_at", "id"),
        # 同じ内容のアップロードは利用者ごとに 1 つだけ（5.5 節）。生成・編集・印は
        # 同じ画素になりうる（シード固定の再生成など）ので対象にしない
        sa.Index(
            "uq_images_user_id_sha256_uploaded",
            "user_id",
            "sha256",
            unique=True,
            postgresql_where=sa.text("kind = 'uploaded'"),
        ),
        sa.Index(
            "ix_images_prompt_trgm",
            "prompt",
            postgresql_using="gin",
            postgresql_ops={"prompt": "gin_trgm_ops"},
        ),
        sa.Index(
            "ix_images_prompt_ja_trgm",
            "prompt_ja",
            postgresql_using="gin",
            postgresql_ops={"prompt_ja": "gin_trgm_ops"},
        ),
    )

    user_id: Mapped[uuid.UUID] = mapped_column(_user_fk())
    # アップロードは null
    job_id: Mapped[uuid.UUID | None] = mapped_column(
        sa.ForeignKey("jobs.id", ondelete="SET NULL"), index=True
    )
    kind: Mapped[ImageKind] = mapped_column(str_enum(ImageKind, "kind"))
    # DATA_DIR からの相対パス（9.4 節）
    path: Mapped[str] = mapped_column(sa.Text)
    thumb_path: Mapped[str | None] = mapped_column(sa.Text)
    sha256: Mapped[str] = mapped_column(sa.String(64), index=True)
    width: Mapped[int]
    height: Mapped[int]
    format: Mapped[str] = mapped_column(sa.String(16))
    bytes: Mapped[int] = mapped_column(sa.BigInteger)

    # ジョブの条件（非正規化。アップロードと印は null）
    seed: Mapped[int | None] = mapped_column(sa.BigInteger)
    index_in_job: Mapped[int | None]
    seconds: Mapped[float | None]
    prompt: Mapped[str | None] = mapped_column(sa.Text)
    prompt_ja: Mapped[str | None] = mapped_column(sa.Text)
    negative_prompt: Mapped[str | None] = mapped_column(sa.Text)
    size: Mapped[str | None] = mapped_column(sa.String(16))  # "1024x1024"
    steps: Mapped[int | None]
    cfg_scale: Mapped[float | None]
    edit_method: Mapped[str | None] = mapped_column(sa.String(32))
    edit_instruction: Mapped[str | None] = mapped_column(sa.Text)
    # 作ったモデル（turbo / uc / h3 / h3v と qwen / minimax / minimax-video。
    # #92 より前の画像とアップロード・印は null）
    model: Mapped[str | None] = mapped_column(sa.String(32))
    model_type: Mapped[str | None] = mapped_column(sa.String(16))
    # 動画の長さ（秒。kind=video だけ。#160）
    duration: Mapped[float | None]
    # 編集の元（系譜）
    parent_image_id: Mapped[uuid.UUID | None] = mapped_column(
        sa.ForeignKey("images.id", ondelete="SET NULL"), index=True
    )

    favorite: Mapped[bool] = mapped_column(default=False, server_default=sa.false())
    deleted_at: Mapped[datetime | None]


class ImageRef(IdMixin, TimestampMixin, Base):
    """生成に渡した参考画像（順番つき）。"""

    __tablename__ = "image_refs"
    __table_args__ = (sa.UniqueConstraint("image_id", "position"),)

    image_id: Mapped[uuid.UUID] = mapped_column(sa.ForeignKey("images.id", ondelete="CASCADE"))
    ref_image_id: Mapped[uuid.UUID] = mapped_column(sa.ForeignKey("images.id"), index=True)
    position: Mapped[int] = mapped_column(sa.SmallInteger)


class Description(IdMixin, TimestampMixin, Base):
    __tablename__ = "descriptions"

    image_id: Mapped[uuid.UUID] = mapped_column(
        sa.ForeignKey("images.id", ondelete="CASCADE"), index=True
    )
    job_id: Mapped[uuid.UUID | None] = mapped_column(
        sa.ForeignKey("jobs.id", ondelete="SET NULL"), index=True
    )
    prompt: Mapped[str | None] = mapped_column(sa.Text)
    text: Mapped[str] = mapped_column(sa.Text)
    max_tokens: Mapped[int | None]
    temperature: Mapped[float | None]
    truncated: Mapped[bool] = mapped_column(default=False, server_default=sa.false())
    usage: Mapped[dict | None]


class Translation(IdMixin, TimestampMixin, Base):
    __tablename__ = "translations"

    job_id: Mapped[uuid.UUID | None] = mapped_column(
        sa.ForeignKey("jobs.id", ondelete="SET NULL"), index=True
    )
    user_id: Mapped[uuid.UUID] = mapped_column(_user_fk(), index=True)
    source_text: Mapped[str] = mapped_column(sa.Text)
    target: Mapped[str] = mapped_column(sa.String(16))  # "en" / "ja"
    text: Mapped[str] = mapped_column(sa.Text)
    usage: Mapped[dict | None]


# ---------------------------------------------------------------- サーバーの設定


class ServerSetting(IdMixin, TimestampMixin, Base):
    """サーバー全体の設定（使用量の既定の上限・github_org・メールの許可ドメイン）。"""

    __tablename__ = "settings"

    key: Mapped[str] = mapped_column(sa.String(100), unique=True)
    # 数値・文字列・オブジェクトのどれでもよい（JSON の値）
    value: Mapped[Any] = mapped_column(JSONB, nullable=False)
