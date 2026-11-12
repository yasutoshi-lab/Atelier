"""端末の CPU・RAM・VRAM から、使う GGUF の量子化とオフロード方式を選ぶ。

モデル（DiT の GGUF）は ``MODELS`` の 2 種類から選ぶ。既定は Turbo 版（``DEFAULT_MODEL``）で、
環境変数 ``QWEN_MODEL``（``turbo`` / ``uc``）か ``--model`` で UC 版に切り替えられる。

見積もりは 2026-11-02 の実測（RTX 4090 Laptop 16 GB・RAM 64 GB、Q8_0・te-layer・1024×1024・CFG あり）を基準にする。
選び方は次のとおり。

0. 既定の組み合わせ ``DEFAULT``（Q5_K_M・full-layer）が収まれば、それを選ぶ。参考画像を使う前提の既定で、
   VRAM 16 GB では te-layer だと参考画像あり・CFG > 1.0 が量子化によらず VRAM 不足になり、full-layer の中では
   Q5_K_M が速さと画質の釣り合いが良かった（2026-11-05 の実測、doc/how-it-works.md）。``--local`` では取得済みのときだけ
1. 量子化（BF16 > Q8_0 > Q6_K > Q5_K_M > Q4_K_M > IQ4_XS。UC 版は … > Q4_0）とオフロード方式の全組み合わせについて、
   必要な VRAM と RAM を見積もり、端末に収まるものだけを残す
2. DiT まで層単位で流す ``full-layer`` は毎ステップ転送が入って遅くなる（1024×1024・50 ステップで te-layer の約 1.8 倍）。
   ``none`` か ``te-layer`` で収まる組み合わせがあればそちらを優先し、無いときだけ ``full-layer`` を使う
   （この見積もりは text-to-image の作業領域で、参考画像の分は含まない）
3. その中で画質（量子化の精度）の高いものを選び、同じ量子化なら転送の少ない方式を選ぶ

``full-layer`` は ``plugin/`` の境界揃えパッチ（問題 4）が前提。これが無いと GGUF の Triton カーネルが
``misaligned address`` で落ちる。

標準ライブラリだけで動く（.venv を作る前でも使える）。

使い方::

    python3 scripts/autoconfig.py            # 検出結果・候補・選択を表示
    python3 scripts/autoconfig.py --json     # JSON で出力
    python3 scripts/autoconfig.py --env      # シェル用（MODEL=... QUANT=... GGUF_FILE=... GGUF_PATH=... OFFLOAD=...）
    python3 scripts/autoconfig.py --local    # 取得済み（HF キャッシュにある）量子化の中から選ぶ
    python3 scripts/autoconfig.py --plan     # 選んだ組み合わせで取得が要るもの・容量・空きディスク（シェル用）

環境変数 ``QWEN_QUANT`` / ``QWEN_OFFLOAD`` を設定すると、自動選択より優先する。
IQ3_S 以下（``AUTO_EXCLUDE``）は画質が大きく落ちるので自動では選ばず、``QWEN_QUANT`` で指定したときだけ使う。

環境変数 ``QWEN_TE_QUANT``（Turbo 版のみ。``Q8_0`` など）を設定すると、text encoder も GGUF（``text_encoder/TE-*.gguf``）を使う。
RAM が減る代わりに画質が少し下がり、K-quant の TE では参考画像ありの編集が遅くなる（doc/quant-gguf.md）。既定は BF16 の TE。

GGUF は配布元のリビジョンに固定する（``Model.revision``）。配布元は 2026-11-04 に Turbo 版へ改名・差し替えされ、
``main`` には UC 版のファイルが無い（#5）。Turbo 版も、比較に使ったリビジョンに固定する。サーバーやオフライン生成には ``repo/file.gguf`` ではなく
キャッシュ内のローカルパス（``GGUF_PATH``）を渡し、起動時に Hub へ問い合わせないようにする（#6）。

Pick the GGUF quantization and offload mode that fit this machine.
"""

from __future__ import annotations

import argparse
import json
import os
import platform
import shlex
import shutil
import subprocess
import sys
from dataclasses import asdict, dataclass
from pathlib import Path

GIB = 1024**3
MIB = 1024**2



@dataclass(frozen=True)
class Model:
    """DiT の GGUF の配布元と、そのモデルに合う生成の既定値。"""

    key: str  # QWEN_MODEL・--model で指定する名前
    label: str  # 表示名
    repo: str
    revision: str  # 固定するコミット。配布元がこのコミットを消すと取得できなくなる
    quants: tuple[tuple[str, str, int], ...]  # (名前, ファイル名, バイト数)。上ほど高精度
    steps: int  # 既定のステップ数
    cfg_scale: float  # 既定の true_cfg_scale
    te_quants: tuple[tuple[str, str, int], ...] = ()  # text encoder の GGUF（名前, ファイル名, バイト数）。無ければ BF16 のみ


