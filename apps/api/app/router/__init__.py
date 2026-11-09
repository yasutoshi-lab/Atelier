"""HTTP の口。

足し方: `app/router/<名前>.py` に `router = APIRouter(prefix="/api/...", tags=[...])` を置くだけ。
`include_routers` がこのパッケージのモジュールを名前順に読み、`router` があれば登録する。
main.py にも一覧にも手を入れないので、Phase ごとの変更が衝突しない。

- 認証の要る口は `app.core.deps` の CurrentUser / AdminUser を引数に取る
  （認証なしで触れるのは /api/auth/* と /api/health だけ。設計 10 節）
- `_` で始まるモジュール（`_common.py` など）は読まない。部品の置き場所に使う
"""

import importlib
import pkgutil

from fastapi import APIRouter, FastAPI


def iter_routers() -> list[APIRouter]:
    routers = []
    for info in sorted(pkgutil.iter_modules(__path__), key=lambda m: m.name):
        if info.name.startswith("_"):
            continue
        module = importlib.import_module(f"{__name__}.{info.name}")
        router = getattr(module, "router", None)
        if isinstance(router, APIRouter):
            routers.append(router)
    return routers


def include_routers(app: FastAPI) -> None:
    for router in iter_routers():
        app.include_router(router)
