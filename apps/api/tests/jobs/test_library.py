"""ライブラリ（Phase 4）: 検索（日本語・英語の部分一致）・絞り込み・カーソル・お気に入り・
削除・権限。画像の行は DB に直接作る（ファイルは要らない口だけを試す）。"""

import uuid
from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import text

from app.db.enums import ImageKind
from app.db.models import Description, Image, User

T0 = datetime(2026, 11, 1, 3, 0, tzinfo=UTC)


@pytest.fixture
def add_image(db):
    async def _add(owner: User, **fields) -> Image:
        n = uuid.uuid4()
        img = Image(
            user_id=owner.id,
            kind=fields.pop("kind", ImageKind.GENERATED),
            path=f"images/x/{n}.png",
            thumb_path=None,
            sha256=n.hex * 2,
            width=8,
            height=8,
            format="png",
            bytes=1,
            **fields,
        )
        db.add(img)
        await db.commit()
        return img

    return _add


@pytest.fixture
async def gallery(user, other, add_image) -> dict[str, Image]:
    g = {
        "cat": await add_image(
            user,
            prompt="A Cute Cat on a sofa",
            prompt_ja="ソファの上のかわいい猫",
            size="1024x1024",
            created_at=T0,
        ),
        "dog": await add_image(
            user,
            prompt="a dog running",
            prompt_ja="走る犬",
            size="768x1344",
            created_at=T0 + timedelta(days=1),
            favorite=True,
        ),
        "edit": await add_image(
            user,
            kind=ImageKind.EDITED,
            prompt="Make the circled cat black. Remove the red circle.",
            prompt_ja="囲んだ猫を黒に",
            size="1024x1024",
            edit_method="mark",
            created_at=T0 + timedelta(days=2),
        ),
        "up": await add_image(user, kind=ImageKind.UPLOADED, created_at=T0 + timedelta(days=3)),
        "mark": await add_image(user, kind=ImageKind.MARK, created_at=T0 + timedelta(days=3)),
        "pct": await add_image(
            user, prompt="100% cotton_shirt", size="1024x1024", created_at=T0 + timedelta(days=4)
        ),
        "others": await add_image(
            other, prompt="A cat of someone else", prompt_ja="他人の猫", created_at=T0
        ),
    }
    return g


async def ids(client, **params) -> list[str]:
    res = await client.get("/api/images", params=params)
    assert res.status_code == 200, res.text
    return [i["id"] for i in res.json()["items"]]


def names(gallery, *keys) -> list[str]:
    return [str(gallery[k].id) for k in keys]


async def test_default_list_is_generated_and_edited_newest_first(client, gallery) -> None:
    assert await ids(client) == names(gallery, "pct", "edit", "dog", "cat")
    res = await client.get("/api/images")
    item = res.json()["items"][0]
    assert item["thumb_url"] == f"/api/images/{gallery['pct'].id}/thumb"
    assert "file_url" not in item
    assert item["description_count"] == 0 and item["description_excerpt"] is None

    assert await ids(client, kind="uploaded") == names(gallery, "up")
    assert await ids(client, kind="edited,uploaded") == names(gallery, "up", "edit")
    res = await client.get("/api/images", params={"kind": "mark"})
    assert res.status_code == 422 and res.json()["error"]["kind"] == "invalid"


@pytest.mark.parametrize(
    ("q", "expected"),
    [
        ("cat", ["edit", "cat"]),  # 英語・大文字小文字を区別しない
        ("CUTE", ["cat"]),
        ("猫", ["edit", "cat"]),  # 日本語の部分一致（prompt_ja）
        ("かわいい", ["cat"]),
        ("走る", ["dog"]),
        ("100%", ["pct"]),  # % と _ は文字として扱う
        ("n_s", ["pct"]),
        ("%", ["pct"]),
        ("_", ["pct"]),
        ("nothing", []),
    ],
)
async def test_search(client, gallery, q, expected) -> None:
    assert await ids(client, q=q) == names(gallery, *expected)


async def test_search_uses_trigram_index(db) -> None:
    # 索引が使える形（ILIKE の OR）になっているか、seqscan を止めて計画を見る
    await db.execute(text("SET LOCAL enable_seqscan = off"))
    plan = (
        (
            await db.execute(
                text("EXPLAIN SELECT id FROM images WHERE prompt ILIKE :p OR prompt_ja ILIKE :p"),
                {"p": "%cat%"},
            )
        )
        .scalars()
        .all()
    )
    joined = "\n".join(plan)
    assert "ix_images_prompt_trgm" in joined and "ix_images_prompt_ja_trgm" in joined