MODELS: dict[str, Model] = {
    # 少ないステップ向けに調整（蒸留）された版。8 ステップ・CFG 1.0 で仕上がる（doc/turbo-compare.md）。
    # 公式の Qwen/Qwen-Image-2.1-Turbo を本プロジェクトで量子化した GGUF（#81、doc/quant-gguf.md）。
    # 公式と同じく DiT は transformer/、text encoder は text_encoder/ に置いている。サイズは配布しているファイルの値
    "turbo": Model(
        "turbo",
        "Turbo 版",
        "yasutoshi-lab/Qwen-Image-2.1-Turbo-GGUF",
        "90c6664022357237469142d755036250cfa9a81e",
        (
            ("BF16", "transformer/DiT-BF16.gguf", 14_230_279_200),
            ("Q8_0", "transformer/DiT-Q8_0.gguf", 7_687_164_960),
            ("Q6_K", "transformer/DiT-Q6_K.gguf", 5_996_860_448),
            ("Q5_K_M", "transformer/DiT-Q5_K_M.gguf", 5_212_525_600),
            ("Q4_K_M", "transformer/DiT-Q4_K_M.gguf", 4_474_328_096),
            ("IQ4_XS", "transformer/DiT-IQ4_XS.gguf", 3_979_400_224),
            ("IQ3_S", "transformer/DiT-IQ3_S.gguf", 3_270_562_848),
            ("IQ3_XXS", "transformer/DiT-IQ3_XXS.gguf", 2_943_407_136),
            ("IQ2_S", "transformer/DiT-IQ2_S.gguf", 2_507_199_520),
            ("IQ2_XS", "transformer/DiT-IQ2_XS.gguf", 2_289_095_712),
        ),
        8,
        1.0,
        (
            ("BF16", "text_encoder/TE-BF16.gguf", 16_388_045_280),
            ("Q8_0", "text_encoder/TE-Q8_0.gguf", 8_709_519_840),
            ("Q6_K", "text_encoder/TE-Q6_K.gguf", 6_725_900_768),
            ("Q5_K_M", "text_encoder/TE-Q5_K_M.gguf", 5_851_113_952),
            ("Q4_K_M", "text_encoder/TE-Q4_K_M.gguf", 5_027_785_184),
            ("IQ4_XS", "text_encoder/TE-IQ4_XS.gguf", 4_561_840_832),
            ("IQ3_S", "text_encoder/TE-IQ3_S.gguf", 3_789_667_008),
            ("IQ3_XXS", "text_encoder/TE-IQ3_XXS.gguf", 3_369_634_496),
            ("IQ2_S", "text_encoder/TE-IQ2_S.gguf", 2_864_745_152),
            ("IQ2_XS", "text_encoder/TE-IQ2_XS.gguf", 2_696_157_888),
        ),
    ),
    # 旧名のまま指定する（新名 abenzerps/Qwen-Image-2.1-Turbo-Quantized へリダイレクトされる）。
    # キャッシュのディレクトリ名はこの名前から決まるので、取得済みのファイルとも合う。
    # UC 版の GGUF が残っている最後のコミットに固定する。サイズは HF API の値（2026-11-02）
    "uc": Model(
        "uc",
        "UC 版",
        "abenzerps/Qwen-Image-2.1-Uncensored-Quantized",
        "7959e658915f52274897fb573ffeda49de8dc16b",
        (
            ("BF16", "qwen-image-2.1-UC-BF16.gguf", 14_230_272_800),
            ("Q8_0", "qwen-image-2.1-UC-Q8_0.gguf", 7_591_557_920),
            ("Q6_K", "qwen-image-2.1-UC-Q6_K.gguf", 5_876_556_576),
            ("Q5_K_M", "qwen-image-2.1-UC-Q5_K_M.gguf", 5_221_284_640),
            ("Q4_K_M", "qwen-image-2.1-UC-Q4_K_M.gguf", 4_604_558_112),
            ("Q4_0", "qwen-image-2.1-UC-Q4_0.gguf", 4_151_573_280),
        ),
        50,
        4.0,
    ),
}
# 2026-11-08 から Turbo 版を既定にする。UC 版は QWEN_MODEL=uc で使える
DEFAULT_MODEL = "turbo"
# どのモデルかによらない量子化の名前（精度の高い順）
QUANT_NAMES = ["BF16", "Q8_0", "Q6_K", "Q5_K_M", "Q4_K_M", "IQ4_XS", "Q4_0", "IQ3_S", "IQ3_XXS", "IQ2_S", "IQ2_XS"]
# 画質が大きく落ちるので自動では選ばない量子化（QWEN_QUANT で指定すれば使える。doc/quant-gguf.md）
AUTO_EXCLUDE = {"IQ3_S", "IQ3_XXS", "IQ2_S", "IQ2_XS"}


