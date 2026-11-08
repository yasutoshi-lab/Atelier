"""検証結果を並べた画像を作る（左端に参考画像、ラベル付き）。"""
import sys
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont
D = Path(__file__).resolve().parent
R = D.parents[1] / "outputs/prompt-ref-test"
A, B = R / "refA/001_seed11.png", R / "refB/001_seed12.png"
H = 512
try:
    F = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", 22)
except OSError:
    F = ImageFont.load_default()
def row(items):
    ims = []
    for label, p in items:
        im = Image.open(p).convert("RGB"); im = im.resize((int(im.width * H / im.height), H))
        d = ImageDraw.Draw(im); d.rectangle([0, 0, im.width, 30], fill=(0, 0, 0)); d.text((6, 3), label, fill="white", font=F)
        ims.append(im)
    out = Image.new("RGB", (sum(i.width for i in ims) + 6 * (len(ims) - 1), H), "white"); x = 0
    for i in ims: out.paste(i, (x, 0)); x += i.width + 6
    return out
def save(name, rows):
    rs = [row(r) for r in rows]; W = max(r.width for r in rs)
    out = Image.new("RGB", (W, H * len(rs) + 6 * (len(rs) - 1)), "white")
    for i, r in enumerate(rs): out.paste(r, (0, i * (H + 6)))
    out.save(D / name, quality=85)
p = lambda n: D / f"{n}.png"
save("sheet_t2i.jpg", [[(f"{k} seed{s}", p(f"t2i_{k}_s{s}")) for k in ("apple", "cafe") for s in (1, 2)]])
save("sheet_ref1.jpg", [[("ref A", A)] + [(f"{k} seed{s}", p(f"ref1_{k}_s{s}")) for k in ("snow", "sweater") for s in (1, 2)]])
for o, (r1, r2) in (("AB", (A, B)), ("BA", (B, A))):
    save(f"sheet_ref2_{o}.jpg", [[("image1", r1), ("image2", r2)] + [(f"{k} seed{s}", p(f"ref2_{o}_{k}_s{s}")) for k in ("tag", "ordinal") for s in (1, 2)]])
save("sheet_stress.jpg", [[("ref A", A), ("ref B", B), ("ref C", p("t2i_cafe_s1")), ("2 refs CFG4", p("stress_ref2_cfg4")), ("3 refs CFG1", p("stress_ref3_cfg1"))]])
