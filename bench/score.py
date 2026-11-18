"""measure.py の生データを集計し、result.json・summary.md・並べた画像（sheet_<条件>_<集合>.jpg）を書く。

使い方: score.py --out <bench/results/端末名-日付> --raw <生データ> --name <端末名> --date <YYYYMMDD>

画質は、この端末で測った中で推定の画質（scripts/autoconfig.py の quality。DiT・TE とも BF16 が最も高い）が最も高い組
（同じならオフロードの少ない順）を基準に、同じ条件・プロンプト・シードの画像との PSNR・SSIM で表す。基準の組自身は「基準」と出す。
表は集合（モードごとの ①TE 固定・②DiT 固定と、③同じ量子化の組）ごとに出す。同じ組が複数の集合に入っていれば、それぞれの表に出る。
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
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

import autoconfig  # noqa: E402
from measure import CONDITIONS, H3_CONDITIONS, SCHEMA, raw_name  # noqa: E402
from plan import set_label, te_label  # noqa: E402

THUMB = 256


# 測ったモデル（plan.json の model。main で入れる。#136）
MODEL = "turbo"


def est_quality(run: dict) -> float:
    return autoconfig.quality(MODEL, run["quant"], run["te_quant"])


def rank(run: dict) -> tuple[float, int, int]:
    """並べる順: 推定の画質の高い順 → DiT の精度の高い順 → オフロードの少ない順。"""
    return (-est_quality(run), autoconfig.QUANT_NAMES.index(run["quant"]), autoconfig.OFFLOADS.index(run["offload"]))


def same_run(a: dict, b: dict) -> bool:
    return (a["quant"], a["te_quant"], a["offload"]) == (b["quant"], b["te_quant"], b["offload"])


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
        # ウォームアップ中のピーク（#111 から記録。画像ごとの値には含めない）
        "warmup_ram_peak_mib": (c.get("warmup_peaks") or {}).get("ram_peak_mib"),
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
    runs = [x for x in runs if x.get("conditions")]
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
        te = "BF16 (st)" if run["te_quant"] == autoconfig.TE_BASE else run["te_quant"]
        d.text((6, y + th // 2 - 18), f"DiT {run['quant']}\nTE {te}\n{run['offload']}", fill="black")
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


def text_note(res: dict) -> str:
    """MiniMax-H3-Image の TE の残層の有無（#153）。"""
    if res.get("h3_text"):
        return "すべての組に TE の残層（`text_encoder_tail/`）を足して読み込み、説明文・翻訳も測った（`--h3-text`）。"
    return "TE の残層（説明文・翻訳に使う `text_encoder_tail/`）は読み込んでいない。"


def mean_of(recs: list[dict], key: str, nd: int = 2):
    vals = [x[key] for x in recs if x.get("ok") and x.get(key) is not None]
    return round(st.mean(vals), nd) if vals else None