def get_model(key: str | None = None) -> Model:
    """モデルを返す。

    Args:
        key: ``MODELS`` の名前。None か空なら環境変数 ``QWEN_MODEL``、それも無ければ ``DEFAULT_MODEL``。

    Returns:
        Model: モデル。

    Raises:
        SystemExit: 未知の名前の場合。
    """
    key = key or os.environ.get("QWEN_MODEL") or DEFAULT_MODEL
    if key not in MODELS:
        sys.exit(f"未知のモデル: {key}（{' / '.join(MODELS)}）")
    return MODELS[key]


# この環境で起動できない量子化と理由（名前 → 理由）。自動選択・Web UI の選択肢から外し、明示的に指定されたら起動前に止める。
# Q5_K_M・Q4_K_M は q・k と v で量子化方式が混在してウォームアップで落ちていたが、plugin/ のパッチ（問題 5）で直した（#8）
UNSUPPORTED: dict[str, str] = {}
# 量子化・オフロードとも auto のときに最初に試す組み合わせ（参考画像を使う前提）。収まらなければ見積もりで選ぶ
DEFAULT = ("Q5_K_M", "full-layer")
# 速い順。none=全部 GPU、te-layer=text encoder を層単位で CPU から流す（DiT は GPU に常駐）、
# full-layer=DiT も層単位で流す（ほかで収まらないときだけ選ぶ）
MODES = ["none", "te-layer", "full-layer"]
MODE_OFFLOAD_CONFIG = {
    "none": None,
    "te-layer": {"mode": "layer", "components": ["text_encoder"]},
    "full-layer": {"mode": "layer", "components": ["dit", "text_encoder"]},
}

# --- 部品のサイズ（バイト） ---------------------------------------------------
TE_TOTAL = 17_534_409_013        # text encoder（BF16）全体
TE_LAYERS = 14_710_000_000       # うち層単位で CPU に置く部分（言語モデル 36 層 13.89 GB＋画像 27 層 0.82 GB）
TE_REST = TE_TOTAL - TE_LAYERS   # 埋め込み・LM head など、GPU に残る部分
DIT_NONBLOCK = 176_000_000       # DiT の層以外（GGUF でも BF16 のまま）
DIT_BLOCKS = 32                  # DiT の層数
VAE = 1_350_989_512

# --- 実測から決めた係数 --------------------------------------------------------
# te-layer・Q8_0 の VRAM ピーク 14,077 MiB から常駐分（DiT＋TE_REST＋VAE）を引いた残り。
# 活性化・作業領域・CUDA コンテキスト・他プロセス分を含む（1024×1024・CFG あり）
WORKSPACE = 2_862 * MIB
VRAM_MARGIN = 512 * MIB
# RAM: プロセス（1.6 GB）と、text encoder の層以外の共有メモリ（約 4.6 GB）を合わせた基礎分。
# 実測は te-layer のみで、ほかの方式は推定
RAM_BASE = int(6.5 * GIB)
RAM_HEADROOM = 4 * GIB           # OS・ページキャッシュ用の余裕
# full-layer の RAM 実測（Q8_0・1024×1024、プロセス＋共有メモリ 29.8 GiB）が、上の積み上げより 2.7 GiB 多かった分の補正
RAM_FULL_LAYER_EXTRA = 3 * GIB


@dataclass
class Machine:
    """検出した端末の情報。"""

    cpu: str
    cpu_cores: int
    arch: str
    ram_bytes: int
    gpu_name: str
    vram_bytes: int
    compute_capability: str


@dataclass
class Candidate:
    """量子化とオフロード方式の 1 組と、その見積もり。"""

    model: str
    quant: str
    gguf_file: str
    offload: str
    vram_bytes: int
    ram_bytes: int
    fits: bool


def hf_hub_cache() -> Path:
    """HuggingFace のキャッシュディレクトリを返す（``huggingface_hub`` と同じ環境変数の順で決める）。"""
    if os.environ.get("HF_HUB_CACHE"):
        return Path(os.environ["HF_HUB_CACHE"]).expanduser()
    if os.environ.get("HF_HOME"):
        return Path(os.environ["HF_HOME"]).expanduser() / "hub"
    xdg = os.environ.get("XDG_CACHE_HOME") or "~/.cache"
    return Path(xdg).expanduser() / "huggingface" / "hub"


