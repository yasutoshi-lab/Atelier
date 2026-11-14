"""bench/results/*/result.json から doc/benchmarks.md を作り直す。

使い方: report.py [--check]
``--check`` を付けると書き込まず、doc/benchmarks.md が最新かどうかだけを確かめる（古ければ終了コード 1）。
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "bench"))
sys.path.insert(0, str(ROOT / "scripts"))

from plan import set_label, te_label  # noqa: E402

RESULTS = ROOT / "bench/results"
DOC = ROOT / "doc/benchmarks.md"


def ram_desc(hw: dict) -> str:
    """例: DDR5-4800・64 GiB（2 枚、OS から 62.5 GiB）。DMI が無い古い記録は OS から見える容量だけ。"""
    seen = f"{hw['ram_bytes'] / 1024**3:.1f} GiB"
    r = hw.get("ram") or {}
    if not r.get("installed_bytes"):
        return seen
    return f"{r.get('type')}-{r.get('speed_mts')}・{r['installed_bytes'] / 1024**3:.0f} GiB（{r.get('modules')} 枚、OS から {seen}）"


def used_gpu(hw: dict) -> dict:
    """計測に使った GPU。複数あれば used の付いたもの、古い記録（used なし）は先頭。"""
    gs = hw.get("gpus") or []
    return next((g for g in gs if g.get("used")), gs[0] if gs else {})


def gpu_short(gpu: dict) -> str:
    """表に出す GPU 名（NVIDIA・GeForce・Workstation Edition を省く）。"""
    name = gpu.get("name") or "—"
    for w in ("NVIDIA ", "GeForce ", " Workstation Edition"):
        name = name.replace(w, "")
    return name


def gpu_note(hw: dict) -> str:
    n = len(hw.get("gpus") or [])
    return f"（{n} 枚のうち 1 枚を使用）" if n > 1 else ""


def fmt(v, suffix: str = "") -> str:
    return "—" if v is None else f"{v:,}{suffix}" if isinstance(v, int) else f"{v}{suffix}"


def load() -> list[tuple[Path, dict, dict]]:
    out = []
    for f in sorted(RESULTS.glob("*/result.json")):
        res = json.loads(f.read_text())
        env = json.loads((f.parent / "env.json").read_text())
        out.append((f.parent, res, env))
    # 端末名、日付の順
    out.sort(key=lambda x: (x[1]["name"], x[1]["date"]))
    return out


def terminal_rows(items: list[tuple[Path, dict, dict]]) -> list[str]:
    lines = ["| 端末 | 日付 | GPU | CPU | RAM | ドライバ | 詳細 |", "|---|---|---|---|---|---|---|"]
    for d, res, env in items:
        hw, sysinfo = env["hardware"], env["system"]
        gpu = used_gpu(hw)
        rel = d.relative_to(ROOT)
        lines.append(
            f"| {res['name']} | {res['date']} | {gpu_short(gpu)} {round(gpu.get('vram_mib', 0) / 1024)} GiB{gpu_note(hw)} | "
            f"{hw['cpu']} | {ram_desc(hw)} | {sysinfo['nvidia_driver']['version']} | "
            f"[summary](../{rel}/summary.md)" + (f"・[所見](../{rel}/notes.md)" if (d / "notes.md").exists() else "") + " |")
    return lines


def conditions(items: list[tuple[Path, dict, dict]]) -> dict[str, dict]:
    conds: dict[str, dict] = {}
    for _, res, _ in items:
        for k, c in res["conditions"].items():
            conds.setdefault(k, c)
    return conds


def cells(a: dict, run: dict, key: str, is_ref: bool) -> str:
    psnr = "基準" if is_ref else (fmt(a["psnr"], " dB") if a["psnr"] is not None else ("同一" if a["quality_pairs"] else "—"))
    ssim = "基準" if is_ref else fmt(a["ssim"])
    return (f"{fmt(a['sec_mean'], ' 秒')} | {fmt(a['step_sec_mean'], ' 秒')} | {fmt(a['images_per_min'])} | "
            f"{fmt(run['first_latency_sec'], ' 秒') if key == 't2i' else '—'} | "
            f"{fmt(a['vram_peak_smi_mib'])} MiB | {fmt(a['ram_peak_mib'])} MiB | {psnr} | {ssim} | {a['failed']}/{a['n']} |")


def render_v2(items: list[tuple[Path, dict, dict]]) -> list[str]:
    """schema 2（#106）: --mode の予算で選んだ DiT × TE。行ごとに、入っていた集合を出す。"""
    lines = ["## 端末", "", *terminal_rows(items), "", "## 基準の組", "",
             "①②の固定する側（setup.sh がそのモードで選ぶ組）。予算は計測のジョブのメモリ上限を総容量の代わりにして決める。", "",
             "| 端末 | モード | 予算 | 基準の組 |", "|---|---|---|---|"]
    for _, res, _ in items:
        seen = set()
        for st in res["sets"].values():
            if st["kind"] == "same" or st["mode"] in seen:
                continue
            seen.add(st["mode"])
            an = st.get("anchor")
            base = f"DiT {an['dit']} × TE {te_label(an['te'])}・{an['offload']}" if an else f"測らない（{st.get('error')}）"
            lines.append(f"| {res['name']} | {st['mode']} | {st['budget']['describe']} | {base} |")
    for key, c in conditions(items).items():
        lines += ["", f"## {c['label']}（{c['steps']} ステップ・CFG {c['cfg']:g}）", "",
                  "集合: ① は TE を基準の組に固定して DiT を替えたもの、② は DiT を固定して TE を替えたもの（モードごと）、"
                  "③ は DiT と TE が同じ量子化の組。PSNR・SSIM は、端末ごとに推定の画質が最も高い組（「基準」。BF16 × BF16 が測れればそれ）"
                  "と比べた値で、端末をまたいでは比べない。", "",
                  "| 端末 | 集合 | DiT | TE | オフロード | 1 枚（平均） | 1 ステップ | 枚/分 | 初回レイテンシ | VRAM ピーク | RAM ピーク | PSNR | SSIM | 失敗 |",
                  "|---|---|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|"]
        for _, res, _ in items:
            ref = res.get("reference") or {}
            for run in res["runs"]:
                a = run["scores"].get(key)
                if a is None:
                    continue
                is_ref = (run["quant"], run["te_quant"], run["offload"]) == (ref.get("quant"), ref.get("te_quant"), ref.get("offload"))
                sets = "・".join(set_label(k) for k in run.get("sets", []))
                lines.append(f"| {res['name']} | {sets} | {run['quant']} | {te_label(run['te_quant'])} | {run['offload']} | "
                             + cells(a, run, key, is_ref))
    return lines


