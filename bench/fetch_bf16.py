"""完全精度（BF16）の基準に使う、公式の Qwen/Qwen-Image-2.1-Turbo の DiT（transformer/）を取得して照合する。

GGUF の配布元（abenzerps/Qwen-Image-2.1-Turbo-Quantized）は、この公式版を量子化したもの。BF16 の GGUF は配布されていないので、
完全精度は公式版の diffusers 形式の DiT で測る。リビジョンに固定し、safetensors の SHA256 を配布元の値と照合する。

使い方:
  fetch_bf16.py           # 取得して照合し、transformer のディレクトリを出す
  fetch_bf16.py --check   # 取得はせず、取得済み（サイズが合う）なら transformer のディレクトリを出す。無ければ終了コード 1
"""

from __future__ import annotations

import argparse
import hashlib
import os
import sys
from pathlib import Path

REPO = "Qwen/Qwen-Image-2.1-Turbo"
REVISION = "fc13ba1986fcb905854dc8de2f52eee395f49b5b"
# (ファイル名, バイト数, SHA256)。HF API の値（2026-11-09）
FILES = [
    ("transformer/diffusion_pytorch_model-00001-of-00002.safetensors", 9_968_332_504,
     "6cccd922767f01694461bdcf1f34ea7b771f3442e4d5e338ea9aa55277431cc0"),
    ("transformer/diffusion_pytorch_model-00002-of-00002.safetensors", 4_261_951_904,
     "69f53ebb063d2f606bdaff7e22e0e2144f28d978d73dc75e6e4293fc5982eab5"),
]
SIZE = sum(f[1] for f in FILES)  # DiT（BF16）の重みの合計。見積もりに使う


def local_dir() -> Path | None:
    """取得済みで、ファイルのサイズが合えば transformer のディレクトリを返す。"""
    from huggingface_hub import snapshot_download
    from huggingface_hub.errors import LocalEntryNotFoundError

    try:
        snap = Path(snapshot_download(REPO, revision=REVISION, allow_patterns=["transformer/*"], local_files_only=True))
    except LocalEntryNotFoundError:
        return None
    ok = (snap / "transformer/config.json").exists() and all(
        (snap / n).exists() and (snap / n).stat().st_size == size for n, size, _ in FILES)
    return snap / "transformer" if ok else None


def sha256(p: Path) -> str:
    h = hashlib.sha256()
    with p.open("rb") as f:
        for chunk in iter(lambda: f.read(16 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def fetch() -> Path:
    from huggingface_hub import snapshot_download

    # 遅い回線では 10 秒（既定）データが届かないことがあるので、待ち時間を長くする
    os.environ.setdefault("HF_HUB_DOWNLOAD_TIMEOUT", "120")
    snap = Path(snapshot_download(REPO, revision=REVISION, allow_patterns=["transformer/*"]))
    for name, size, digest in FILES:
        p = snap / name
        if p.stat().st_size != size or sha256(p) != digest:
            raise SystemExit(f"{name} が配布元の値と合いません（サイズか SHA256）。消してから取り直してください: {p}")
        print(f"{name}: OK", file=sys.stderr)
    return snap / "transformer"


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--check", action="store_true", help="取得はせず、取得済みかだけを確かめる")
    a = p.parse_args()
    d = local_dir() if a.check else fetch()
    if d is None:
        sys.exit(1)
    print(d)


if __name__ == "__main__":
    main()