def gguf_snapshot(model: str | None = None) -> Path:
    """固定したリビジョンの GGUF が入るキャッシュ内のディレクトリを返す（存在するとは限らない）。

    Args:
        model: ``MODELS`` の名前（None で既定）。
    """
    m = get_model(model)
    return hf_hub_cache() / f"models--{m.repo.replace('/', '--')}" / "snapshots" / m.revision


def local_gguf(gguf_file: str, model: str | None = None) -> Path | None:
    """取得済みの GGUF のパスを返す。

    Args:
        gguf_file: ``Model.quants`` のファイル名。
        model: ``MODELS`` の名前（None で既定）。

    Returns:
        Path | None: キャッシュにあればそのパス。無ければ None。
    """
    path = gguf_snapshot(model) / gguf_file
    return path if path.is_file() else None


def local_quants(model: str | None = None) -> list[str]:
    """取得済みで、この環境で起動できる量子化の名前を、精度の高い順に返す（``UNSUPPORTED`` は除く）。

    Args:
        model: ``MODELS`` の名前（None で既定）。
    """
    m = get_model(model)
    return [q for q, fname, _ in m.quants if q not in UNSUPPORTED and local_gguf(fname, m.key)]


def download_hint(quant: str, model: str | None = None) -> str:
    """量子化を取得するコマンドの案内を返す。"""
    return f"QWEN_MODEL={get_model(model).key} QWEN_QUANT={quant} scripts/download.sh で取得してください"


def te_quant_choice(model: str | None = None, te_quant: str | None = None) -> tuple[str, str, int] | None:
    """text encoder の GGUF の指定（``QWEN_TE_QUANT``）を確かめて返す。

    Args:
        model: ``MODELS`` の名前（None で既定）。
        te_quant: 量子化の名前。None なら環境変数 ``QWEN_TE_QUANT``。空か ``BF16-safetensors`` なら GGUF を使わない。

    Returns:
        tuple | None: (名前, ファイル名, バイト数)。GGUF を使わないなら None。

    Raises:
        SystemExit: そのモデルに text encoder の GGUF が無い、または未知の量子化の場合。
    """
    m = get_model(model)
    name = (os.environ.get("QWEN_TE_QUANT", "") if te_quant is None else te_quant).strip()
    if name in ("", "BF16-safetensors"):
        return None
    if not m.te_quants:
        sys.exit(f"{m.label}には text encoder の GGUF がありません（QWEN_TE_QUANT を外してください）")
    for t in m.te_quants:
        if t[0] == name:
            return t
    sys.exit(f"{m.label}に無い text encoder の量子化: {name}（{' / '.join(t[0] for t in m.te_quants)}）")


def _cpu_name() -> str:
    """CPU の型番を返す（取れなければ ``platform.processor()``）。"""
    try:
        with open("/proc/cpuinfo", encoding="utf-8") as f:
            for line in f:
                if line.startswith(("model name", "Model")):
                    return line.split(":", 1)[1].strip()
    except OSError:
        pass
    return platform.processor() or "unknown"


def _ram_bytes() -> int:
    """物理メモリの総量（バイト）を返す。

    Raises:
        RuntimeError: /proc/meminfo を読めない場合。
    """
    with open("/proc/meminfo", encoding="utf-8") as f:
        for line in f:
            if line.startswith("MemTotal:"):
                return int(line.split()[1]) * 1024
    raise RuntimeError("/proc/meminfo から MemTotal を読めません")


TOOLKIT_NOTE = "CUDA Toolkit は不要（CUDA ランタイムは .venv に入る）。必要なのは NVIDIA ドライバだけ。"


class DeviceNotFoundError(RuntimeError):
    """GPU デバイスを検出できなかったときの例外。メッセージに原因と対処を含める。"""


def _nvidia_on_pci() -> bool | None:
    """PCI バス上に NVIDIA のデバイスがあるかを返す（調べられなければ ``None``）。"""
    root = "/sys/bus/pci/devices"
    try:
        for dev in os.listdir(root):
            with open(os.path.join(root, dev, "vendor"), encoding="ascii") as f:
                vendor = f.read().strip()
            with open(os.path.join(root, dev, "class"), encoding="ascii") as f:
                cls = f.read().strip()
            # 0x10de = NVIDIA、class 0x03xxxx = ディスプレイ／3D コントローラ
            if vendor == "0x10de" and cls.startswith("0x03"):
                return True
        return False
    except OSError:
        return None


