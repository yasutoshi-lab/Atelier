"""パスワード（Argon2id。argon2-cffi の既定の設定）。

- 決まりは 12 文字以上だけ（文字の種類は問わない。ui-requirements 4.7 節）。長さの上限は
  ハッシュの負荷を抑えるための 1024 文字
- `verify_password` は照合できなければ False（例外にしない）。利用者がいない・パスワード未設定の
  ときも `verify_password(None, ...)` で同じだけ時間を使い、有無を応答時間で漏らさない
"""

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError, VerifyMismatchError

from app.core.errors import ApiError

MIN_LENGTH = 12
MAX_LENGTH = 1024

_hasher = PasswordHasher()
# 利用者がいないときに照合する捨てのハッシュ（応答時間を揃える）
_DUMMY_HASH = _hasher.hash("dummy-password-for-timing")


def hash_password(password: str) -> str:
    return _hasher.hash(password)


def verify_password(password_hash: str | None, password: str) -> bool:
    try:
        return _hasher.verify(password_hash or _DUMMY_HASH, password) and bool(password_hash)
    except (VerifyMismatchError, VerificationError, InvalidHashError):
        return False


def needs_rehash(password_hash: str) -> bool:
    try:
        return _hasher.check_needs_rehash(password_hash)
    except InvalidHashError:
        return False


def validate_password(password: str, field: str = "password") -> None:
    """決まりに合わなければ 422 invalid（`fields` に欄の名前）。"""
    if len(password) < MIN_LENGTH:
        message = f"パスワードは {MIN_LENGTH} 文字以上にしてください"
    elif len(password) > MAX_LENGTH:
        message = f"パスワードは {MAX_LENGTH} 文字以下にしてください"
    else:
        return
    raise ApiError(
        422, "invalid", message, extra={"fields": [{"loc": [field], "message": message}]}
    )
