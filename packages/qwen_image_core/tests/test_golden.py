"""qwen_image_core の関数が、移す前の ``scripts/`` の関数と同じ出力を返すことを golden で確かめる。

golden は ``make_golden.py`` で移す前に作った。JPEG・HEIC のエンコード結果は Pillow・pillow-heif の版で変わるので、
版が golden と違うときは、変換した画像のハッシュだけ照合しない（形式・大きさ・変換の有無は照合する）。
"""

from __future__ import annotations

import json
from pathlib import Path

import cases
import make_golden  # scripts/ を sys.path に足す
import pytest
import qwen_image_core

HERE = Path(__file__).resolve().parent
GOLDEN = json.loads((HERE / "golden" / "golden.json").read_text(encoding="utf-8"))
SAME_ENV = GOLDEN["env"] == make_golden.env()
ENCODED_KEYS = {"sha256", "data_sha256"}


@pytest.fixture(scope="module")
def core_result(tmp_path_factory) -> dict:
    import imageedit  # scripts/ に残した prepare_edit・to_refs（中で qwen_image_core を使う）

    ns = cases.namespace(imageedit, qwen_image_core)
    return cases.compute(ns, tmp_path_factory.mktemp("core"))


def _strip_encoded(section: dict) -> dict:
    """変換した（エンコードし直した）画像のハッシュを外す。"""
    out = {}
    for name, v in section.items():
        if isinstance(v, dict) and v.get("converted"):
            v = {k: x for k, x in v.items() if k not in ENCODED_KEYS and k != "record" and k != "record_saved"}
        out[name] = v
    return out


@pytest.mark.parametrize("key", sorted(GOLDEN["result"]))
def test_matches_golden(core_result: dict, key: str) -> None:
    expected = GOLDEN["result"][key]
    actual = json.loads(json.dumps(core_result[key], ensure_ascii=False, sort_keys=True))
    if not SAME_ENV and key in ("normalize_image", "load_ref_images"):
        expected, actual = _strip_encoded(expected), _strip_encoded(actual)
    assert actual == expected


def test_no_missing_sections(core_result: dict) -> None:
    assert sorted(core_result) == sorted(GOLDEN["result"])


def test_scripts_reexport_core() -> None:
    """``from imagegen import X`` / ``imageedit.X`` が qwen_image_core の同じオブジェクトを指す。"""
    import imageedit
    import imagegen

    for name in qwen_image_core.__all__:
        mod = imageedit if hasattr(imageedit, name) and not hasattr(imagegen, name) else imagegen
        assert getattr(mod, name) is getattr(qwen_image_core, name), name
    assert imageedit.RefImage is imagegen.RefImage is qwen_image_core.RefImage