def _gpu() -> tuple[str, int, str]:
    """使う GPU（CUDA_VISIBLE_DEVICES の先頭、なければ 0 番）の名前・VRAM・compute capability を返す。

    Raises:
        DeviceNotFoundError: ドライバが無い・ドライバと通信できない・GPU が見えない場合。
    """
    if not shutil.which("nvidia-smi"):
        if _nvidia_on_pci():
            raise DeviceNotFoundError(
                "NVIDIA GPU はありますが、NVIDIA ドライバがインストールされていないため使えません"
                f"（nvidia-smi が見つかりません）。ドライバを入れてから再実行してください。{TOOLKIT_NOTE}"
            )
        raise DeviceNotFoundError(
            "GPU デバイスが検出できませんでした。NVIDIA GPU と NVIDIA ドライバが必要です"
            f"（nvidia-smi が見つからず、PCI にも NVIDIA のデバイスがありません）。{TOOLKIT_NOTE}"
        )
    query = ["nvidia-smi", "--query-gpu=index,uuid,name,memory.total,compute_cap", "--format=csv,noheader,nounits"]
    try:
        res = subprocess.run(query, capture_output=True, text=True, timeout=30)
    except (OSError, subprocess.TimeoutExpired) as e:
        raise DeviceNotFoundError(f"GPU デバイスが検出できませんでした（nvidia-smi を実行できません: {e}）") from e
    if res.returncode != 0:
        detail = (res.stdout + res.stderr).strip().splitlines()
        raise DeviceNotFoundError(
            "GPU デバイスが検出できませんでした。NVIDIA ドライバと通信できません"
            "（ドライバが読み込まれていない、更新後に再起動していない、などが考えられます）。"
            f" nvidia-smi: {detail[0] if detail else '出力なし'}"
        )
    rows = [[c.strip() for c in line.split(",")] for line in res.stdout.strip().splitlines() if line.strip()]
    if not rows:
        raise DeviceNotFoundError("GPU デバイスが検出できませんでした（ドライバは動いていますが、GPU が 1 枚も見えません）")
    visible = os.environ.get("CUDA_VISIBLE_DEVICES")
    if visible is not None:
        first = visible.split(",")[0].strip()
        match = [row for row in rows if first in (row[0], row[1])]
        if not match:
            raise DeviceNotFoundError(
                f"GPU デバイスが検出できませんでした（CUDA_VISIBLE_DEVICES={visible!r} に当てはまる GPU がありません）"
            )
        rows = match
    pick = rows[0]
    return pick[2], int(float(pick[3])) * MIB, pick[4]


def gpu_count() -> int:
    """見えている NVIDIA GPU の枚数（CUDA_VISIBLE_DEVICES で絞っていればその数）。数えられなければ 0。"""
    visible = os.environ.get("CUDA_VISIBLE_DEVICES")
    if visible is not None:
        return len([v for v in visible.split(",") if v.strip()])
    try:
        res = subprocess.run(["nvidia-smi", "--query-gpu=index", "--format=csv,noheader"],
                             capture_output=True, text=True, timeout=30)
    except (OSError, subprocess.TimeoutExpired):
        return 0
    return len([ln for ln in res.stdout.splitlines() if ln.strip()]) if res.returncode == 0 else 0


def detect() -> Machine:
    """端末の CPU・RAM・GPU を検出する。

    Returns:
        Machine: 検出結果。

    Raises:
        DeviceNotFoundError: GPU デバイスを検出できない場合。
        RuntimeError: RAM の総量を読めない場合。
    """
    name, vram, cc = _gpu()
    return Machine(
        cpu=_cpu_name(),
        cpu_cores=os.cpu_count() or 1,
        arch=platform.machine(),
        ram_bytes=_ram_bytes(),
        gpu_name=name,
        vram_bytes=vram,
        compute_capability=cc,
    )


def estimate(dit_bytes: int, mode: str) -> tuple[int, int]:
    """1 組の量子化・オフロード方式に必要な VRAM と RAM（バイト）を見積もる。

    Args:
        dit_bytes: DiT（GGUF ファイル）のサイズ。
        mode: ``MODES`` のいずれか。

    Returns:
        tuple[int, int]: 必要な VRAM と RAM。

    Raises:
        ValueError: 未知のオフロード方式の場合。
    """
    block = (dit_bytes - DIT_NONBLOCK) // DIT_BLOCKS
    if mode == "none":
        vram = dit_bytes + TE_TOTAL + VAE + WORKSPACE
        ram_offloaded = 0
    elif mode == "te-layer":
        vram = dit_bytes + TE_REST + VAE + WORKSPACE
        ram_offloaded = TE_LAYERS
    elif mode == "full-layer":
        # 常駐するのは DiT の層以外と、転送中・次の層の 2 層分。Q8_0・1024×1024 の実測 VRAM ピークは 6,561 MiB で、
        # この式（作業領域は te-layer の値を流用）は約 1.4 GiB 大きめに出る
        vram = DIT_NONBLOCK + 2 * block + TE_REST + VAE + WORKSPACE
        ram_offloaded = TE_LAYERS + (dit_bytes - DIT_NONBLOCK) + RAM_FULL_LAYER_EXTRA
    else:
        raise ValueError(f"未知のオフロード方式: {mode}")
    return vram + VRAM_MARGIN, RAM_BASE + ram_offloaded + RAM_HEADROOM


