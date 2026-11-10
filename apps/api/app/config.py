"""環境変数の読み込み（doc/design/app-architecture.md の 5.6 節）。

値は環境変数だけから読む。`.env` の読み込みと `.config/*.json` の展開は
ルートの起動スクリプトが行う。
相対パスの既定（`../../logs/server.json`・`../../data`）は apps/api からの相対で、
作業ディレクトリによらず apps/api の場所から解決する。
"""

from functools import lru_cache
from pathlib import Path
from typing import Annotated, Literal
from urllib.parse import urlsplit

from pydantic import field_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict
from starlette.requests import Request

# apps/api（このファイルは apps/api/app/config.py）
API_DIR = Path(__file__).resolve().parent.parent


def _resolve(path: Path) -> Path:
    """相対パスを apps/api から解決する。絶対パス（コンテナの `/data` など）はそのまま。"""
    return path if path.is_absolute() else (API_DIR / path).resolve()


class Settings(BaseSettings):
    model_config = SettingsConfigDict(case_sensitive=True, extra="ignore")

    # どちらも「起動では落とさず、使う口で断る」。/api/health を DB 無しで返すため。
    # - DATABASE_URL が無ければ、DB を使う口（get_db）が 503 db_unavailable を返す
    #   （起動時に警告をログに出す）
    # - SESSION_SECRET が無ければ、署名を使う口（Phase 2）が 503 を返す。
    #   設定するなら 32 文字以上（短ければ起動で落とす）
    DATABASE_URL: str | None = None  # postgresql+psycopg://atelier:…@127.0.0.1:5432/atelier_dev
    SESSION_SECRET: str | None = None  # Cookie と一時トークンの署名鍵（32 バイト以上）

    VLLM_URL: str = "http://127.0.0.1:8091"
    VLLM_INFO_FILE: Path = Path("../../logs/server.json")
    DATA_DIR: Path = Path("../../data/dev")  # 起動スクリプトは data/<env>/ を渡す（#59）

    COOKIE_SECURE: bool = False
    ALLOWED_ORIGINS: Annotated[list[str], NoDecode] = ["http://localhost:3000"]
    DEBUG: bool = False

    GITHUB_CLIENT_ID: str | None = None
    GITHUB_CLIENT_SECRET: str | None = None
    GITHUB_REDIRECT_URL: str | None = None  # 無ければ github_redirect_url が組み立てる
    GITHUB_ORG: str = ""
    # github.com と api.github.com の場所。e2e でモック（tests/mock_github.py）に向けるときに変える
    GITHUB_OAUTH_URL: str = "https://github.com"
    GITHUB_API_URL: str = "https://api.github.com"
    ADMIN_GITHUB_LOGIN: str = ""

    MAIL_PROVIDER: Literal["none", "smtp"] = "none"
    MAIL_SMTP_HOST: str | None = None
    MAIL_SMTP_PORT: int = 587
    MAIL_SMTP_USER: str | None = None
    MAIL_SMTP_PASSWORD: str | None = None
    MAIL_SMTP_FROM: str | None = None

    SESSION_IDLE_HOURS: int = 12
    SESSION_REMEMBER_DAYS: int = 30
    MAX_QUEUED_PER_USER: int = 5

    @field_validator("ALLOWED_ORIGINS", mode="before")
    @classmethod
    def _split_origins(cls, value: object) -> object:
        if isinstance(value, str):
            return [o.strip().rstrip("/") for o in value.split(",") if o.strip()]
        return value

    @field_validator("GITHUB_OAUTH_URL", "GITHUB_API_URL", mode="after")
    @classmethod
    def _strip_slash(cls, value: str) -> str:
        return value.rstrip("/")

    @field_validator("SESSION_SECRET", mode="after")
    @classmethod
    def _check_secret(cls, value: str | None) -> str | None:
        if value is not None and len(value.encode()) < 32:
            raise ValueError("SESSION_SECRET は 32 バイト以上にしてください")
        return value

    @field_validator("VLLM_INFO_FILE", "DATA_DIR", mode="after")
    @classmethod
    def _resolve_path(cls, value: Path) -> Path:
        return _resolve(value)

    @property
    def app_origin(self) -> str:
        """画面のオリジン。GitHub から戻ったあとの行き先と、招待リンクの URL に使う。

        GITHUB_REDIRECT_URL があれば、そのオリジンにする。ログイン途中の一時 Cookie は
        GitHub から戻る先のオリジンに置かれるので、画面もそこへ戻さないと続きができない
        （LAN の IP で開いているのに localhost の画面へ戻される、ということが起きる）。
        無ければ ALLOWED_ORIGINS の先頭。
        """
        if self.GITHUB_REDIRECT_URL:
            parts = urlsplit(self.GITHUB_REDIRECT_URL)
            if parts.scheme and parts.netloc:
                return f"{parts.scheme}://{parts.netloc}"
        return self.ALLOWED_ORIGINS[0]

    @property
    def github_redirect_url(self) -> str:
        if self.GITHUB_REDIRECT_URL:
            return self.GITHUB_REDIRECT_URL
        return f"{self.ALLOWED_ORIGINS[0]}/api/auth/github/callback"


@lru_cache
def get_settings() -> Settings:
    return Settings()


def get_app_settings(request: Request) -> Settings:
    """ルートで使う設定。`create_app(settings)` に渡したもの（テストで差し替えられる）。"""
    return request.app.state.settings
