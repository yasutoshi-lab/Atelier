"""この端末で測る量子化・オフロード方式の組み合わせを決める。

``scripts/autoconfig.py`` の見積もりで「収まる」と判定した組み合わせを、すべて対象にする。
GGUF を取得済みかどうかも付ける（取得は ``bench/run.sh`` が ``scripts/download.sh`` で行う）。

完全精度（BF16）は、公式の Qwen/Qwen-Image-2.1-Turbo の DiT で、GGUF を測り終えてから別に決める（``--bf16``）。
Q8_0 で VRAM 不足（OOM）が 1 件でもあれば、それより大きい BF16 も収まらないので、取得も計測もしない。

使い方: plan.py [--model turbo] [--quants Q8_0,Q4_0] [--offloads te-layer,full-layer] [--json]
       plan.py --bf16 --raw <生データ> [--offloads ...] [--json]   # GGUF の結果を見て、BF16 を測る組み合わせを決める
"""

from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

import autoconfig  # noqa: E402
import fetch_bf16  # noqa: E402

GIB = 1024**3
CPU_NOISE = re.compile(r"\(r\)|\(tm\)|@.*$|\b\d+(st|nd|rd|th) gen\b|\bintel\b|\bcore\b|\bamd\b|\bprocessor\b|\bcpu\b|"
                       r"\b\d+-cores?\b|\bwith radeon graphics\b")
GPU_DROP = {"nvidia", "geforce", "gpu", "workstation", "edition"}


def _slug(words: list[str]) -> str:
    return "-".join(w for w in words if w)


def cpu_part() -> str:
    """例: i9-14900hx、i5-11400f、ryzen-9-7950x。"""
    name = ""
    for ln in Path("/proc/cpuinfo").read_text().splitlines():
        if ln.lower().startswith("model name"):
            name = ln.split(":", 1)[1]
            break
    return _slug(re.split(r"[^0-9a-z]+", CPU_NOISE.sub(" ", name.lower()))) or "cpu"


def ram_info() -> dict:
    """udev が DMI から読んだメモリの情報（root 不要）。世代・実際の速度・搭載容量。読めなければ空。"""
    try:
        out = subprocess.run(["udevadm", "info", "/sys/devices/virtual/dmi/id"], capture_output=True, text=True,
                             timeout=10).stdout
    except (OSError, subprocess.SubprocessError):
        return {}
    props = dict(ln[3:].split("=", 1) for ln in out.splitlines() if ln.startswith("E: ") and "=" in ln)
    sizes, types, speeds, rated = [], set(), set(), set()
    for k, v in props.items():
        m = re.fullmatch(r"MEMORY_DEVICE_(\d+)_SIZE", k)
        if m and v.isdigit() and int(v) > 0:
            i = m.group(1)
            sizes.append(int(v))
            types.add(props.get(f"MEMORY_DEVICE_{i}_TYPE", ""))
            rated.add(props.get(f"MEMORY_DEVICE_{i}_SPEED_MTS", ""))
            speeds.add(props.get(f"MEMORY_DEVICE_{i}_CONFIGURED_SPEED_MTS") or props.get(f"MEMORY_DEVICE_{i}_SPEED_MTS", ""))
    if not sizes:
        return {}
    pick = lambda xs: min((x for x in xs if x), default=None)  # noqa: E731  混在していれば遅い方・小さい方
    return {"type": pick(types), "speed_mts": int(pick(speeds)) if pick(speeds) else None,
            "rated_speed_mts": int(pick(rated)) if pick(rated) else None,
            "installed_bytes": sum(sizes), "modules": len(sizes)}


def ram_part(machine) -> str:
    """例: ddr5-4800-64GiB。DMI が読めなければ OS から見える容量だけ（ram-63GiB）。"""
    r = ram_info()
    if r.get("installed_bytes"):
        return _slug([(r.get("type") or "ram").lower(), str(r.get("speed_mts") or ""), f"{round(r['installed_bytes'] / GIB)}GiB"])
    return f"ram-{round(machine.ram_bytes / GIB)}GiB"


def gpu_part(machine) -> str:
    """例: rtx4090-laptop-16GiB、rtx3060-12GiB、rtx-a6000-48GiB。型番が数字で始まるときだけ rtx とつなげる。"""
    # 型番に含まれる容量（80GB など）は、末尾に付ける VRAM と重なるので落とす
    words = [w for w in re.split(r"[^0-9a-z]+", machine.gpu_name.lower())
             if w and w not in GPU_DROP and not re.fullmatch(r"\d+gb", w)]
    if len(words) >= 2 and words[0] in ("rtx", "gtx") and words[1][0].isdigit():
        words = [words[0] + words[1], *words[2:]]
    return _slug([*words, f"{round(machine.vram_bytes / GIB)}GiB"])


def cuda_part() -> str:
    """setup.sh が選んだビルド（.venv/device-profile.json の variant）。例: CU130。"""
    prof = Path(__file__).resolve().parents[1] / ".venv/device-profile.json"
    try:
        v = json.loads(prof.read_text()).get("variant") or ""
    except (OSError, json.JSONDecodeError):
        v = ""
    return v.upper() or "CUDA-unknown"


def hw_name() -> str:
    """端末の呼び名: CPU_RAM（世代-速度-容量）_GPU（型番-容量）_CUDA。ホスト名・IP アドレスは使わない。

    例: i9-14900hx_ddr5-4800-64GiB_rtx4090-laptop-16GiB_CU130
    """
    machine = autoconfig.detect_or_exit()
    return "_".join([cpu_part(), ram_part(machine), gpu_part(machine), cuda_part()])


