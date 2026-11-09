"""この端末で測る量子化・オフロード方式の組み合わせを決める。

``scripts/autoconfig.py`` の見積もりで「収まる」と判定した組み合わせを、すべて対象にする。
GGUF を取得済みかどうかも付ける（取得は ``bench/run.sh`` が ``scripts/download.sh`` で行う）。

使い方: plan.py [--model turbo] [--quants Q8_0,Q4_0] [--offloads te-layer,full-layer] [--json]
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


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--model", default=None, help="turbo（既定）か uc")
    p.add_argument("--quants", default=None, help="量子化を絞る（カンマ区切り）")
    p.add_argument("--offloads", default=None, help="オフロード方式を絞る（カンマ区切り）")
    p.add_argument("--json", action="store_true", help="JSON で出力する")
    p.add_argument("--hw-name", action="store_true", help="ハードウェアから作った端末の呼び名だけを出す（CPU_RAM_GPU_CUDA）")
    a = p.parse_args()
    if a.hw_name:
        print(hw_name())
        return
    split = lambda s: [x.strip() for x in s.split(",") if x.strip()] if s else None  # noqa: E731
    res = plan(a.model, split(a.quants), split(a.offloads))
    if a.json:
        print(json.dumps(res, ensure_ascii=False, indent=1))
        return
    print(f"モデル: {res['model']}（{res['repo']}@{res['revision'][:7]}）")
    for r in res["runs"]:
        mark = "取得済" if r["downloaded"] else "未取得"
        print(f"  測る  {r['quant']:<7}{r['offload']:<11} VRAM {r['est_vram_gib']:>5} GiB  RAM {r['est_ram_gib']:>5} GiB  {mark}")
    for r in res["skipped"]:
        print(f"  外す  {r['quant']:<7}{r['offload']:<11} VRAM {r['est_vram_gib']:>5} GiB  RAM {r['est_ram_gib']:>5} GiB  {r['reason']}")


if __name__ == "__main__":
    main()
