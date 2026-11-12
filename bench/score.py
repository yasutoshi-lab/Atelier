"""measure.py の生データを集計し、result.json・summary.md・並べた画像（sheet_<条件>.jpg）を書く。

使い方: score.py --out <bench/results/端末名-日付> --raw <生データ> --name <端末名> --date <YYYYMMDD>

画質は、この端末で測った中で最も精度の高い組み合わせ（量子化の精度が高い順、同じならオフロードの少ない順）を基準に、
同じ条件・プロンプト・シードの画像との PSNR・SSIM で表す。基準の組み合わせ自身は空欄にする。
"""

from __future__ import annotations

import argparse
import json
import statistics as st
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw
from skimage.metrics import peak_signal_noise_ratio, structural_similarity

sys.path.insert(0, str(Path(__file__).resolve().parent))

from measure import CONDITIONS, SCHEMA  # noqa: E402

QUANT_ORDER = ["BF16", "Q8_0", "Q6_K", "Q5_K_M", "Q4_K_M", "IQ4_XS", "Q4_0", "IQ3_S", "IQ3_XXS", "IQ2_S", "IQ2_XS"]
OFFLOAD_ORDER = ["none", "te-layer", "full-layer"]
THUMB = 256


def qlabel(run: dict) -> str:
    """表に出す量子化の名前。公式の Turbo 版の完全精度は「BF16（公式）」。"""
    return "BF16（公式）" if run.get("source") == "official" else run["quant"]


def rank(run: dict) -> tuple[int, int]:
    return QUANT_ORDER.index(run["quant"]), OFFLOAD_ORDER.index(run["offload"])


def load(p: Path) -> np.ndarray:
    return np.asarray(Image.open(p).convert("RGB"))


def quality(a: np.ndarray, b: np.ndarray) -> tuple[float | None, float]:
    """PSNR（同一なら None ＝ 無限大）と SSIM（グレースケール）。"""
    if a.shape != b.shape:
        raise ValueError("画像のサイズが違う")
    if np.array_equal(a, b):
        return None, 1.0
    ga = np.asarray(Image.fromarray(a).convert("L"))
    gb = np.asarray(Image.fromarray(b).convert("L"))
    return float(peak_signal_noise_ratio(a, b, data_range=255)), float(structural_similarity(ga, gb, data_range=255))


def r(x: float | None, nd: int = 2) -> float | None:
    return None if x is None else round(x, nd)


def aggregate(raw: Path, run: dict, key: str, base: dict | None) -> dict | None:
    c = run["conditions"].get(key)
    if c is None:
        return None
    recs = c["records"]
    ok = [x for x in recs if x.get("ok")]
    secs = [x["sec"] for x in ok]
    steps = [x["step_sec"] for x in ok if x.get("step_sec")]
    eng = [x["engine_sec"] for x in ok if x.get("engine_sec")]
    srv = [x["vram_peak_server_mib"] for x in ok if x.get("vram_peak_server_mib")]
    row = {
        "size": c["size"], "n": len(recs), "ok": len(ok), "failed": len(recs) - len(ok),
        "oom": sum(bool(x.get("oom")) for x in recs), "stalled": sum(bool(x.get("stalled")) for x in recs),
        "sec_mean": r(st.mean(secs)) if secs else None, "sec_min": min(secs, default=None), "sec_max": max(secs, default=None),
        "engine_sec_mean": r(st.mean(eng)) if eng else None,
        "step_sec_mean": r(st.mean(steps), 3) if steps else None,
        "images_per_min": r(60 / st.mean(secs)) if secs else None,
        "warmup_sec": c.get("warmup_sec"),
        "vram_peak_smi_mib": max((x["vram_peak_smi_mib"] for x in recs), default=None),
        "vram_peak_server_mib": r(max(srv), 0) if srv else None,
        "ram_peak_mib": max((x["ram_peak_mib"] for x in recs), default=None),
        "mem_available_min_mib": min((x["mem_available_min_mib"] for x in recs), default=None),
        "swap_used_max_mib": max((x["swap_used_max_mib"] for x in recs), default=None),
        "psnr": None, "ssim": None, "quality_pairs": 0,
    }
    if base is not None and base is not run and key in base["conditions"]:
        by_ps = {(x["prompt"], x["seed"]): x for x in base["conditions"][key]["records"] if x.get("ok")}
        ps, ss = [], []
        for x in ok:
            b = by_ps.get((x["prompt"], x["seed"]))
            if b:
                p, s = quality(load(raw / b["file"]), load(raw / x["file"]))
                ps.append(p)
                ss.append(s)
        if ss:
            finite = [p for p in ps if p is not None]
            # 1 枚でも完全一致があれば平均を出さず None（無限大）にせず、一致しなかった分の平均を出す。全部一致なら None
            row.update(psnr=r(st.mean(finite)) if finite else None, ssim=r(st.mean(ss), 4), quality_pairs=len(ss),
                       identical=len(ps) - len(finite))
    return row