def candidates(machine: Machine, model: str | None = None) -> list[Candidate]:
    """全組み合わせの見積もりを返す（精度の高い順・速い順）。

    Args:
        machine: ``detect`` の戻り値。
        model: ``MODELS`` の名前（None で既定）。
    """
    m = get_model(model)
    out = []
    for quant, fname, size in m.quants:
        for mode in MODES:
            vram, ram = estimate(size, mode)
            fits = vram <= machine.vram_bytes and ram <= machine.ram_bytes
            out.append(Candidate(m.key, quant, fname, mode, vram, ram, fits))
    return out


def choose(
    machine: Machine,
    quant: str | None = None,
    offload: str | None = None,
    *,
    local_only: bool = False,
    model: str | None = None,
) -> Candidate:
    """端末に合う組み合わせを選ぶ。``quant`` / ``offload`` を指定すると、その条件の中から選ぶ。

    どちらも指定しないときは、``DEFAULT`` が収まれば（``local_only`` なら取得済みなら）それを選ぶ。

    Args:
        machine: ``detect`` の戻り値。
        quant: 量子化の指定（``None`` または ``"auto"`` で自動）。
        offload: オフロード方式の指定（``None`` または ``"auto"`` で自動）。
        local_only: True なら取得済み（キャッシュにある）量子化だけから選ぶ。
        model: ``MODELS`` の名前（None なら ``QWEN_MODEL``、それも無ければ ``DEFAULT_MODEL``）。

    Returns:
        Candidate: 選んだ組み合わせ。両方を指定した場合は、収まらなくてもその組を返す（``fits`` で判別）。

    Raises:
        SystemExit: 指定が不正、収まる組み合わせが無い、または ``local_only`` で使える GGUF が無い場合。
    """
    m = get_model(model)
    quant = None if quant in (None, "", "auto") else quant
    offload = None if offload in (None, "", "auto") else offload
    names = [q[0] for q in m.quants]
    if quant is not None and quant not in names:
        sys.exit(f"{m.label}に無い量子化: {quant}（{' / '.join(names)}）")
    if offload is not None and offload not in MODES:
        sys.exit(f"未知のオフロード方式: {offload}（{' / '.join(MODES)}）")
    if quant in UNSUPPORTED:
        sys.exit(f"{quant} はこの環境では使えません: {UNSUPPORTED[quant]}")

    pool = [
        c
        for c in candidates(machine, m.key)
        if c.quant not in UNSUPPORTED
        and (quant is None or c.quant == quant)
        and (quant is not None or c.quant not in AUTO_EXCLUDE)
        and (offload is None or c.offload == offload)
    ]
    if local_only:
        have = local_quants(m.key)
        snap = gguf_snapshot(m.key)
        if quant is not None and quant not in have:
            sys.exit(f"{m.label}の {quant} の GGUF がキャッシュにありません（{snap}）。{download_hint(quant, m.key)}")
        if not have:
            sys.exit(
                f"{m.label}の GGUF がキャッシュに 1 つもありません（{snap}）。"
                f"QWEN_MODEL={m.key} scripts/download.sh で取得してください"
            )
        pool = [c for c in pool if c.quant in have]
    if quant is not None and offload is not None:
        return pool[0]
    fitting = [c for c in pool if c.fits]
    if quant is None and offload is None:
        default = [c for c in fitting if (c.quant, c.offload) == DEFAULT]
        if default:
            return default[0]
    preferred = [c for c in fitting if c.offload != "full-layer"]
    for group in (preferred, fitting):
        if group:
            # pool は精度の高い順・速い順に並んでいるので、先頭が最良
            return group[0]
    scope = f"取得済みの量子化（{' / '.join(local_quants(m.key))}）に" if local_only else ""
    sys.exit(
        f"この端末に収まる組み合わせが{scope}ありません"
        f"（VRAM {fmt(machine.vram_bytes)} / RAM {fmt(machine.ram_bytes)}）。"
        "python3 scripts/autoconfig.py で見積もりを確認してください"
    )