def render_v1(items: list[tuple[Path, dict, dict]]) -> list[str]:
    """schema 1: DiT の量子化 × オフロード方式の総当たり（TE はベースモデルの BF16、GGUF は旧配布元）。"""
    lines = ["## 旧仕様の結果（schema 1）", "",
             "#106 より前の仕様で測った結果。TE はベースモデルの BF16 に固定し、端末に収まる DiT の量子化 × オフロード方式を総当たりで測った。"
             "GGUF は旧配布元（`abenzerps/Qwen-Image-2.1-Turbo-Quantized`）のもので、完全精度は公式の Qwen/Qwen-Image-2.1-Turbo の DiT。"
             "上の表とは直接比べない。", "", "### 端末", "", *terminal_rows(items)]
    for key, c in conditions(items).items():
        lines += ["", f"### {c['label']}（{c['steps']} ステップ・CFG {c['cfg']:g}）", "",
                  "PSNR・SSIM は、端末ごとに最も精度の高い組み合わせ（「基準」）と比べた値。完全精度（公式の Qwen/Qwen-Image-2.1-Turbo の BF16）を"
                  "測れた端末ではそれが基準で、測れなかった端末（Q8_0 で VRAM 不足があった、など）では Q8_0 が基準。端末をまたいでは比べない。", "",
                  "| 端末 | 量子化 | オフロード | 1 枚（平均） | 1 ステップ | 枚/分 | 初回レイテンシ | VRAM ピーク | RAM ピーク | PSNR | SSIM | 失敗 |",
                  "|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|"]
        for _, res, _ in items:
            ref = res.get("reference") or {}
            for run in res["runs"]:
                a = run["scores"].get(key)
                if a is None:
                    continue
                is_ref = run["quant"] == ref.get("quant") and run["offload"] == ref.get("offload")
                q = "BF16（公式）" if run.get("source") == "official" else run["quant"]
                lines.append(f"| {res['name']} | {q} | {run['offload']} | " + cells(a, run, key, is_ref))
    return lines


def render(items: list[tuple[Path, dict, dict]]) -> str:
    v2 = [x for x in items if x[1].get("schema", 1) >= 2]
    v1 = [x for x in items if x[1].get("schema", 1) < 2]
    lines = [
        "# 端末ごとの生成速度",
        "",
        "<!-- bench/report.py が bench/results/ から生成する。手で書き換えない -->",
        "",
        "`bench/run.sh` で測った結果の一覧。端末ごとに、setup.sh の `--mode`（accuracy・balance）の予算で選ぶ DiT × TE の組み合わせを測っている。",
        "測り方・条件・指標の定義は [bench/README.md](../bench/README.md) を参照。新しい端末で測る手順は",
        "[新しい端末でベンチマークを測る](benchmark-guide.md) にある。測ったら `bench/report.py` でこの文書を作り直す。",
        "",
    ]
    lines += render_v2(v2) if v2 else ["今の仕様（#106）で測った結果はまだ無い。", ""]
    if v1:
        lines += ["", *render_v1(v1)]
    lines += [
        "",
        "## 過去の記録",
        "",
        "`bench/` を作る前に、別の手順で測った記録。条件が違うので、上の表とは直接比べない。",
        "",
        "- [量子化×オフロードの比較（参考画像あり・UC 版・50 ステップ、RTX 4090 Laptop、2026-11-05）](../bench/archive/quant-bench-20261105/)"
        " — [仕組み](how-it-works.md#参考画像から生成する場合12) に考察",
        "- [UC 版と Turbo 版の比較（Q8_0・te-layer、RTX 4090 Laptop、2026-11-05）](../bench/archive/turbo-compare-20261105/)"
        " — [UC 版と Turbo 版の比較](turbo-compare.md) に考察",
        "- [RTX 3060・Q8_0・full-layer の text-to-image（2026-11-09）](../bench/archive/bench-rtx3060-20261109/)"
        " — 1 枚 26.2 秒（8 枚）",
        "",
    ]
    return "\n".join(lines)


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--check", action="store_true")
    a = p.parse_args()
    text = render(load())
    if a.check:
        if not DOC.exists() or DOC.read_text() != text:
            print(f"{DOC.relative_to(ROOT)} が古いです。bench/report.py を実行してください", file=sys.stderr)
            sys.exit(1)
        return
    DOC.write_text(text)
    print(f"wrote {DOC.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
