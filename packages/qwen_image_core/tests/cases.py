"""golden の照合に使う、固定の入力とその出力の集め方。

``make_golden.py``（移す前の ``scripts/`` の関数）と ``test_golden.py``（``qwen_image_core``）の両方から、
同じ ``compute`` を呼んで結果を比べる。関数は ``ns`` の属性として受け取る。

結果は JSON にできる値だけにする（画像はバイト列そのものではなく SHA-256 で残す）。
"""

from __future__ import annotations

import hashlib
import io
import random
from pathlib import Path
from types import SimpleNamespace

from PIL import Image, ImageDraw

REPO_ROOT = Path(__file__).resolve().parents[3]
APPLE = REPO_ROOT / "bench" / "assets" / "ref_apple.jpg"
EXIF_ORIENTATION = 0x0112

CONSTANT_NAMES = (
    "MAX_REF_IMAGES",
    "AUTO_AREA",
    "AUTO_SIZE",
    "DEFAULT_SIZE",
    "PASSTHROUGH_FORMATS",
    "CONVERT_JPEG_QUALITY",
    "EXIF_ORIENTATION",
    "SEED_MAX",
    "JAPANESE_CHARS",
    "METHODS",
    "MARK_COLOR",
    "MARK_SUFFIX",
    "MARK_WORDS",
    "MAX_EDIT_AREA",
    "SAME_TOLERANCE",
)

SIZES_WH = [
    (1, 1),
    (32, 32),
    (1024, 1024),
    (4032, 3024),
    (3024, 4032),
    (1920, 1080),
    (1179, 2556),
    (1254, 1254),
    (1255, 1255),
    (1500, 1048),
    (4096, 16),
    (16, 4096),
    (100000, 1),
    (1, 100000),
]

SIZE_STRINGS = [
    "1024x1024",
    "1024X768",
    "32x32",
    " 1024x1024",
    "1024 x 1024",
    "0x32",
    "-32x32",
    "64x-64",
    "33x32",
    "32x33",
    "abc",
    "1024",
    "1024x1024x1",
    "",
    "auto",
    "AUTO",
    "Auto",
]

INSTRUCTIONS = [
    "Change the color of the circled mug to red.",
    "Change the color of the mug to red.",
    "Remove the object inside the red CIRCLE.",
    "",
    "   ",
    "  padded circle instruction  ",
    "マグカップを赤にする",
    "Make it a watercolor painting\n",
]

JAPANESE_TEXTS = [
    "",
    "hello",
    "A ceramic teapot, 4k",
    "こんにちは",
    "カタカナ",
    "漢字",
    "ｶﾀｶﾅ",
    "mix 日本",
    "、。",
    "Ｆｕｌｌ",
    "ー",
    "㐀",
    "한국어",
]


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def img_digest(im: Image.Image) -> dict:
    """画像の画素の SHA-256 とモード・大きさ。"""
    return {"mode": im.mode, "size": list(im.size), "pixels": sha(im.tobytes()), "bbox": im.getbbox()}