def fmt(n: int) -> str:
    """バイト数を GiB 表記にする。"""
    return f"{n / GIB:.1f} GiB"


def detect_or_exit() -> Machine:
    """``detect`` を呼び、GPU を検出できなければ原因を表示して終了する（終了コード 1）。

    Returns:
        Machine: 検出結果。

    Raises:
        SystemExit: GPU デバイスを検出できない場合。
    """
    try:
        return detect()
    except DeviceNotFoundError as e:
        sys.exit(f"エラー: {e}")


BASE_REPO = "Qwen/Qwen-Image-2.1"
# ベースモデルから取得するもの（BF16 の DiT と画像を除く）。HF API で大きさを取れないときの目安（text encoder・VAE・設定類）
BASE_IGNORE = ["transformer/*.safetensors", "assets/*"]
BASE_BYTES_FALLBACK = TE_TOTAL + VAE + 50 * MIB


def base_is_local() -> bool:
    """ベースモデル（text encoder・VAE など）を取得済みか（``serve.sh`` と同じ条件で HF キャッシュを見る）。"""
    try:
        from huggingface_hub import snapshot_download

        snapshot_download(BASE_REPO, ignore_patterns=BASE_IGNORE, local_files_only=True)
    except Exception:  # noqa: BLE001  未取得・不完全なキャッシュはどれも「要取得」
        return False
    return True


def base_bytes() -> int:
    """ベースモデルの取得する分の大きさ。HF API で数え、取れなければ目安を返す。"""
    import fnmatch

    try:
        from huggingface_hub import HfApi

        info = HfApi().model_info(BASE_REPO, files_metadata=True, timeout=15)
        return sum(
            f.size or 0
            for f in info.siblings or []
            if not any(fnmatch.fnmatch(f.rfilename, pat) for pat in BASE_IGNORE)
        )
    except Exception:  # noqa: BLE001  オフラインなど
        return BASE_BYTES_FALLBACK


def hf_cache_dir() -> Path:
    """HF キャッシュの場所（``HF_HUB_CACHE``・``HF_HOME`` を反映）。"""
    from huggingface_hub import constants

    return Path(constants.HF_HUB_CACHE)


def download_plan(pick: Candidate, model: Model) -> dict[str, int | str]:
    """選んだ組み合わせで、取得が要るものとその大きさ、キャッシュの置き場所の空きを返す。

    Args:
        pick: 選んだ組み合わせ。
        model: そのモデル。

    Returns:
        dict: ``gguf_needed``・``gguf_bytes``・``base_needed``・``base_bytes``・``free_bytes``・``cache_dir``。
    """
    gguf_needed = local_gguf(pick.gguf_file, model.key) is None
    gguf_size = next(size for q, f, size in model.quants if f == pick.gguf_file)
    te = te_quant_choice(model.key)
    if te and local_gguf(te[1], model.key) is None:
        gguf_needed = True
        gguf_size += te[2]
    base_needed = not base_is_local()
    cache = hf_cache_dir()
    probe = cache
    while not probe.exists() and probe != probe.parent:
        probe = probe.parent
    return {
        "gguf_needed": int(gguf_needed),
        "gguf_bytes": gguf_size if gguf_needed else 0,
        "base_needed": int(base_needed),
        "base_bytes": base_bytes() if base_needed else 0,
        "free_bytes": shutil.disk_usage(probe).free,
        "cache_dir": str(cache),
    }


