"""列の取りうる値（設計 6 節・5.3 節）。値の正本はここだけ。

DB では文字列＋CHECK（`sa.Enum(native_enum=False)`）で持つ。PostgreSQL の enum 型は
値を足すのに ALTER TYPE が要るので使わない。値を足したら Alembic のリビジョンで
CHECK を作り直す（autogenerate は CHECK の変化を拾わないので手で書く）。
"""

from enum import StrEnum


class UserRole(StrEnum):
    USER = "user"
    ADMIN = "admin"


class ResetTokenKind(StrEnum):
    """password_reset_tokens の種類。"""

    RESET_LINK = "reset_link"  # メールで送る再設定リンク（1 時間・1 回）
    TEMP_PASSWORD = "temp_password"  # 管理者が発行する一時パスワード


class ResetIssuedBy(StrEnum):
    SELF = "self"
    ADMIN = "admin"


class JobKind(StrEnum):
    GENERATE = "generate"
    EDIT = "edit"
    DESCRIBE = "describe"
    TRANSLATE = "translate"
    VIDEO = "video"  # 動画（音声つき）の生成（MiniMax-H3。#160）


class JobStatus(StrEnum):
    QUEUED = "queued"
    RUNNING = "running"
    DONE = "done"
    FAILED = "failed"
    CANCELLED = "cancelled"


# 待ち行列に載っている（同時に出せる数の勘定に入る）状態
ACTIVE_JOB_STATUSES = (JobStatus.QUEUED, JobStatus.RUNNING)


class JobErrorKind(StrEnum):
    VRAM = "vram"
    TIMEOUT = "timeout"
    SERVER_STOPPED = "server_stopped"
    SERVER_RESTART = "server_restart"
    INVALID = "invalid"
    UNKNOWN = "unknown"


class ImageKind(StrEnum):
    GENERATED = "generated"
    EDITED = "edited"
    UPLOADED = "uploaded"
    MARK = "mark"
    VIDEO = "video"  # 生成した動画（mp4・音声つき。#160）。縮小版は先頭のフレーム