def text_table(runs: list[dict], name: str | None = None) -> list[str]:
    """説明文・翻訳の表（TE の残層を足して測った組があるときだけ。#153）。``name`` を渡すと端末の列を付ける。"""
    rows = [x for x in runs if x.get("text")]
    if not rows:
        return []
    head = "| 端末 " if name else ""
    lines = ["## 説明文・翻訳（TE の残層あり）", "",
             "説明文は `bench/assets/ref_apple.jpg` を 200 トークンまで、翻訳は短い日本語 1 文を英語に。各 2 回、貪欲法。"
             "秒はサーバーが返す生成の時間の平均、1 トークンはそれを生成したトークン数で割った値。常駐は、先頭の 50 層のうち GPU に置いたままにした層の数。", "",
             f"{head}| DiT | TE | オフロード | 説明文 | 1 トークン | 翻訳 | 1 トークン | 常駐 | VRAM ピーク | RAM ピーク | 失敗 |",
             f"{'|---' if name else ''}|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|"]
    for run in rows:
        d = run["text"].get("describe", {}).get("records", [])
        t = run["text"].get("translate", {}).get("records", [])
        allr = d + t
        vram = max((x.get("vram_peak_smi_mib") or 0 for x in allr), default=0) or None
        ram = max((x.get("ram_peak_mib") or 0 for x in allr), default=0) or None
        res_l = [x.get("resident_layers") for x in d if x.get("ok")]
        failed = sum(not x.get("ok") for x in allr)
        lines.append(f"{'| ' + name + ' ' if name else ''}| {run['quant']} | {te_label(run['te_quant'])} | {run['offload']} | "
                     f"{fmt(mean_of(d, 'server_sec'), ' 秒')} | {fmt(mean_of(d, 'sec_per_token', 3), ' 秒')} | "
                     f"{fmt(mean_of(t, 'server_sec'), ' 秒')} | {fmt(mean_of(t, 'sec_per_token', 3), ' 秒')} | "
                     f"{fmt(res_l[0] if res_l else None)} | {fmt(vram)} MiB | {fmt(ram)} MiB | {failed}/{len(allr)} |")
    lines.append("")
    return lines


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
        f"| GPU | {gpu.get('name')}（{'メモリを RAM と共有' if gpu.get('vram_mib') is None else f'VRAM {gpu['vram_mib']:,} MiB'}、"
        f"compute capability {gpu.get('compute_capability')}、"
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
        f"各条件の最初に計測しない 1 枚を生成してから測る。"
        + (text_note(res) if autoconfig.get_model(res["model"]).te_tails else ""),
        "",
        "| 条件 | 画像 | ステップ | CFG | 枚数 |",
        "|---|---|---:|---:|---:|",
    ]
    for key, c in res["conditions"].items():
        size = next((x["scores"][key]["size"] for x in res["runs"] if key in x["scores"]), c["size"])
        lines.append(f"| {c['label']} | {size} | {c['steps']} | {'-' if c['cfg'] is None else format(c['cfg'], 'g')} | {len(c['prompts']) * len(c['seeds'])} |")
    ref = res["reference"] or {}
    lines += ["", f"画質（PSNR・SSIM）の基準は **DiT {ref.get('quant')} × TE {te_label(ref.get('te_quant', ''))}・{ref.get('offload')}**"
              "（測った組のうち推定の画質が最も高い組）。同じプロンプト・シードの画像と比べた平均で、基準と同じ画像になったものは PSNR を出さない。",
              "", "## 集合", "",
              "予算は setup.sh の `--mode` と同じ割合。計測のジョブのメモリ上限があれば、それを総容量の代わりにする。"
              "オフロード方式は、組ごとに予算に収まるうち最も速いもの。", "",
              "| 集合 | モード | 予算 | 基準の組 | 固定 | 組数 |", "|---|---|---|---|---|---:|"]
    for key, st_ in res["sets"].items():
        an = st_.get("anchor")
        if st_.get("error"):
            lines.append(f"| {set_label(key)} | {st_['mode']} | {st_['budget']['describe']} | 測らない（{st_['error']}） | | 0 |")
            continue
        base = f"DiT {an['dit']} × TE {te_label(an['te'])}・{an['offload']}" if an else "—"
        if an:
            fixed = "TE（DiT を替える）" if st_["kind"] == "te-fixed" else "DiT（TE を替える）"
        else:
            fixed = "指定した組（予算外の試し測り。RAM の予算は見ない）" if st_["kind"] == "try" else "DiT と TE を同じ量子化に"
        lines.append(f"| {set_label(key)} | {st_['mode']} | {st_['budget']['describe']} | {base} | {fixed} | {len(st_['members'])} |")
    lines.append("")
    for key, c in res["conditions"].items():
        lines += [f"## {c['label']}", ""]
        for skey, st_ in res["sets"].items():
            members = [x for x in res["runs"] if skey in x.get("sets", [])]
            if not members:
                continue
            lines += [f"### {set_label(skey)}", "",
                      "| DiT | TE | オフロード | 推定の画質 | 1 枚（平均） | 最小〜最大 | 1 ステップ | 枚/分 | 初回レイテンシ | VRAM ピーク | RAM ピーク | PSNR | SSIM | 失敗 |",
                      "|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|"]
            for run in members:
                a = run["scores"].get(key)
                head = f"| {run['quant']} | {te_label(run['te_quant'])} | {run['offload']} | {fmt(run['estimate']['quality'], ' dB')} |"
                if a is None:
                    lines.append(f"{head} 起動失敗 | | | | | | | | | |")
                    continue
                is_ref = res["_ref_run"] is not None and same_run(run, res["_ref_run"])
                psnr = "基準" if is_ref else (fmt(a["psnr"], " dB") if a["psnr"] is not None else ("同一" if a["quality_pairs"] else "—"))
                ssim = "基準" if is_ref else fmt(a["ssim"])
                span = "—" if a["sec_min"] is None else f"{a['sec_min']}〜{a['sec_max']} 秒"
                lines.append(
                    f"{head} {fmt(a['sec_mean'], ' 秒')} | {span} | "
                    f"{fmt(a['step_sec_mean'], ' 秒')} | {fmt(a['images_per_min'])} | {fmt(run['first_latency_sec'], ' 秒') if key == 't2i' else '—'} | "
                    f"{fmt(a['vram_peak_smi_mib'])} MiB | {fmt(a['ram_peak_mib'])} MiB | {psnr} | {ssim} | {a['failed']}/{a['n']} |")
            sheet_name = f"sheet_{key}_{skey.replace(':', '-')}.jpg"
            if (Path(res["_out"]) / sheet_name).exists():
                lines += ["", f"![{c['label']}・{set_label(skey)}]({sheet_name})"]
            lines.append("")
    lines += text_table(res["runs"])
    ram_src = {r_["ram_source"] for r_ in res["runs"]}
    lines += [
        "## 指標の定義",
        "",
        "- **1 枚**: リクエストを送ってから PNG が返るまで。**1 ステップ**: サーバーのログの進捗表示（tqdm）の平均",
        "- **初回レイテンシ**: サーバーの起動から、最初の 1 枚（計測しない 1 枚）が返るまで。モデルのロードを含む",
        "- **VRAM ピーク**: `nvidia-smi` で見た GPU 全体の値。サーバーが返す `metrics.peak_memory_mb` は result.json の `vram_peak_server_mib`",
        "- **RAM ピーク**: " + ("systemd のユニット内の anon＋shmem（プロセスと共有メモリ）" if ram_src == {"cgroup"}
                              else "端末全体の使用量（MemTotal − MemAvailable）。ほかのプロセスの分も含む"),
        "- **推定の画質**: doc/quant-gguf.md の実測から求めた、文字からの生成の PSNR（dB）の推定。基準の組を決めるのに使う（99 は BF16 × BF16）",
        "- **失敗**: VRAM 不足・停止（サーバーのログが 90 秒進まない）・エラーの合計 / 枚数",
        "",
    ]
    if res["skipped"]:
        lines += ["## 測らなかった組み合わせ", ""]
        lines += [f"- {set_label(s['set'])}: DiT {s['dit']} × TE {te_label(s['te'])}"
                  + (f"・{s['offload']}" if s.get("offload") else "") + f": {s['reason']}" for s in res["skipped"]]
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
    global MODEL
    MODEL = plan.get("model", MODEL)
    if autoconfig.MODEL_TYPES[autoconfig.get_model(MODEL).model_type].key == "minimax":
        # measure.py と同じく、H3 は H3 用の条件で測っている
        CONDITIONS.clear()
        CONDITIONS.update(H3_CONDITIONS)
        # measure.py が実行時に入れる値（モデルのステップ数・CFG なし）
        for cond in CONDITIONS.values():
            cond["steps"], cond["cfg"] = autoconfig.get_model(MODEL).steps, None
    env = json.loads((a.out / "env.json").read_text())
    runs, skipped = [], list(plan["skipped"])
    for item in plan["runs"]:
        f = a.raw / f"{raw_name(item['dit'], item['te'], item['offload'])}.json"
        if f.exists():
            runs.append({**json.loads(f.read_text()), "sets": item["sets"]})
        else:
            reason = f"GGUF が無い（{', '.join(item['missing'])}）" if item.get("missing") else "計測していない（中断）"
            skipped.extend({"set": k, "dit": item["dit"], "te": item["te"], "offload": item["offload"], "reason": reason}
                           for k in item["sets"])
    runs.sort(key=rank)
    # 基準は、1 枚でも生成できた中で推定の画質が最も高い組
    measured = [x for x in runs if any(r.get("ok") for c in x["conditions"].values() for r in c["records"])]
    ref_run = measured[0] if measured else None
    conds = sorted({k for x in runs for k in x["conditions"]}, key=list(CONDITIONS).index)
    for run in runs:
        run["scores"] = {k: aggregate(a.raw, run, k, ref_run) for k in conds if k in run["conditions"]}
    for k in conds:
        for skey in plan["sets"]:
            sheet(a.raw, [x for x in runs if skey in x["sets"]], k, a.out / f"sheet_{k}_{skey.replace(':', '-')}.jpg")
    res = {
        "schema": SCHEMA, "name": a.name, "date": a.date, "model": plan["model"], "repo": plan["repo"],
        # MiniMax-H3-Image で、すべての組に TE の残層を足して測ったか（--h3-text。#153）。それより前の結果には無い（足していない）
        "h3_text": bool(plan.get("h3_text")),
        "revision": plan["revision"],
        "conditions": {k: {kk: v for kk, v in CONDITIONS[k].items()} for k in conds},
        "sets": plan["sets"], "machine": plan["machine"],
        "reference": {"quant": ref_run["quant"], "te_quant": ref_run["te_quant"], "offload": ref_run["offload"]} if ref_run else None,
        "runs": [{kk: v for kk, v in x.items() if kk != "conditions"} for x in runs],
        "skipped": skipped,
    }
    (a.out / "result.json").write_text(json.dumps(res, ensure_ascii=False, indent=1))
    res["_ref_run"] = next((x for x in res["runs"] if ref_run and same_run(x, ref_run)), None)
    res["_out"] = str(a.out)
    (a.out / "summary.md").write_text(summary_md(res, env))
    print(f"wrote {a.out / 'result.json'} and summary.md（{len(runs)} 組、基準 {res['reference']}）")


if __name__ == "__main__":
    main()