async def test_filters(client, gallery) -> None:
    assert await ids(client, favorite="true") == names(gallery, "dog")
    assert await ids(client, favorite="false") == names(gallery, "pct", "edit", "cat")
    assert await ids(client, size="1024x1024") == names(gallery, "pct", "edit", "cat")
    assert await ids(client, size="768x1344") == names(gallery, "dog")
    # 日付（UTC。to はその日を含む）
    assert await ids(client, **{"from": "2026-11-02", "to": "2026-11-03"}) == names(
        gallery, "edit", "dog"
    )
    # 日時（to は含まない）。日本時間の日付で絞る形
    assert await ids(
        client, **{"from": "2026-11-02T00:00:00+09:00", "to": "2026-11-04T00:00:00+09:00"}
    ) == names(gallery, "edit", "dog")
    assert await ids(client, q="cat", size="1024x1024", to="2026-11-01") == names(gallery, "cat")
    for bad in ({"from": "yesterday"}, {"size": "big"}, {"cursor": "!!"}, {"kind": "x"}):
        res = await client.get("/api/images", params=bad)
        assert res.status_code == 422, bad


async def test_cursor_pages_through_ties(client, user, add_image) -> None:
    # 同じ created_at の行が並んでも、(created_at, id) で取りこぼし・重複が無い
    made = [
        await add_image(user, prompt=f"p{i}", created_at=T0 + timedelta(hours=i // 3))
        for i in range(7)
    ]
    seen: list[str] = []
    cursor = None
    pages = 0
    while True:
        params = {"limit": 3, **({"cursor": cursor} if cursor else {})}
        body = (await client.get("/api/images", params=params)).json()
        seen += [i["id"] for i in body["items"]]
        pages += 1
        cursor = body["next_cursor"]
        if cursor is None:
            break
    assert pages == 3
    expected = sorted(made, key=lambda i: (i.created_at, i.id), reverse=True)
    assert seen == [str(i.id) for i in expected]


async def test_favorite_and_delete(client, gallery, db) -> None:
    cat = str(gallery["cat"].id)
    res = await client.patch(f"/api/images/{cat}", json={"favorite": True})
    assert res.status_code == 200 and res.json()["favorite"] is True
    assert await ids(client, favorite="true") == names(gallery, "dog", "cat")
    res = await client.patch(f"/api/images/{cat}", json={"favorite": False})
    assert res.json()["favorite"] is False
    res = await client.patch(f"/api/images/{cat}", json={})
    assert res.status_code == 422

    assert (await client.delete(f"/api/images/{cat}")).status_code == 204
    assert cat not in await ids(client)
    assert cat not in await ids(client, q="cat")
    assert (await client.get(f"/api/images/{cat}")).status_code == 404
    assert (await client.get(f"/api/images/{cat}/lineage")).status_code == 404
    assert (await client.patch(f"/api/images/{cat}", json={"favorite": True})).status_code == 404
    assert (await client.delete(f"/api/images/{cat}")).status_code == 404
    await db.refresh(gallery["cat"])
    assert gallery["cat"].deleted_at is not None  # 論理削除（行は残る）


async def test_other_users_images_are_404(client, gallery) -> None:
    others = str(gallery["others"].id)
    assert others not in await ids(client, q="cat")
    assert others not in await ids(client, q="他人")
    for method, path, kw in [
        ("GET", f"/api/images/{others}", {}),
        ("GET", f"/api/images/{others}/lineage", {}),
        ("GET", f"/api/images/{others}/file", {}),
        ("GET", f"/api/images/{others}/thumb", {}),
        ("PATCH", f"/api/images/{others}", {"json": {"favorite": True}}),
        ("DELETE", f"/api/images/{others}", {}),
    ]:
        res = await client.request(method, path, **kw)
        assert res.status_code == 404, (method, path)
        assert res.json()["error"]["kind"] == "not_found"


async def test_list_shows_description_summary(client, gallery, db) -> None:
    cat = gallery["cat"]
    db.add(Description(image_id=cat.id, text="古い説明", created_at=T0))
    db.add(
        Description(
            image_id=cat.id, text="新しい説明 " + "あ" * 200, created_at=T0 + timedelta(hours=1)
        )
    )
    await db.commit()
    items = {i["id"]: i for i in (await client.get("/api/images")).json()["items"]}
    item = items[str(cat.id)]
    assert item["description_count"] == 2
    assert item["description_excerpt"].startswith("新しい説明 あ")
    assert len(item["description_excerpt"]) == 120 and item["description_excerpt"].endswith("…")
    detail = (await client.get(f"/api/images/{cat.id}")).json()
    assert [d["text"][:5] for d in detail["descriptions"]] == ["新しい説明", "古い説明"]
    assert detail["descriptions"][0]["image_ids"] == [str(cat.id)]


async def test_library_requires_login(client) -> None:
    assert (await client.get("/api/images")).status_code == 401
