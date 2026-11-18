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

import autoconfig  # noqa: E402
from plan import set_label, te_label  # noqa: E402
from score import text_table  # noqa: E402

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
            f"| {res['name']} | {res['date']} | {gpu_short(gpu)}"
            f"{'（メモリ共有）' if gpu.get('vram_mib') is None else f' {round(gpu['vram_mib'] / 1024)} GiB'}{gpu_note(hw)} | "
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


def model_type(res: dict) -> str:
    """結果のモデル種別（qwen・minimax）。古い結果（model なし）は既定のモデル。"""
    return autoconfig.get_model(res.get("model")).model_type


def render_v2(items: list[tuple[Path, dict, dict]], h: str = "##") -> list[str]:
    """schema 2（#106）: --mode の予算で選んだ DiT × TE。行ごとに、入っていた集合を出す。

    ``h`` は節の見出しの記号。モデル種別ごとに節を分けるときは 1 段下げる（条件の名前が同じでも、ステップ数などが違う）。
    """
    base_rows = []
    for _, res, _ in items:
        seen = set()
        for st in res["sets"].values():
            if st["kind"] in ("same", "try") or st["mode"] in seen:
                continue
            seen.add(st["mode"])
            an = st.get("anchor")
            base = f"DiT {an['dit']} × TE {te_label(an['te'])}・{an['offload']}" if an else f"測らない（{st.get('error')}）"
            base_rows.append(f"| {res['name']} | {st['mode']} | {st['budget']['describe']} | {base} |")
    lines = [f"{h} 端末", "", *terminal_rows(items)]
    # 起動しなかった組（ロードが終わらない・落ちた）。表には測れた組しか出ないので、別に挙げる（#153）
    failed = [f"| {res['name']} | {run['quant']} | {te_label(run['te_quant'])} | {run['offload']} | "
              f"{'ロードが終わらない' if run.get('state') == 'loading' else '起動中に終了'}（{run.get('load_sec')} 秒） | "
              f"{run.get('load', {}).get('ram_peak_mib', 0):,} MiB | {run.get('estimate', {}).get('ram_gib')} GiB |"
              for _, res, _ in items for run in res["runs"] if run.get("state") != "ready"]
    if failed:
        lines += ["", f"{h} 起動しなかった組", "",
                  "ロード中の RAM は計測のジョブの中の値（上限は各端末の summary にある）。見積もりは `scripts/autoconfig.py` の RAM の見積もり。", "",
                  "| 端末 | DiT | TE | オフロード | 結果 | ロード中の RAM ピーク | 見積もりの RAM |", "|---|---|---|---|---|---:|---:|", *failed]
    if base_rows:
        lines += ["", f"{h} 基準の組", "",
                  "①②の固定する側（setup.sh がそのモードで選ぶ組）。予算は計測のジョブのメモリ上限を総容量の代わりにして決める。", "",
                  "| 端末 | モード | 予算 | 基準の組 |", "|---|---|---|---|", *base_rows]
    for key, c in conditions(items).items():
        cfg = "CFG なし" if c["cfg"] is None else f"CFG {c['cfg']:g}"
        lines += ["", f"{h} {c['label']}（{c['steps']} ステップ・{cfg}）", "",
                  "集合: ① は TE を基準の組に固定して DiT を替えたもの、② は DiT を固定して TE を替えたもの（モードごと）、"
                  "③ は DiT と TE が同じ量子化の組、試しは予算によらず指定した組（予算外の試し測り）。PSNR・SSIM は、端末ごとに推定の画質が最も高い組（「基準」。BF16 × BF16 が測れればそれ）"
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


def render(items: list[tuple[Path, dict, dict]]) -> str:
    v2 = [x for x in items if x[1].get("schema", 1) >= 2]
    for path, _, _ in (x for x in items if x[1].get("schema", 1) < 2):
        print(f"旧仕様（schema 1）の結果は載せません: {path}", file=sys.stderr)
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
    qwen = [x for x in v2 if model_type(x[1]) == "qwen"]
    lines += render_v2(qwen) if qwen else ["今の仕様（#106）で測った結果はまだ無い。", ""]
    for key, t in autoconfig.MODEL_TYPES.items():
        others = [x for x in v2 if key != "qwen" and model_type(x[1]) == key]
        if not others:
            continue
        lines += ["", f"## {t.label}", "",
                  f"`bench/run.sh --model-type {key}` で測った結果。PSNR・SSIM は端末の中の基準の組と比べた値で、"
                  "上流の BF16 と比べた値は各端末の所見にある。", ""]
        if not autoconfig.get_model(t.default_model).te_tails:
            lines += render_v2(others, "###")
            continue
        # TE の残層（説明文・翻訳に使う。#153）を足したかで分ける。足していない記録は、残層を入れる前（#95）の条件
        for flag, title, note in (
            (False, "TE の残層なし", "TE の残層（`text_encoder_tail/`）を読み込まずに測った結果（#95）。説明文・翻訳は使えない状態。"),
            (True, "TE の残層あり", "すべての組に TE の残層を足して測った結果（`bench/run.sh --h3-text`、#153）。"
                                   "RAM の見積もりと実測は残層の分だけ大きい。説明文・翻訳の速さも測った。"),
        ):
            group = [x for x in others if bool(x[1].get("h3_text")) == flag]
            if not group:
                continue
            if lines[-1] != "":
                lines.append("")
            lines += [f"### {title}", "", note, ""]
            lines += render_v2(group, "####")
            tables = [t for t in (text_table(res["runs"], res["name"]) for _, res, _ in group) if t]
            if tables:
                # 見出しと表の頭は 1 回だけ（text_table は 6 行目から行。最後は空行）
                lines += ["", tables[0][0].replace("## ", "#### "), *tables[0][1:-1], *(ln for t in tables[1:] for ln in t[6:-1])]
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
