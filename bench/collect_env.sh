#!/usr/bin/env bash
# 計測した端末のハードウェア・システム情報を JSON で標準出力に出す（bench/results/ に残す用）。
# issue に貼るための人が読む形式は scripts/collect_env.sh。
# 個体を特定できる情報（ホスト名・シリアル番号・MAC アドレス・ユーザー名・ホームディレクトリのパス）は記録しない。
# 使い方: bench/collect_env.sh > env.json
set -euo pipefail
cd "$(dirname "$0")/.."
PY=.venv/bin/python
[[ -x $PY ]] || PY=python3

exec "$PY" -I - "$PWD" <<'EOF'
import json
import os
import platform
import re
import shutil
import subprocess
import sys
from importlib import metadata
from pathlib import Path

root = Path(sys.argv[1])
sys.path.insert(0, str(root / "bench"))
os.environ["LC_ALL"] = "C"  # lscpu などの項目名を英語にする（日本語ロケールでは「モデル名」になる）


def run(*cmd: str) -> str:
    try:
        return subprocess.run(cmd, capture_output=True, text=True, timeout=30, env={**os.environ, "LC_ALL": "C"}).stdout.strip()
    except (OSError, subprocess.SubprocessError):
        return ""


def read(path: str) -> str | None:
    try:
        return Path(path).read_text().strip() or None
    except OSError:
        return None


def lscpu() -> dict:
    vals = {}
    for ln in run("lscpu").splitlines():
        k, _, v = ln.partition(":")
        k, v = k.strip(), v.strip()
        # ARM（GB10 など）はコアの種類ごとに Model name が並ぶので、つないで残す（例: Cortex-X925 + Cortex-A725）
        if k == "Model name" and vals.get(k) and v not in vals[k].split(" + "):
            v = f"{vals[k]} + {v}"
        vals[k] = v
    return vals


def meminfo_bytes(key: str) -> int | None:
    m = re.search(rf"^{key}:\s+(\d+) kB", read("/proc/meminfo") or "", re.M)
    return int(m.group(1)) * 1024 if m else None


def gpus() -> list[dict]:
    """端末の GPU をすべて記録し、計測に使う 1 枚（CUDA_VISIBLE_DEVICES の先頭、なければ 0 番）に used を付ける。
    UUID は個体を特定できるので記録しない。"""
    fields = ["index", "uuid", "name", "memory.total", "compute_cap", "pcie.link.gen.max", "pcie.link.width.max", "power.limit"]
    out = run("nvidia-smi", f"--query-gpu={','.join(fields)}", "--format=csv,noheader,nounits")
    first = (os.environ.get("CUDA_VISIBLE_DEVICES") or "0").split(",")[0].strip()
    res = []
    for ln in out.splitlines():
        v = [x.strip() for x in ln.split(",")]
        if len(v) == len(fields):
            try:
                vram, unified = int(float(v[3])), False
            except ValueError:  # CPU と GPU でメモリを共有する GPU（GB10 など）は [N/A]（#122）
                vram, unified = None, True
            res.append({"index": int(v[0]), "name": v[2], "vram_mib": vram, "unified": unified, "compute_capability": v[4],
                        "pcie_gen_max": v[5], "pcie_width_max": v[6], "power_limit_w": v[7],
                        "used": first in (v[0], v[1])})
    return res


def driver() -> dict:
    ver = run("nvidia-smi", "--query-gpu=driver_version", "--format=csv,noheader").splitlines()
    # ドライバ 620 以降は「CUDA UMD Version」と表示する
    m = re.search(r"CUDA (?:UMD )?Version: ([0-9.]+)", run("nvidia-smi"))
    return {"version": ver[0] if ver else None, "cuda": m.group(1) if m else None}


def nvcc() -> str | None:
    if not shutil.which("nvcc"):
        return None
    m = re.search(r"release ([0-9.]+)", run("nvcc", "--version"))
    return m.group(1) if m else None


def os_release() -> str | None:
    m = re.search(r'^PRETTY_NAME="?([^"\n]+)', read("/etc/os-release") or "", re.M)
    return m.group(1) if m else None


def pkgs() -> dict:
    res = {}
    for name in ["torch", "vllm", "vllm-omni", "vllm-gguf-plugin", "diffusers", "transformers", "huggingface_hub", "gguf"]:
        try:
            res[name] = metadata.version(name)
        except metadata.PackageNotFoundError:
            res[name] = None
    return res


def autoconfig() -> dict | None:
    py = root / ".venv/bin/python"
    out = run(str(py), str(root / "scripts/autoconfig.py"), "--json") if py.exists() else ""
    try:
        d = json.loads(out)
    except json.JSONDecodeError:
        return None
    for key in ("gguf_path", "te_gguf_path"):
        d.pop(key, None)  # ホームディレクトリのパスを含むので残さない
    return d


def git_commit() -> str | None:
    return run("git", "-C", str(root), "rev-parse", "--short", "HEAD") or None


def cpu_model() -> str | None:
    for ln in (read("/proc/cpuinfo") or "").splitlines():
        if ln.lower().startswith("model name"):
            return ln.split(":", 1)[1].strip()
    return None


def ram_and_name() -> tuple[dict, str | None]:
    try:
        import plan  # bench/plan.py（端末の呼び名と、udev から読む RAM の情報）
        return plan.ram_info(), plan.hw_name()
    except Exception:  # noqa: BLE001  ドライバが無いなどで止まっても、ほかの項目は出す
        return {}, None


cpu = lscpu()
ram, name = ram_and_name()
profile = root / ".venv/device-profile.json"
env = {
    "name": name,
    "hardware": {
        "cpu": cpu.get("Model name") or cpu_model(),
        "cpu_sockets": cpu.get("Socket(s)"),
        "cpu_cores_per_socket": cpu.get("Core(s) per socket"),
        "cpu_threads": os.cpu_count(),
        "arch": platform.machine(),
        "ram_bytes": meminfo_bytes("MemTotal"),
        "swap_bytes": meminfo_bytes("SwapTotal"),
        # 搭載メモリの世代・実際の速度（MT/s）・定格の速度・搭載容量・枚数。udev が DMI から読んだ値（root 不要）
        "ram": ram,
        "gpus": gpus(),
        # 型番だけを記録する（board_serial・product_uuid などは読まない）
        "board_vendor": read("/sys/class/dmi/id/board_vendor"),
        "board_name": read("/sys/class/dmi/id/board_name"),
    },
    "system": {
        "os": os_release(),
        "kernel": platform.release(),
        "glibc": platform.libc_ver()[1] or None,
        "nvidia_driver": driver(),
        "cuda_toolkit": nvcc(),
        "python": platform.python_version(),
        "packages": pkgs(),
        "build_variant": json.loads(profile.read_text()).get("variant") if profile.exists() else None,
    },
    "cuda_visible_devices": os.environ.get("CUDA_VISIBLE_DEVICES"),
    "repo_commit": git_commit(),
    "autoconfig": autoconfig(),
}
print(json.dumps(env, ensure_ascii=False, indent=1))
EOF