def sheet(raw: Path, runs: list[dict], key: str, dest: Path) -> bool:
    """行が組み合わせ、列がプロンプト（シードは最初のもの）の画像を並べる。参考画像ありなら先頭列に参考画像。"""
    cond = CONDITIONS[key]
    seed = cond["seeds"][0]
    cols = len(cond["prompts"]) + (1 if cond["refs"] else 0)
    rows = [x for x in runs if key in x["conditions"]]
    if not rows:
        return False
    pad, lw = 22, 150
    th = THUMB
    img = Image.new("RGB", (lw + THUMB * cols, (th + pad) * len(rows) + pad), "white")
    d = ImageDraw.Draw(img)
    for ci in range(cols):
        label = "reference" if cond["refs"] and ci == 0 else f"prompt {ci - (1 if cond['refs'] else 0)}"
        d.text((lw + ci * THUMB + 6, 4), label, fill="black")
    for ri, run in enumerate(rows):
        y = pad + ri * (th + pad)
        d.text((6, y + th // 2 - 6), f"{run['quant']}{' (official)' if run.get('source') == 'official' else ''}\n{run['offload']}", fill="black")
        recs = {(x["prompt"], x["seed"]): x for x in run["conditions"][key]["records"]}
        for ci in range(cols):
            x0 = lw + ci * THUMB
            if cond["refs"] and ci == 0:
                p = Path(__file__).resolve().parents[1] / cond["refs"][0]
            else:
                rec = recs.get((ci - (1 if cond["refs"] else 0), seed))
                p = raw / rec["file"] if rec and rec.get("ok") else None
            if p and p.exists():
                im = Image.open(p).convert("RGB")
                im.thumbnail((THUMB, th))
                img.paste(im, (x0 + (THUMB - im.width) // 2, y + (th - im.height) // 2))
            else:
                d.text((x0 + 6, y + th // 2), "failed", fill="red")
    img.save(dest, quality=82)
    return True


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


def gpu_note(hw: dict) -> str:
    n = len(hw.get("gpus") or [])
    return f"（{n} 枚のうち 1 枚を使用）" if n > 1 else ""


def fmt(v, suffix: str = "") -> str:
    return "—" if v is None else f"{v:,}{suffix}" if isinstance(v, int) else f"{v}{suffix}"


def summary_md(res: dict, env: dict) -> str:
    hw, sysinfo = env["hardware"], env["system"]
    gpu = used_gpu(hw)
    pk = sysinfo["packages"]
    lines = [
        f"# {res['name']}（{res['date']}）",
        "",
        "`bench/run.sh` が生成した要約。手で書き換えない。"
        + ("結果の読み方や気づいたことは [notes.md](notes.md) にある。" if (Path(res["_out"]) / "notes.md").exists() else ""),
        "",
        "## 端末",
        "",
        "| 項目 | 値 |",
        "|---|---|",
        f"| CPU | {hw['cpu']}（{hw['cpu_threads']} スレッド） |",
        f"| RAM | {ram_desc(hw)} |",
        f"| GPU | {gpu.get('name')}（VRAM {gpu.get('vram_mib', 0):,} MiB、compute capability {gpu.get('compute_capability')}、"
        f"PCIe Gen{gpu.get('pcie_gen_max')} x{gpu.get('pcie_width_max')}）{gpu_note(hw)} |",
        f"| マザーボード | {hw.get('board_vendor')} {hw.get('board_name')} |",
        f"| OS | {sysinfo['os']}（カーネル {sysinfo['kernel']}） |",
        f"| NVIDIA ドライバ | {sysinfo['nvidia_driver']['version']}（CUDA {sysinfo['nvidia_driver']['cuda']}） |",
        f"| CUDA Toolkit | {sysinfo['cuda_toolkit'] or 'なし'} |",
        f"| ビルド | {sysinfo['build_variant']}・Python {sysinfo['python']}・torch {pk.get('torch')}・vLLM {pk.get('vllm')}・"
        f"vLLM-Omni {pk.get('vllm-omni')} |",
        f"| リポジトリ | {env.get('repo_commit')} |",
        "",
        "## 条件",
        "",
        f"モデルは `{res['repo']}`（リビジョン `{res['revision'][:7]}`）。ネガティブプロンプトは空白 1 文字。"
        f"各条件の最初に計測しない 1 枚を生成してから測る。",
        "",
        "| 条件 | 画像 | ステップ | CFG | 枚数 |",
        "|---|---|---:|---:|---:|",
    ]
    for key, c in res["conditions"].items():
        size = next((x["scores"][key]["size"] for x in res["runs"] if key in x["scores"]), c["size"])
        lines.append(f"| {c['label']} | {size} | {c['steps']} | {c['cfg']:g} | {len(c['prompts']) * len(c['seeds'])} |")
    ref = res["reference"] or {}
    bf = res.get("bf16") or {}
    if ref.get("quant") == "BF16":
        ref_text = (f"完全精度（公式の `{bf.get('repo')}`（リビジョン `{(bf.get('revision') or '')[:7]}`）の DiT、BF16）・{ref.get('offload')}。"
                    "DiT だけを差し替え、text encoder・VAE・scheduler は GGUF と同じベースモデルのものを使う")
    else:
        why = f"完全精度（公式の BF16）は測っていない（{bf['blocked']}）。" if bf.get("blocked") else ""
        ref_text = f"{ref.get('quant')}・{ref.get('offload')}。{why}"
    lines += ["", f"画質（PSNR・SSIM）の基準は **{ref_text}**。"
              "同じプロンプト・シードの画像と比べた平均で、基準と同じ画像になったものは PSNR を出さない。", ""]
    for key, c in res["conditions"].items():
        lines += [f"## {c['label']}", "",
                  "| 量子化 | オフロード | 1 枚（平均） | 最小〜最大 | 1 ステップ | 枚/分 | 初回レイテンシ | VRAM ピーク | RAM ピーク | PSNR | SSIM | 失敗 |",
                  "|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|"]
        for run in res["runs"]:
            a = run["scores"].get(key)
            if a is None:
                lines.append(f"| {qlabel(run)} | {run['offload']} | 起動失敗 | | | | | | | | | |")
                continue
            psnr = "基準" if run is res["_ref_run"] else (fmt(a["psnr"], " dB") if a["psnr"] is not None else ("同一" if a["quality_pairs"] else "—"))
            ssim = "基準" if run is res["_ref_run"] else fmt(a["ssim"])
            span = "—" if a["sec_min"] is None else f"{a['sec_min']}〜{a['sec_max']} 秒"
            lines.append(
                f"| {qlabel(run)} | {run['offload']} | {fmt(a['sec_mean'], ' 秒')} | {span} | "
                f"{fmt(a['step_sec_mean'], ' 秒')} | {fmt(a['images_per_min'])} | {fmt(run['first_latency_sec'], ' 秒') if key == 't2i' else '—'} | "
                f"{fmt(a['vram_peak_smi_mib'])} MiB | {fmt(a['ram_peak_mib'])} MiB | {psnr} | {ssim} | {a['failed']}/{a['n']} |")
        if (Path(res["_out"]) / f"sheet_{key}.jpg").exists():
            lines += ["", f"![{c['label']}](sheet_{key}.jpg)"]
        lines.append("")
    ram_src = {r_["ram_source"] for r_ in res["runs"]}
    lines += [
        "## 指標の定義",
        "",
        "- **1 枚**: リクエストを送ってから PNG が返るまで。**1 ステップ**: サーバーのログの進捗表示（tqdm）の平均",
        "- **初回レイテンシ**: サーバーの起動から、最初の 1 枚（計測しない 1 枚）が返るまで。モデルのロードを含む",
        "- **VRAM ピーク**: `nvidia-smi` で見た GPU 全体の値。サーバーが返す `metrics.peak_memory_mb` は result.json の `vram_peak_server_mib`",
        "- **RAM ピーク**: " + ("systemd のユニット内の anon＋shmem（プロセスと共有メモリ）" if ram_src == {"cgroup"}
                              else "端末全体の使用量（MemTotal − MemAvailable）。ほかのプロセスの分も含む"),
        "- **失敗**: VRAM 不足・停止（サーバーのログが 90 秒進まない）・エラーの合計 / 枚数",
        "",
    ]
    if res["skipped"]:
        lines += ["## 測らなかった組み合わせ", ""]
        lines += [f"- {qlabel(s)}・{s['offload']}: {s['reason']}" for s in res["skipped"]]
        lines.append("")
    return "\n".join(lines)


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--raw", type=Path, required=True)
    p.add_argument("--name", required=True)
    p.add_argument("--date", required=True)
    a = p.parse_args()
    plan = json.loads((a.out / "plan.json").read_text())
    env = json.loads((a.out / "env.json").read_text())
    # 完全精度（公式の Turbo 版の BF16）は plan_bf16.json（GGUF を測り終えてから決める。無ければ測っていない）
    bplan = json.loads((a.out / "plan_bf16.json").read_text()) if (a.out / "plan_bf16.json").exists() else None
    runs, skipped = [], list(plan["skipped"]) + (bplan["skipped"] if bplan else [])
    for item in plan["runs"] + (bplan["runs"] if bplan else []):
        f = a.raw / f"{item['quant']}_{item['offload']}.json"
        if f.exists():
            runs.append({**json.loads(f.read_text()), **({"source": item["source"]} if item.get("source") else {})})
        else:
            missing = "公式の BF16 の DiT が未取得" if item.get("source") == "official" else "GGUF が未取得"
            skipped.append({**item, "reason": missing if not item.get("downloaded") else "計測していない（中断）"})
    runs.sort(key=rank)
    # 基準は、1 枚でも生成できた中で最も精度の高い組み合わせ
    measured = [x for x in runs if any(r.get("ok") for c in x["conditions"].values() for r in c["records"])]
    ref_run = measured[0] if measured else None
    conds = sorted({k for x in runs for k in x["conditions"]}, key=list(CONDITIONS).index)
    for run in runs:
        run["scores"] = {k: aggregate(a.raw, run, k, ref_run) for k in conds if k in run["conditions"]}
    for k in conds:
        sheet(a.raw, runs, k, a.out / f"sheet_{k}.jpg")
    res = {
        "schema": SCHEMA, "name": a.name, "date": a.date, "model": plan["model"], "repo": plan["repo"],
        "revision": plan["revision"],
        "conditions": {k: {kk: v for kk, v in CONDITIONS[k].items()} for k in conds},
        "reference": {"quant": ref_run["quant"], "offload": ref_run["offload"]} if ref_run else None,
        "bf16": {"repo": bplan["repo"], "revision": bplan["revision"], "blocked": bplan.get("blocked")} if bplan else None,
        "runs": [{kk: v for kk, v in x.items() if kk != "conditions"} for x in runs],
        "skipped": skipped,
    }
    (a.out / "result.json").write_text(json.dumps(res, ensure_ascii=False, indent=1))
    res["_ref_run"] = next((x for x in res["runs"] if ref_run and x["quant"] == ref_run["quant"] and x["offload"] == ref_run["offload"]), None)
    res["_out"] = str(a.out)
    (a.out / "summary.md").write_text(summary_md(res, env))
    print(f"wrote {a.out / 'result.json'} and summary.md（{len(runs)} 組、基準 {res['reference']}）")


if __name__ == "__main__":
    main()