def plan(model: str | None, quants: list[str] | None, offloads: list[str] | None) -> dict:
    """測る組み合わせと、外した組み合わせ（理由付き）を返す。"""
    machine = autoconfig.detect_or_exit()
    m = autoconfig.get_model(model)
    runs, skipped = [], []
    for c in autoconfig.candidates(machine, m.key):
        item = {"quant": c.quant, "offload": c.offload, "gguf_file": c.gguf_file,
                "est_vram_gib": round(c.vram_bytes / GIB, 1), "est_ram_gib": round(c.ram_bytes / GIB, 1)}
        if quants and c.quant not in quants:
            continue
        if offloads and c.offload not in offloads:
            continue
        if not c.fits:
            skipped.append({**item, "reason": "見積もりが VRAM か RAM に収まらない"})
            continue
        item["downloaded"] = autoconfig.local_gguf(c.gguf_file, m.key) is not None
        runs.append(item)
    return {"model": m.key, "repo": m.repo, "revision": m.revision, "runs": runs, "skipped": skipped}


def q8_blocker(raw: Path) -> str | None:
    """Q8_0 の結果に、BF16 を測らない理由（VRAM 不足など）があれば返す。測ってよければ None。"""
    files = sorted(raw.glob("Q8_0_*.json"))
    if not files:
        return "Q8_0 を測っていない（Q8_0 が収まらない端末では、BF16 も収まらない）"
    for f in files:
        run = json.loads(f.read_text())
        label = f"Q8_0・{run['offload']}"
        if run.get("state") != "ready":
            return f"{label} のサーバーが起動できなかった（{run.get('error') or run.get('state')}）"
        for key, c in run["conditions"].items():
            errs = [c.get("warmup_error") or ""] + [r.get("error") or "" for r in c["records"]]
            if any(r.get("oom") for r in c["records"]) or any("out of memory" in e.lower() for e in errs):
                return f"{label} の {key} で VRAM 不足（OOM）があった"
    return None


def bf16_plan(raw: Path, offloads: list[str] | None) -> dict:
    """公式の Turbo 版の BF16 を測る組み合わせ。Q8_0 に OOM があれば空にし、理由を blocked に入れる。"""
    machine = autoconfig.detect_or_exit()
    res = {"model": "turbo", "repo": fetch_bf16.REPO, "revision": fetch_bf16.REVISION, "runs": [], "skipped": [],
           "blocked": q8_blocker(raw)}
    have = fetch_bf16.local_dir() is not None
    for mode in autoconfig.MODES:
        if offloads and mode not in offloads:
            continue
        vram, ram = autoconfig.estimate(fetch_bf16.SIZE, mode)
        item = {"quant": "BF16", "offload": mode, "source": "official",
                "est_vram_gib": round(vram / GIB, 1), "est_ram_gib": round(ram / GIB, 1)}
        if res["blocked"]:
            res["skipped"].append({**item, "reason": res["blocked"]})
        elif vram > machine.vram_bytes or ram > machine.ram_bytes:
            res["skipped"].append({**item, "reason": "見積もりが VRAM か RAM に収まらない"})
        else:
            res["runs"].append({**item, "downloaded": have})
    return res


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--model", default=None, help="turbo（既定）か uc")
    p.add_argument("--quants", default=None, help="量子化を絞る（カンマ区切り）")
    p.add_argument("--offloads", default=None, help="オフロード方式を絞る（カンマ区切り）")
    p.add_argument("--json", action="store_true", help="JSON で出力する")
    p.add_argument("--hw-name", action="store_true", help="ハードウェアから作った端末の呼び名だけを出す（CPU_RAM_GPU_CUDA）")
    p.add_argument("--bf16", action="store_true", help="公式の Turbo 版の BF16 を測る組み合わせを決める（--raw が要る）")
    p.add_argument("--raw", type=Path, default=None, help="GGUF の生データのディレクトリ（--bf16 のとき）")
    a = p.parse_args()
    if a.hw_name:
        print(hw_name())
        return
    split = lambda s: [x.strip() for x in s.split(",") if x.strip()] if s else None  # noqa: E731
    if a.bf16:
        if a.raw is None:
            p.error("--bf16 には --raw が要ります")
        res = bf16_plan(a.raw, split(a.offloads))
    else:
        res = plan(a.model, split(a.quants), split(a.offloads))
    if a.json:
        print(json.dumps(res, ensure_ascii=False, indent=1))
        return
    print(f"モデル: {res['model']}（{res['repo']}@{res['revision'][:7]}）")
    if res.get("blocked"):
        print(f"  BF16 は測らない: {res['blocked']}")
    for r in res["runs"]:
        mark = "取得済" if r["downloaded"] else "未取得"
        print(f"  測る  {r['quant']:<7}{r['offload']:<11} VRAM {r['est_vram_gib']:>5} GiB  RAM {r['est_ram_gib']:>5} GiB  {mark}")
    for r in res["skipped"]:
        print(f"  外す  {r['quant']:<7}{r['offload']:<11} VRAM {r['est_vram_gib']:>5} GiB  RAM {r['est_ram_gib']:>5} GiB  {r['reason']}")


if __name__ == "__main__":
    main()
