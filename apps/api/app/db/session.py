"""DB の接続と、1 リクエスト 1 トランザクションの依存。

engine は `app.main` の lifespan が `DATABASE_URL` から作り、`app.state.db` に置く。
テストは `app.state.db` を差し替える（tests/conftest.py）。

ルートでの使い方:
    from app.core.deps import DbSession

    @router.post("/things")
    async def create_thing(db: DbSession) -> ...:
        db.add(Thing(...))
        await db.flush()          # id や created_at が要るなら flush
        return ...                # 正常に返れば commit（応答を返す前）

- 例外が出れば rollback。ApiError を投げても rollback される
- **書いたものを残したまま エラーを返したい**とき（ログインの失敗の記録など）は、
  `await db.commit()` してから `raise ApiError(...)` する
- SSE や実行係（長く動くもの）は `get_db` を使わず、`Database.session()` で
  必要なときだけ短いトランザクションを開く
"""

from collections.abc import AsyncIterator
from dataclasses import dataclass

from fastapi import Request
from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)
from sqlalchemy.pool import Pool

from app.core.errors import ApiError


@dataclass
class Database:
    engine: AsyncEngine
    sessionmaker: async_sessionmaker[AsyncSession]

    def session(self) -> AsyncSession:
        """`async with db.session() as s, s.begin(): ...` の形で使う。"""
        return self.sessionmaker()

    async def dispose(self) -> None:
        await self.engine.dispose()


def create_database(
    url: str, *, poolclass: type[Pool] | None = None, echo: bool = False
) -> Database:
    kwargs: dict = {"echo": echo, "pool_pre_ping": True}
    if poolclass is not None:
        kwargs["poolclass"] = poolclass
    engine = create_async_engine(url, **kwargs)
    # expire_on_commit=False: commit のあとも属性を読める（async では再読み込みができない）
    maker = async_sessionmaker(engine, expire_on_commit=False, autoflush=True)
    return Database(engine=engine, sessionmaker=maker)


def get_database(request: Request) -> Database:
    db: Database | None = getattr(request.app.state, "db", None)
    if db is None:
        raise ApiError(503, "db_unavailable", "DATABASE_URL が設定されていません")
    return db


async def get_db(request: Request) -> AsyncIterator[AsyncSession]:
    """1 リクエスト 1 トランザクション。`Depends(get_db, scope="function")` で使う
    （`app.core.deps.DbSession`）。scope="function" なので commit は応答を返す前に終わる。"""
    database = get_database(request)
    async with database.sessionmaker() as session:
        try:
            yield session
        except BaseException:
            await session.rollback()
            raise
        else:
            await session.commit()
