"""``scripts/imagegen.py``・``imageedit.py`` の関数で golden（``golden/golden.json``）を作る。

qwen_image_core へ移す前の関数の出力を残し、移した後の関数が同じ出力を返すことを ``test_golden.py`` で確かめる。
画像はバイト列ではなく SHA-256 で残す。JPEG・HEIC のエンコードは Pillow・pillow-heif の版で変わるので、版も残す。

    .venv/bin/python packages/qwen_image_core/tests/make_golden.py
"""

from __future__ import annotations

import importlib
import json
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
SCRIPTS = HERE.parents[2] / "scripts"
for p in (HERE, SCRIPTS):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))

cases = importlib.import_module("cases")
imageedit = importlib.import_module("imageedit")
imagegen = importlib.import_module("imagegen")

GOLDEN = HERE / "golden" / "golden.json"


def env() -> dict:
    import PIL

    info = {"pillow": PIL.__version__}
    try:
        import pillow_heif

        info["pillow_heif"] = pillow_heif.__version__
        info["libheif"] = pillow_heif.libheif_info().get("libheif")
    except ImportError:
        info["pillow_heif"] = None
    return info


def main() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        result = cases.compute(cases.namespace(imagegen, imageedit), Path(tmp))
    GOLDEN.parent.mkdir(parents=True, exist_ok=True)
    GOLDEN.write_text(
        json.dumps({"env": env(), "result": result}, ensure_ascii=False, indent=1, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    print(f"wrote {GOLDEN}（{GOLDEN.stat().st_size} bytes）")


if __name__ == "__main__":
    main()
