import pytest

from app.config import API_DIR, Settings


def test_defaults_resolve_from_api_dir(monkeypatch: pytest.MonkeyPatch, tmp_path) -> None:
    for name in ("DATA_DIR", "VLLM_INFO_FILE", "DATABASE_URL", "SESSION_SECRET"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.chdir(tmp_path)  # 作業ディレクトリに依存しないこと
    s = Settings()
    repo = API_DIR.parent.parent
    assert s.DATA_DIR == repo / "data" / "dev"
    assert s.VLLM_INFO_FILE == repo / "logs" / "server.json"
    assert s.DATABASE_URL is None
    assert s.SESSION_SECRET is None


def test_env_values(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("GITHUB_REDIRECT_URL", raising=False)
    monkeypatch.setenv("ALLOWED_ORIGINS", "http://localhost:3000, http://192.168.1.10:3000/")
    monkeypatch.setenv("DATA_DIR", "/data")
    monkeypatch.setenv("COOKIE_SECURE", "1")
    monkeypatch.setenv("DEBUG", "0")
    s = Settings()
    assert s.ALLOWED_ORIGINS == ["http://localhost:3000", "http://192.168.1.10:3000"]
    assert str(s.DATA_DIR) == "/data"
    assert s.COOKIE_SECURE is True
    assert s.DEBUG is False
    assert s.github_redirect_url == "http://localhost:3000/api/auth/github/callback"


def test_app_origin_follows_github_redirect_url(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("ALLOWED_ORIGINS", "http://localhost:3000,http://192.168.11.14:3000")
    monkeypatch.delenv("GITHUB_REDIRECT_URL", raising=False)
    assert Settings().app_origin == "http://localhost:3000"
    # LAN の IP で開くときは、GitHub から戻る先と画面を同じオリジンにする
    monkeypatch.setenv("GITHUB_REDIRECT_URL", "http://192.168.11.14:3000/api/auth/github/callback")
    assert Settings().app_origin == "http://192.168.11.14:3000"
