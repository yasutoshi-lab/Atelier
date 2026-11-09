"""編集のジョブ（Phase 4）: 印の合成が scripts/imageedit.py の prepare_edit と同じになる・注意・
系譜・権限・やり直し。"""

import io
import sys
import uuid
from pathlib import Path

import httpx
import pytest
from PIL import Image as PILImage
from PIL import ImageDraw, ImageFilter
from qwen_image_core import MARK_SUFFIX
from sqlalchemy import select

from app.db.enums import ImageKind, JobErrorKind, JobStatus
from app.db.models import Image, Job
from app.service.edit import compose_edit, normalize_mark
from tests.mock_vllm import MockVllm

REPO = Path(__file__).resolve().parents[4]
sys.path.insert(0, str(REPO / "scripts"))
import imageedit  # noqa: E402  scripts/ の正本（prepare_edit）


def source_png(size: tuple[int, int] = (96, 64)) -> bytes:
    """画素が場所ごとに違う元画像（合成のずれが分かるように）。"""
    w, h = size
    im = PILImage.new("RGB", size)
    im.putdata([((x * 7) % 256, (y * 11) % 256, (x * y) % 256) for y in range(h) for x in range(w)])
    buf = io.BytesIO()
    im.save(buf, format="PNG")
    return buf.getvalue()