def main() -> None:
    """検出結果と選択を表示する。

    Raises:
        SystemExit: 選べる組み合わせが無い場合など。
    """
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument(
        "--model",
        default=os.environ.get("QWEN_MODEL") or DEFAULT_MODEL,
        choices=list(MODELS),
        help=f"モデル（既定は {DEFAULT_MODEL}。環境変数 QWEN_MODEL でも指定できる）",
    )
    p.add_argument("--quant", default=os.environ.get("QWEN_QUANT"), help="量子化を固定する（既定は自動）")
    p.add_argument("--offload", default=os.environ.get("QWEN_OFFLOAD"), help="オフロード方式を固定する（既定は自動）")
    p.add_argument("--local", action="store_true", help="取得済み（HF キャッシュにある）量子化の中から選ぶ")
    g = p.add_mutually_exclusive_group()
    g.add_argument("--json", action="store_true", help="JSON で出力する")
    g.add_argument("--env", action="store_true", help="シェルで eval できる形で出力する")
    g.add_argument("--plan", action="store_true", help="取得が要るもの・大きさ・空きディスクを、シェルで eval できる形で出力する")
    args = p.parse_args()

    machine = detect_or_exit()
    pick = choose(machine, args.quant, args.offload, local_only=args.local, model=args.model)
    model = MODELS[pick.model]
    path = local_gguf(pick.gguf_file, pick.model)
    te = te_quant_choice(model.key)
    te_path = local_gguf(te[1], model.key) if te else None
    if te and args.local and te_path is None:
        sys.exit(f"text encoder の {te[0]} の GGUF がキャッシュにありません（{gguf_snapshot(model.key)}）。"
                 f"QWEN_TE_QUANT={te[0]} scripts/download.sh で取得してください")
    if args.plan:
        for k, v in download_plan(pick, model).items():
            print(f"PLAN_{k.upper()}={shlex.quote(str(v))}")
        print(f"PLAN_QUANT={pick.quant}")
        print(f"PLAN_OFFLOAD={pick.offload}")
        print(f"PLAN_GGUF_FILE={pick.gguf_file}")
        return
    if args.env:
        print(f"MODEL={model.key}")
        print(f"GGUF_REPO={model.repo}")
        print(f"GGUF_REVISION={model.revision}")
        print(f"QUANT={pick.quant}")
        print(f"GGUF_FILE={pick.gguf_file}")
        print(f"GGUF_PATH={shlex.quote(str(path)) if path else ''}")
        print(f"OFFLOAD={pick.offload}")
        print(f"TE_QUANT={te[0] if te else ''}")
        print(f"TE_GGUF_FILE={te[1] if te else ''}")
        print(f"TE_GGUF_PATH={shlex.quote(str(te_path)) if te_path else ''}")
        cfg = MODE_OFFLOAD_CONFIG[pick.offload]
        print(f"OFFLOAD_CONFIG='{json.dumps(cfg) if cfg else ''}'")
        return
    if args.json:
        print(json.dumps({"machine": asdict(machine), "choice": asdict(pick), "gguf_path": str(path) if path else None,
                          "offload_config": MODE_OFFLOAD_CONFIG[pick.offload]}, ensure_ascii=False, indent=2))
        return

    print(f"CPU : {machine.cpu}（{machine.cpu_cores} スレッド, {machine.arch}）")
    print(f"RAM : {fmt(machine.ram_bytes)}")
    print(f"GPU : {machine.gpu_name}（VRAM {fmt(machine.vram_bytes)}, compute capability {machine.compute_capability}）")
    if (n := gpu_count()) > 1:
        # 複数枚の並列化（--usp 2 など）は、worker ごとに text encoder などの重みを RAM に持つので、RAM を約 2 倍使う。
        # RTX 3060 12 GB×2・RAM 46.9 GiB では、どの並列化もロード中に RAM が足りなくなった（2026-11-10）
        print(f"      GPU は {n} 枚見えています。サーバーが使うのは 1 枚目だけで、上の見積もりも 1 枚分です"
              "（複数枚で並列化するときの注意は doc/setup.md「GPU が複数あるとき」）")
    print(f"モデル: {model.label}（{model.repo}@{model.revision[:7]}、既定 {model.steps} ステップ・CFG {model.cfg_scale}）")
    print()
    have = local_quants(model.key)
    print(f"{'量子化':<8}{'オフロード':<12}{'VRAM 見積':>11}{'RAM 見積':>11}  取得済  判定")
    for c in candidates(machine, model.key):
        mark = "選択" if (c.quant, c.offload) == (pick.quant, pick.offload) else ("収まる" if c.fits else "-")
        got = "○" if c.quant in have else ("×" if c.quant in UNSUPPORTED else "-")
        print(f"{c.quant:<8}{c.offload:<12}{fmt(c.vram_bytes):>11}{fmt(c.ram_bytes):>11}  {got:^6}  {mark}")
    print()
    for q, why in UNSUPPORTED.items():
        print(f"× {q}: {why}")
    for q in sorted(AUTO_EXCLUDE & {c[0] for c in model.quants}, key=QUANT_NAMES.index):
        print(f"△ {q}: 画質が大きく落ちるので自動では選びません（QWEN_QUANT={q} で指定できます）")
    print(f"→ {pick.quant} / {pick.offload}（{pick.gguf_file}）" + ("" if pick.fits else "  ※ 見積もりでは収まらない"))
    if te:
        print(f"  text encoder: {te[0]}（{te[1]}）" + ("" if te_path else "  未取得"))
    print(f"  GGUF: {path}" if path else f"  GGUF: 未取得。{download_hint(pick.quant, model.key)}")


if __name__ == "__main__":
    main()
