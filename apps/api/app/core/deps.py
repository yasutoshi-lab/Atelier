"""ルートで使う依存の型（Annotated）。ルートはここから import する。

    from app.core.deps import AdminUser, AppSettings, CurrentSession, CurrentUser, DbSession

    @router.get("/things")
    async def list_things(user: CurrentUser, db: DbSession) -> ...: ...

- DbSession: 1 リクエスト 1 トランザクションの AsyncSession（app.db.session.get_db）
- AppSettings: create_app(settings) に渡した設定
- CurrentSession: 有効なセッション（app.core.security.get_current_session）。無ければ 401
- CurrentUser: ログイン中の利用者。無ければ 401
- AdminUser: 管理者。ログインしていなければ 401、管理者でなければ 403

DbSession は CurrentUser と同じ AsyncSession（同じリクエストでは 1 つ）になる。
"""

from typing import Annotated

from fastapi import Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import Settings, get_app_settings
from app.core.security import get_current_session, get_current_user, require_admin
from app.db.models import User, UserSession
from app.db.session import get_db

DbSession = Annotated[AsyncSession, Depends(get_db, scope="function")]
AppSettings = Annotated[Settings, Depends(get_app_settings)]
CurrentSession = Annotated[UserSession, Depends(get_current_session)]
CurrentUser = Annotated[User, Depends(get_current_user)]
AdminUser = Annotated[User, Depends(require_admin)]