def mark_image(
    size: tuple[int, int] = (96, 64), color: tuple[int, int, int] = (255, 0, 0)
) -> PILImage.Image:
    """ストロークだけの透過画像。ブラウザのキャンバスが書き出す形（色は一様で、縁の alpha に
    中間の値がある）にする。"""
    w, h = size
    stroke = PILImage.new("L", size, 0)
    ImageDraw.Draw(stroke).ellipse(
        (w * 0.2, h * 0.2, w * 0.6, h * 0.7), outline=255, width=max(2, w // 24)
    )
    im = PILImage.new("RGBA", size, (*color, 255))
    im.putalpha(stroke.filter(ImageFilter.GaussianBlur(1)))
    return im


def to_png(im: PILImage.Image) -> bytes:
    buf = io.BytesIO()
    im.save(buf, format="PNG")
    return buf.getvalue()


def pixels(data: bytes) -> tuple[tuple[int, int], bytes]:
    with PILImage.open(io.BytesIO(data)) as im:
        return im.size, im.convert("RGB").tobytes()


async def upload(client: httpx.AsyncClient, data: bytes) -> str:
    res = await client.post(
        "/api/images/upload", files=[("images[]", ("s.png", data, "image/png"))]
    )
    assert res.status_code == 201, res.text
    return res.json()["images"][0]["id"]


async def post_edit(
    client: httpx.AsyncClient, source_id: str, *, mark: bytes | None = None, **fields
) -> httpx.Response:
    data = {
        "source_image_id": source_id,
        "method": "mark" if mark is not None else "whole",
        "instruction": "Change the color of the circled mug to red.",
        **{k: str(v) for k, v in fields.items() if v is not None},
    }
    files = [("mark", ("mark.png", mark, "image/png"))] if mark is not None else None
    return await client.post("/api/jobs/edit", data=data, files=files)


# ---------------------------------------------------------------- 合成（純粋な部分）


@pytest.mark.parametrize("mark_size", [(96, 64), (192, 128), (48, 32)])
def test_compose_matches_prepare_edit(mark_size) -> None:
    src = source_png()
    mark = mark_image(mark_size)
    instruction = "  Make the circled cup blue.  "
    expected = imageedit.prepare_edit(
        PILImage.open(io.BytesIO(src)), [mark], None, "mark", instruction
    )
    stored = normalize_mark(to_png(mark), (96, 64))
    got = compose_edit(src, stored, "mark", instruction)
    assert got.prompt == expected.prompt == f"Make the circled cup blue. {MARK_SUFFIX}"
    assert got.size == expected.size
    assert pixels(got.png) == pixels(expected.images[0])
    assert got.png == expected.images[0]


def test_compose_whole_matches_prepare_edit() -> None:
    src = source_png((100, 70))
    expected = imageedit.prepare_edit(
        PILImage.open(io.BytesIO(src)), [], None, "whole", "Make it snowy."
    )
    got = compose_edit(src, None, "whole", "Make it snowy.")
    assert (got.prompt, got.size) == (expected.prompt, expected.size) == ("Make it snowy.", "96x64")
    assert got.png == expected.images[0]


def test_mark_color_is_forced_red() -> None:
    src = source_png()
    blue = mark_image(color=(0, 0, 255))
    red = mark_image(color=(255, 0, 0))
    expected = imageedit.prepare_edit(PILImage.open(io.BytesIO(src)), [red], None, "mark", "x")
    got = compose_edit(src, normalize_mark(to_png(blue), (96, 64)), "mark", "x")
    assert pixels(got.png) == pixels(expected.images[0])


# ---------------------------------------------------------------- ジョブ


async def test_mark_edit_end_to_end(
    client, user, worker, mock_vllm: MockVllm, wait_job, db, settings
) -> None:
    src = source_png()
    source_id = await upload(client, src)
    mark = mark_image((192, 128))  # キャンバスが倍の大きさでも、元画像の大きさに直して合成する
    instruction = "Change the color of the circled mug to red."
    res = await post_edit(
        client,
        source_id,
        mark=to_png(mark),
        instruction=instruction,
        instruction_ja="囲んだマグカップを赤に",
        seed=7,
        steps=4,
        cfg_scale=1.0,
    )
    assert res.status_code == 201, res.text
    body = res.json()
    assert body["warnings"] == []
    job = body["job"]
    assert job["kind"] == "edit"
    assert job["source_image_id"] == source_id and job["mark_image_id"]
    expected = imageedit.prepare_edit(
        PILImage.open(io.BytesIO(src)), [mark], None, "mark", instruction
    )
    assert job["params"]["prompt"] == expected.prompt
    assert job["params"]["size"] == expected.size == "96x64"
    assert job["params"]["method"] == "mark" and job["params"]["instruction"] == instruction

    # 印は images（kind=mark）として data/marks/ に残る
    mark_row = await db.get(Image, uuid.UUID(job["mark_image_id"]))
    assert mark_row.kind == ImageKind.MARK and mark_row.path == f"marks/{mark_row.id}.png"
    assert str(mark_row.job_id) == job["id"]
    assert (mark_row.width, mark_row.height) == (96, 64)
    assert (settings.DATA_DIR / mark_row.path).is_file()

    done = await wait_job(job["id"], JobStatus.DONE)
    assert done.progress_done == 1

    (req,) = mock_vllm.state.paths("/v1/images/edits")
    assert req["form"]["prompt"] == expected.prompt
    assert req["form"]["size"] == expected.size
    assert req["form"]["seed"] == "7" and req["form"]["num_inference_steps"] == "4"
    assert "negative_prompt" not in req["form"]
    (sent,) = req["images"]
    blob = mock_vllm.state.blobs[sent["sha256"]]
    assert pixels(blob) == pixels(expected.images[0])
    assert blob == expected.images[0]

    # 結果: kind=edited・parent に元画像・方法と指示
    out = await db.scalar(
        select(Image).where(Image.job_id == done.id, Image.kind == ImageKind.EDITED)
    )
    assert str(out.parent_image_id) == source_id
    assert out.edit_method == "mark" and out.edit_instruction == instruction
    assert out.prompt == expected.prompt and out.prompt_ja == "囲んだマグカップを赤に"
    assert out.seed == 7 and out.size == "96x64"

    res = await client.get(f"/api/jobs/{job['id']}")
    assert [i["id"] for i in res.json()["images"]] == [str(out.id)]  # 印は結果に入れない

    res = await client.get(f"/api/images/{out.id}")
    detail = res.json()
    assert detail["edit_method"] == "mark" and detail["parent_image_id"] == source_id
    assert detail["mark_image_id"] == job["mark_image_id"]
    res = await client.get(f"/api/images/{job['mark_image_id']}/file")
    assert res.status_code == 200 and res.headers["content-type"] == "image/png"

    # 印はライブラリの一覧に出ない
    res = await client.get("/api/images", params={"kind": "generated,edited,uploaded"})
    ids = [i["id"] for i in res.json()["items"]]
    assert str(out.id) in ids and source_id in ids and job["mark_image_id"] not in ids


async def test_whole_edit_and_lineage(
    client, user, worker, mock_vllm: MockVllm, wait_job, db
) -> None:
    src = source_png()
    source_id = await upload(client, src)
    res = await post_edit(client, source_id, instruction="Make it snowy.")
    assert res.status_code == 201, res.text
    assert res.json()["job"]["mark_image_id"] is None
    assert res.json()["job"]["params"]["prompt"] == "Make it snowy."
    job = await wait_job(res.json()["job"]["id"], JobStatus.DONE)
    first = await db.scalar(select(Image).where(Image.job_id == job.id))
    (req,) = mock_vllm.state.paths("/v1/images/edits")
    blob = mock_vllm.state.blobs[req["images"][0]["sha256"]]
    assert pixels(blob) == pixels(src)

    # 結果を元画像にして続ける
    res = await post_edit(client, str(first.id), instruction="Add a cat.")
    job2 = await wait_job(res.json()["job"]["id"], JobStatus.DONE)
    second = await db.scalar(select(Image).where(Image.job_id == job2.id))
    assert second.parent_image_id == first.id

    res = await client.get(f"/api/images/{first.id}/lineage")
    assert res.status_code == 200
    lin = res.json()
    assert lin["image"]["id"] == str(first.id)
    assert lin["parent"]["id"] == source_id
    assert [c["id"] for c in lin["children"]] == [str(second.id)]
    assert "file_url" not in lin["image"] and lin["image"]["thumb_url"]

    res = await client.get(f"/api/images/{source_id}/lineage")
    assert res.json()["parent"] is None
    assert [c["id"] for c in res.json()["children"]] == [str(first.id)]

    # 子を消すと系譜から消え、親を消すと parent は null（parent_image_id は残る）
    assert (await client.delete(f"/api/images/{second.id}")).status_code == 204
    assert (await client.get(f"/api/images/{first.id}/lineage")).json()["children"] == []
    assert (await client.delete(f"/api/images/{source_id}")).status_code == 204
    lin = (await client.get(f"/api/images/{first.id}/lineage")).json()
    assert lin["parent"] is None and lin["image"]["parent_image_id"] == source_id


async def test_mark_hint_warning(client, user) -> None:
    source_id = await upload(client, source_png())
    mark = to_png(mark_image())
    res = await post_edit(client, source_id, mark=mark, instruction="Change the mug to red.")
    assert res.status_code == 201, res.text
    (w,) = res.json()["warnings"]
    assert w["kind"] == "mark_not_circled" and "circled" in w["message"]

    res = await post_edit(client, source_id, mark=mark, instruction="Make the CIRCLED mug red.")
    assert res.json()["warnings"] == []

    # whole なのに印を描いている
    res = await client.post(
        "/api/jobs/edit",
        data={"source_image_id": source_id, "method": "whole", "instruction": "Make it red."},
        files=[("mark", ("m.png", mark, "image/png"))],
    )
    assert res.status_code == 201
    assert [w["kind"] for w in res.json()["warnings"]] == ["mark_ignored"]
    assert res.json()["job"]["mark_image_id"] is None


async def test_edit_validation(client, user) -> None:
    source_id = await upload(client, source_png())
    empty = to_png(PILImage.new("RGBA", (96, 64), (255, 0, 0, 0)))

    async def err(res: httpx.Response) -> tuple[int, str, list]:
        e = res.json()["error"]
        return res.status_code, e["kind"], [f["loc"] for f in e.get("fields", [])]

    res = await post_edit(client, source_id, mark=empty)
    assert await err(res) == (422, "empty_mark", [["mark"]])
    res = await client.post(
        "/api/jobs/edit",
        data={"source_image_id": source_id, "method": "mark", "instruction": "the circled x"},
    )
    assert await err(res) == (422, "empty_mark", [["mark"]])
    res = await post_edit(client, source_id, mark=to_png(mark_image((64, 64))))
    assert await err(res) == (422, "mark_mismatch", [["mark"]])
    res = await post_edit(client, source_id, mark=b"not an image")
    assert await err(res) == (422, "invalid_image", [["mark"]])
    res = await post_edit(client, source_id, instruction="   ")
    assert await err(res) == (422, "invalid", [["instruction"]])
    res = await post_edit(client, source_id, method="lasso")
    assert await err(res) == (422, "invalid", [["method"]])
    res = await post_edit(client, str(uuid.uuid4()))
    assert res.status_code == 404 and res.json()["error"]["kind"] == "not_found"


async def test_edit_other_users_image_is_404(client, other_client, user, other, db) -> None:
    other_source = await upload(other_client, source_png())
    res = await post_edit(client, other_source)
    assert res.status_code == 404 and res.json()["error"]["kind"] == "not_found"
    res = await post_edit(client, other_source, mark=to_png(mark_image()))
    assert res.status_code == 404
    assert (await db.scalars(select(Job))).all() == []
    assert (await db.scalars(select(Image).where(Image.kind == ImageKind.MARK))).all() == []


async def test_edit_retry_keeps_source_and_mark(
    client, user, worker, mock_vllm: MockVllm, wait_job
) -> None:
    mock_vllm.state.fail = 507
    source_id = await upload(client, source_png())
    res = await post_edit(client, source_id, mark=to_png(mark_image()), seed=3)
    job = res.json()["job"]
    failed = await wait_job(job["id"], JobStatus.FAILED)
    assert failed.error_kind == JobErrorKind.VRAM

    mock_vllm.state.fail = None
    res = await client.post(f"/api/jobs/{job['id']}/retry")
    assert res.status_code == 201, res.text
    new = res.json()["job"]
    assert new["source_image_id"] == source_id and new["mark_image_id"] == job["mark_image_id"]
    await wait_job(new["id"], JobStatus.DONE)
    reqs = mock_vllm.state.paths("/v1/images/edits")
    assert reqs[0]["images"][0]["sha256"] == reqs[1]["images"][0]["sha256"]

    # 元画像を消したら、やり直しは 404
    assert (await client.delete(f"/api/images/{source_id}")).status_code == 204
    res = await client.post(f"/api/jobs/{job['id']}/retry")
    assert res.status_code == 404 and res.json()["error"]["kind"] == "not_found"