def gradient(mode: str, size: tuple[int, int]) -> Image.Image:
    """乱数を使わない、決まった模様の画像。"""
    w, h = size
    im = Image.new("RGBA", size)
    im.putdata([((x * 7) % 256, (y * 11) % 256, ((x + y) * 5) % 256, (x * 255) // max(1, w - 1)) for y in range(h) for x in range(w)])
    if mode == "RGBA":
        return im
    return im.convert(mode)


def encode(im: Image.Image, fmt: str, **kw) -> bytes:
    buf = io.BytesIO()
    im.save(buf, format=fmt, **kw)
    return buf.getvalue()


def exif_with(orientation: int) -> Image.Exif:
    exif = Image.Exif()
    exif[EXIF_ORIENTATION] = orientation
    return exif


def sample_files(tmp: Path) -> dict[str, Path]:
    """照合に使う画像ファイルを ``tmp`` に作る。キーは名前。"""
    files: dict[str, bytes] = {}
    files["apple.jpg"] = APPLE.read_bytes()
    rgb = gradient("RGB", (64, 32))
    files["plain.jpg"] = encode(rgb, "JPEG", quality=90)
    for o in (3, 6, 8):
        files[f"exif{o}.jpg"] = encode(rgb, "JPEG", quality=90, exif=exif_with(o))
    files["exif1.jpg"] = encode(rgb, "JPEG", quality=90, exif=exif_with(1))
    files["rgba.png"] = encode(gradient("RGBA", (40, 30)), "PNG")
    files["rgba_exif6.png"] = encode(gradient("RGBA", (40, 30)), "PNG", exif=exif_with(6))
    files["rgb.png"] = encode(gradient("RGB", (40, 30)), "PNG")
    files["la.png"] = encode(gradient("LA", (20, 10)), "PNG")
    files["rgb.webp"] = encode(gradient("RGB", (48, 48)), "WEBP", lossless=True)
    files["rgba.webp"] = encode(gradient("RGBA", (48, 24)), "WEBP", lossless=True)
    files["rgb.bmp"] = encode(gradient("RGB", (16, 16)), "BMP")
    pal = gradient("RGB", (16, 16)).convert("P")
    files["opaque.gif"] = encode(pal, "GIF")
    files["transparent.gif"] = encode(pal, "GIF", transparency=0)
    files["wide.png"] = encode(gradient("RGB", (4096, 16)), "PNG")
    files["tall.png"] = encode(gradient("RGB", (16, 4096)), "PNG")
    try:
        import pillow_heif
    except ImportError:  # HEIC が作れない環境では照合しない
        pillow_heif = None
    if pillow_heif is not None:
        pillow_heif.register_heif_opener()
        files["photo.heic"] = encode(gradient("RGB", (64, 48)), "HEIF")
        files["photo_exif6.heic"] = encode(gradient("RGB", (64, 48)), "HEIF", exif=exif_with(6).tobytes())
    files["broken.png"] = b"not an image"
    paths = {}
    for name, data in files.items():
        path = tmp / name
        path.write_bytes(data)
        paths[name] = path
    return paths


def stroke_layers(size: tuple[int, int]) -> list[Image.Image]:
    """エディタで描いた線に見立てた透過レイヤー（数本の線）。"""
    w, h = size
    a = Image.new("RGBA", size, (0, 0, 0, 0))
    d = ImageDraw.Draw(a)
    d.line([(w * 0.2, h * 0.2), (w * 0.8, h * 0.3)], fill=(255, 0, 0, 255), width=6)
    d.ellipse([w * 0.3, h * 0.4, w * 0.7, h * 0.8], outline=(255, 0, 0, 255), width=4)
    b = Image.new("RGBA", size, (0, 0, 0, 0))
    ImageDraw.Draw(b).line([(0, h - 1), (w - 1, 0)], fill=(255, 0, 0, 40), width=3)  # 薄い線（α>0 は描いた扱い）
    return [a, b]


def compute(ns: SimpleNamespace, tmp: Path) -> dict:
    """``ns`` の関数で、固定の入力に対する出力を集める。"""
    out: dict = {}
    out["constants"] = {
        name: (sorted(v) if isinstance(v, (set, frozenset)) else v.pattern if hasattr(v, "pattern") else v)
        for name in CONSTANT_NAMES
        for v in [getattr(ns, name)]
    }

    # 参考画像の読み込みと正規化
    paths = sample_files(tmp)
    norm = {}
    loaded = {}
    for name, path in paths.items():
        data = path.read_bytes()
        try:
            with Image.open(io.BytesIO(data)) as im:
                res, suffix, converted = ns.normalize_image(im, data)
        except Exception as e:  # noqa: BLE001
            norm[name] = {"error": type(e).__name__}
        else:
            with Image.open(io.BytesIO(res)) as im2:
                decoded = {"format": im2.format, "mode": im2.mode, "size": list(im2.size)}
            norm[name] = {
                "input_sha256": sha(data),
                "sha256": sha(res),
                "same_as_input": res == data,
                "suffix": suffix,
                "converted": converted,
                "decoded": decoded,
            }
        try:
            (ref,) = ns.load_ref_images([path])
        except ValueError as e:
            loaded[name] = {"error": str(e).replace(str(tmp), "<tmp>")}
        else:
            loaded[name] = {
                "path": ref.path.name,
                "sha256": ref.sha256,
                "data_sha256": sha(ref.data),
                "width": ref.width,
                "height": ref.height,
                "suffix": ref.suffix,
                "converted": ref.converted,
                "ext": ref.ext,
                "mime": ref.mime,
                "record": ref.record(),
                "record_saved": ref.record("refs/x.jpg"),
            }
    out["normalize_image"] = norm
    out["load_ref_images"] = loaded

    errors = {}
    for label, arg in {
        "too_many": [paths["plain.jpg"]] * 5,
        "missing": [tmp / "missing.png"],
        "empty": [],
    }.items():
        try:
            errors[label] = [r.path.name for r in ns.load_ref_images(arg)]
        except ValueError as e:
            errors[label] = {"error": str(e).replace(str(tmp), "<tmp>")}
    out["load_ref_images_errors"] = errors

    # RefImage の mime・ext（拡張子だけで決まる）
    out["refimage_mime"] = {
        f"{p}|{s}": [r.ext, r.mime]
        for p in ("a.png", "a.JPG", "a.jpeg", "a.webp", "a.heic", "a.bin", "noext")
        for s in ("", ".jpg", ".PNG")
        for r in [ns.RefImage(Path(p), b"", "", 1, 1, s)]
    }

    # サイズ
    refs = {f"{w}x{h}": ns.RefImage(Path("r.png"), b"", "", w, h) for w, h in SIZES_WH}
    out["auto_size"] = {k: ns.auto_size([r]) for k, r in refs.items()}
    out["auto_size"]["empty"] = ns.auto_size([])
    out["auto_size"]["last_wins"] = ns.auto_size([refs["4096x16"], refs["1920x1080"]])
    out["resolve_size"] = {
        s: {"none": ns.resolve_size(s, []), "1920x1080": ns.resolve_size(s, [refs["1920x1080"]])}
        for s in SIZE_STRINGS
    }

    def parse(s):
        try:
            return list(ns.parse_size(s))
        except ValueError as e:
            return {"error": str(e)}

    out["parse_size"] = {s: parse(s) for s in SIZE_STRINGS}
    out["edit_size"] = {f"{w}x{h}": ns.edit_size(w, h) for w, h in SIZES_WH}

    # 印のストローク
    size = (96, 64)
    a, b = stroke_layers(size)
    big = stroke_layers((192, 128))
    out["strokes_alpha"] = {
        name: img_digest(ns.strokes_alpha(layers, size))
        for name, layers in {
            "two": [a, b],
            "one": [a],
            "faint": [b],
            "with_none": [None, a, None],
            "empty": [],
            "none": None,
            "resized": big,
            "rgb_layer": [a.convert("RGB")],
        }.items()
    }

    # プロンプト
    def build(m, i):
        try:
            return ns.build_prompt(m, i)
        except ValueError as e:
            return {"error": str(e)}

    out["build_prompt"] = {f"{m}|{i}": build(m, i) for m in ("whole", "mark", "mask") for i in INSTRUCTIONS}
    out["mark_hint"] = {f"{m}|{i}": ns.mark_hint(m, i) for m in ("whole", "mark", "mask") for i in INSTRUCTIONS}

    # 同じ画像か
    base = gradient("RGB", (24, 16))
    (tmp / "same.png").write_bytes(encode(base, "PNG"))
    for d in (2, 3):
        shifted = base.point(lambda v, d=d: min(255, v + d))
        (tmp / f"diff{d}.png").write_bytes(encode(shifted, "PNG"))
    (tmp / "other_size.png").write_bytes(encode(gradient("RGB", (16, 24)), "PNG"))
    out["same_pixels"] = {
        name: ns.same_pixels(base, tmp / name)
        for name in ("same.png", "diff2.png", "diff3.png", "other_size.png", "missing.png", "broken.png")
    }
    out["same_pixels"]["rgba_source"] = ns.same_pixels(base.convert("RGBA"), tmp / "same.png")
    out["same_pixels"]["str_path"] = ns.same_pixels(base, str(tmp / "same.png"))

    # シード
    random.seed(20261109)
    out["pick_seed"] = {
        "fixed": [ns.pick_seed(42, i) for i in range(3)],
        "zero": ns.pick_seed(0, 0),
        "max": ns.pick_seed(ns.SEED_MAX, 1),
        "random": [ns.pick_seed(None, i) for i in range(5)],
    }

    out["has_japanese"] = {t: ns.has_japanese(t) for t in JAPANESE_TEXTS}

    # scripts 側に残す prepare_edit・to_refs（内部で上の関数を使う）
    if hasattr(ns, "prepare_edit"):
        src = gradient("RGB", size)
        res = {}
        for label, args in {
            "whole": ([a, b], "whole", "Make it night"),
            "whole_no_layers": ([], "whole", " Make it night "),
            "mark": ([a, b], "mark", "Change the circled mug to red."),
            "mark_resized": (big, "mark", "Change the circled mug to red."),
            "mark_rgba_source": ([a], "mark", "x"),
            "mark_empty": ([], "mark", "x"),
            "empty_instruction": ([a], "mark", "  "),
            "unknown": ([a], "mask", "x"),
        }.items():
            layers, method, instruction = args
            source = src.convert("RGBA") if label == "mark_rgba_source" else src
            try:
                inp = ns.prepare_edit(source, layers, None, method, instruction)
            except ValueError as e:
                res[label] = {"error": str(e)}
                continue
            rs = ns.to_refs(inp)
            res[label] = {
                "images": [sha(x) for x in inp.images],
                "names": inp.names,
                "prompt": inp.prompt,
                "size": inp.size,
                "refs": [[r.path.name, r.sha256, r.width, r.height, r.suffix, r.converted, r.mime] for r in rs],
            }
        out["prepare_edit"] = res
    return out


def namespace(*modules) -> SimpleNamespace:
    """モジュールの公開名を 1 つの名前空間にまとめる（後のモジュールが優先）。"""
    ns = SimpleNamespace()
    for m in modules:
        for k in dir(m):
            if not k.startswith("__"):
                setattr(ns, k, getattr(m, k))
    return ns
