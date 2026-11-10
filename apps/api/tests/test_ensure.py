"""起動方法ごとの DB を用意する app.db.ensure（#59）。"""

import psycopg
import pytest
from sqlalchemy.engine import make_url

from app.db.ensure import ensure_database, legacy_database_in_use

from .conftest import _base_test_url, drop_database


def _conninfo(url: str) -> str:
    return make_url(url).set(drivername="postgresql").render_as_string(hide_password=False)


def _url(suffix: str, worker_id: str) -> str:
    base = make_url(_base_test_url())
    name = f"{base.database}_{suffix}_{worker_id}"
    return base.set(database=name).render_as_string(hide_password=False)


@pytest.fixture
def fresh_url(worker_id: str):
    url = _url("ensure", worker_id)
    drop_database(url)
    yield url
    drop_database(url)


def test_creates_once(fresh_url: str) -> None:
    assert ensure_database(fresh_url) is True
    assert ensure_database(fresh_url) is False
    with psycopg.connect(_conninfo(fresh_url)) as conn:
        owner = conn.execute(
            "SELECT pg_get_userbyid(datdba) FROM pg_database WHERE datname = current_database()"
        ).fetchone()
    assert owner == (make_url(fresh_url).username,)


def test_missing_name_is_rejected() -> None:
    with pytest.raises(ValueError):
        ensure_database("postgresql+psycopg://atelier:atelier@127.0.0.1:5432")


@pytest.fixture
def legacy_url(worker_id: str):
    url = _url("legacy", worker_id)
    drop_database(url)
    yield url
    drop_database(url)


def test_legacy_database_in_use(fresh_url: str, legacy_url: str) -> None:
    legacy = make_url(legacy_url).database
    # 以前の DB が無い
    assert legacy_database_in_use(fresh_url, legacy) is False

    ensure_database(legacy_url)
    conninfo = _conninfo(legacy_url)
    # DB はあるが表が無い
    assert legacy_database_in_use(fresh_url, legacy) is False
    with psycopg.connect(conninfo, autocommit=True) as conn:
        conn.execute("CREATE TABLE users (id int)")
    # 表はあるが利用者がいない
    assert legacy_database_in_use(fresh_url, legacy) is False
    with psycopg.connect(conninfo, autocommit=True) as conn:
        conn.execute("INSERT INTO users VALUES (1)")
    assert legacy_database_in_use(fresh_url, legacy) is True
    # 自分自身が以前の名前なら案内しない
    assert legacy_database_in_use(legacy_url, legacy) is False
