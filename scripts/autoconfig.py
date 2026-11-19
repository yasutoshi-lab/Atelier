"""端末の CPU・RAM・VRAM から、使う GGUF の量子化とオフロード方式を選ぶ。

モデル種別（``MODEL_TYPES``）は ``--model-type``（環境変数 ``ATELIER_MODEL_TYPE``）で選ぶ（#136）。

| モデル種別 | モデル | 版（``--model``） |
|---|---|---|
| ``qwen``（既定） | Qwen-Image-2.1 | ``turbo``（既定。``yasutoshi-lab/Qwen-Image-2.1-Turbo-GGUF``）・``uc`` |
| ``minimax`` | MiniMax-H3-Image | ``h3``（``yasutoshi-lab/MiniMax-H3-Image-GGUF``） |
| ``minimax-video`` | MiniMax-H3（動画＋音声） | ``h3v``（``yasutoshi-lab/MiniMax-H3-GGUF``。#160） |

qwen の版は、環境変数 ``QWEN_MODEL``（``turbo`` / ``uc``）か ``--model`` で切り替えられる。
見積もりに使う部品の大きさと係数、画質の表、ベースモデルはモデル種別ごとに持つ（``ModelType``）。
MiniMax-H3-Image の係数は、full-layer の RAM を #95 の実測（RTX 3060 12GB・RAM 48GB）に合わせた。ほかは実測前の仮の値。

DiT の量子化・text encoder（TE）の量子化・オフロード方式の組み合わせごとに、必要な VRAM と RAM を見積もり、
``--mode``（環境変数 ``QWEN_MODE``）の予算に収まるものの中から、画質のもっとも高いものを選ぶ（#103）。

| モード | RAM の予算 | VRAM の予算 | ねらい |
|---|---|---|---|
| ``accuracy`` | 総容量の 92% | 総容量の 97% | 生成品質を重視する。端末の資源をほぼすべて使う |
| ``balance``（既定） | 総容量の 60% | 総容量の 97% | RAM の消費を抑え、ほかの作業もできるようにする |

予算は総容量の割合で決める。総容量が基準（cgroup の上限が無いか、物理メモリより大きい）のときは、OS の分として
``RAM_OS_RESERVE``（3 GiB）を必ず残す（#131）。選び方は次のとおり。

1. 予算に収まる組み合わせだけを残す。TE の IQ3_XXS 以下・GGUF の BF16（``AUTO_TE`` に無いもの）は自動では選ばない。
   DiT の IQ3_S 以下（``AUTO_EXCLUDE``）は、ほかに収まる組が無いときだけ選ぶ（#131）
2. 段 A（DiT が Q6_K 以上、TE が IQ4_XS 以上）を先に、段 B（それ以外）を後にする。メモリを減らすときは TE を先に削り、
   DiT は Q6_K 以上に残すほうが画質を保ちやすいため（doc/quant-gguf.md。IQ3 以下では DiT 側の低下が大きく、
   参考画像の編集ではどの量子化でも DiT 側の低下が大きい）
3. 同じ段の中では、推定の画質（``quality``。生成の PSNR）の高い順。同じなら速いオフロード方式（none > te-layer > full-layer）

ロードに失敗したときの 1 段下の組（``fallback``。setup.sh が使う。#104）は、この順で次の組のうち、見積もりの RAM・VRAM が
どちらも失敗した組以下で、少なくとも片方が少ないもの。

見積もりの係数は、RTX 4090 Laptop（VRAM 16 GB・RAM 64 GB）の te-layer・full-layer の実測と、doc/quant-gguf.md の
RTX 3060 12 GB・full-layer の 28 構成の実測から決めている（``estimate``）。te-layer の RAM には、#106 のベンチで
見積もりより多かった分（最大 2.3 GiB）を見込む。参考画像の作業領域は none・te-layer の VRAM にだけ見込む。

``full-layer`` は ``plugin/`` の境界揃えパッチ（問題 4）が前提。これが無いと GGUF の Triton カーネルが
``misaligned address`` で落ちる。

標準ライブラリだけで動く（.venv を作る前でも使える）。

使い方::

    python3 scripts/autoconfig.py            # 検出結果・予算・候補・選択を表示（--mode accuracy|balance）
    python3 scripts/autoconfig.py --json     # JSON で出力
    python3 scripts/autoconfig.py --env      # シェル用（MODEL=... QUANT=... GGUF_FILE=... GGUF_PATH=... OFFLOAD=...）
    python3 scripts/autoconfig.py --local    # 取得済み（HF キャッシュにある）量子化の中から選ぶ
    python3 scripts/autoconfig.py --plan     # 選んだ組み合わせで取得が要るもの・容量・空きディスク（シェル用）

環境変数 ``QWEN_QUANT``（DiT）・``QWEN_TE_QUANT``（TE）・``QWEN_OFFLOAD`` で固定すると、固定していない部分だけを選ぶ。
固定した組み合わせでも予算に収まらなければ止める（終了コード 1）。別の量子化に落としてやり直すことはしない（#104 で検討）。
``QWEN_TE_QUANT`` は TE の GGUF の量子化（Turbo 版のみ。``BF16``・``Q8_0`` など）。UC 版の TE はいつもベースモデルの
BF16（safetensors。``BF16-safetensors``）。Turbo 版で ``BF16-safetensors`` を指定すると、GGUF の ``BF16`` として扱う。

Turbo 版は、重み（DiT・TE・TE のビジョン部 ``mmproj-F16.gguf``・VAE）をすべて GGUF のリポジトリから読む。
ベースモデル（Qwen/Qwen-Image-2.1）から取るのは設定類（processor・scheduler・各 config、約 16 MB）だけ（``base_ignore``）。
サーバーに渡すパイプラインのディレクトリは、ベースモデルの設定類と GGUF のリポジトリの VAE を並べて作る（``pipeline_dir``）。

GGUF は配布元のリビジョンに固定する（``Model.revision``）。配布元は 2026-11-04 に Turbo 版へ改名・差し替えされ、
``main`` には UC 版のファイルが無い（#5）。Turbo 版も、比較に使ったリビジョンに固定する。サーバーやオフライン生成には ``repo/file.gguf`` ではなく
キャッシュ内のローカルパス（``GGUF_PATH``）を渡し、起動時に Hub へ問い合わせないようにする（#6）。

Pick the GGUF quantization and offload mode that fit this machine.
"""

from __future__ import annotations

import argparse
import json
import math
import os
import platform
import shlex
import shutil
import subprocess
import sys
import time
from dataclasses import asdict, dataclass, replace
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
    # TE・VAE も GGUF のリポジトリから読むときに要る、量子化によらないファイル（ファイル名, バイト数）。
    # 空なら TE（safetensors）と VAE はベースモデルから読む
    shared_files: tuple[tuple[str, int], ...] = ()
    model_type: str = "qwen"  # MODEL_TYPES の名前（--model-type・ATELIER_MODEL_TYPE。#136）
    # 画質の表（ModelType.gen_psnr_by_*）がこの版で測ったものか。False なら DiT の精度の順位で並べる（UC 版）
    measured_quality: bool = True
    # TE の残層（tail の GGUF。TE の量子化の名前, ファイル名, バイト数）。TE の GGUF を層を切って作った版（H3）で、
    # 読むと説明文・翻訳が使える（#153）。無ければ空
    te_tails: tuple[tuple[str, str, int], ...] = ()


# TE のビジョン部（llama.cpp の mmproj。F16）。plugin の te_gguf.py が TE の GGUF と同じディレクトリから読む
MMPROJ_FILE = "text_encoder/mmproj-F16.gguf"
# MiniMax-H3（動画）の動画の VAE の重み（F32）。パイプラインの video_vae/source/model.safetensors にリンクする（#160）
VIDEO_VAE_FILE = "vae/source/model.safetensors"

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
        (
            (MMPROJ_FILE, 1_159_030_080),
            ("vae/config.json", 2_172),
            ("vae/diffusion_pytorch_model.safetensors", 675_508_656),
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
        measured_quality=False,
    ),
    # MiniMax-H3-Image（#88）。公式の MiniMaxAI/MiniMax-H3-Image を本プロジェクトで量子化した GGUF（#89）。
    # DiT は AdaLN を 7 時刻の表にし、qkv を sd.cpp の並びにしてある。TE は Qwen3-VL-32B を 50 層に切ったもの。
    # 切った層 50〜63 は text_encoder_tail/ にあり（#153）、読むと説明文・翻訳が使える。リビジョン 2d29043 で足した
    # （それより前の d81200f と、text_encoder/ ほかのファイルは同じ）。
    # 6 ステップで CFG を使わない（サンプリングの時刻が決まっているので、ステップ数は変えられない）。サイズは配布しているファイルの値
    "h3": Model(
        "h3",
        "MiniMax-H3-Image",
        "yasutoshi-lab/MiniMax-H3-Image-GGUF",
        "2d29043e58d98f62c4189ee3543912fd9a5b04fe",
        (
            ("BF16", "transformer/DiT-BF16.gguf", 40_321_924_032),
            ("Q8_0", "transformer/DiT-Q8_0.gguf", 21_536_029_632),
            ("Q6_K", "transformer/DiT-Q6_K.gguf", 16_683_006_912),
            ("Q5_K_M", "transformer/DiT-Q5_K_M.gguf", 15_075_969_984),
            ("Q4_K_M", "transformer/DiT-Q4_K_M.gguf", 12_765_064_128),
            ("IQ4_XS", "transformer/DiT-IQ4_XS.gguf", 10_890_689_472),
            ("IQ3_S", "transformer/DiT-IQ3_S.gguf", 8_855_550_912),
            ("IQ3_XXS", "transformer/DiT-IQ3_XXS.gguf", 7_916_256_192),
            ("IQ2_S", "transformer/DiT-IQ2_S.gguf", 6_663_863_232),
            ("IQ2_XS", "transformer/DiT-IQ2_XS.gguf", 6_037_666_752),
        ),
        6,
        1.0,
        (
            ("BF16", "text_encoder/TE-BF16.gguf", 51_878_519_904),
            ("Q8_0", "text_encoder/TE-Q8_0.gguf", 27_564_254_304),
            ("Q6_K", "text_encoder/TE-Q6_K.gguf", 21_283_069_024),
            ("Q5_K_M", "text_encoder/TE-Q5_K_M.gguf", 18_394_472_544),
            ("Q4_K_M", "text_encoder/TE-Q4_K_M.gguf", 15_675_793_504),
            ("IQ4_XS", "text_encoder/TE-IQ4_XS.gguf", 14_051_995_968),
            ("IQ3_S", "text_encoder/TE-IQ3_S.gguf", 11_490_813_248),
            ("IQ3_XXS", "text_encoder/TE-IQ3_XXS.gguf", 10_207_848_768),
            ("IQ2_S", "text_encoder/TE-IQ2_S.gguf", 8_401_512_768),
            ("IQ2_XS", "text_encoder/TE-IQ2_XS.gguf", 7_947_722_048),
        ),
        (
            (MMPROJ_FILE, 1_196_794_912),
            ("vae/config.json", 1_826),
            ("vae/diffusion_pytorch_model.safetensors", 2_336_964_672),
        ),
        model_type="minimax",
        te_tails=(
            ("BF16", "text_encoder_tail/TE-BF16-tail.gguf", 13_653_056_864),
            ("Q8_0", "text_encoder_tail/TE-Q8_0-tail.gguf", 7_253_466_464),
            ("Q6_K", "text_encoder_tail/TE-Q6_K-tail.gguf", 5_600_238_944),
            ("Q5_K_M", "text_encoder_tail/TE-Q5_K_M-tail.gguf", 4_874_673_504),
            ("Q4_K_M", "text_encoder_tail/TE-Q4_K_M-tail.gguf", 4_191_788_384),
            ("IQ4_XS", "text_encoder_tail/TE-IQ4_XS-tail.gguf", 3_638_500_704),
            ("IQ3_S", "text_encoder_tail/TE-IQ3_S-tail.gguf", 2_943_491_424),
            ("IQ3_XXS", "text_encoder_tail/TE-IQ3_XXS-tail.gguf", 2_613_189_984),
            ("IQ2_S", "text_encoder_tail/TE-IQ2_S-tail.gguf", 2_076_450_144),
            ("IQ2_XS", "text_encoder_tail/TE-IQ2_XS-tail.gguf", 1_993_874_784),
        ),
    ),
    # MiniMax-H3（動画＋音声。#158・#160）。公式の MiniMaxAI/MiniMax-H3 の FL2VA（文字から・先頭のフレームから）を量子化した GGUF。
    # DiT は画像版と同じ構造（50 層）で、AdaLN は量子化した線形層のまま（プラグインの h3_gguf.py が読む。#159）。
    # TE・mmproj は画像版と同じファイル。動画の VAE は GGUF のリポジトリの vae/source/model.safetensors（公式と SHA256 が同じ）。
    # CFG を蒸留してあるので CFG なし。ステップ数は GGUF の README・#158 の計測と同じ 20。サイズは配布しているファイルの値
    "h3v": Model(
        "h3v",
        "MiniMax-H3（動画）",
        "yasutoshi-lab/MiniMax-H3-GGUF",
        "abf0cfdf4afc862943a83f4a3f9a96026dd16fe1",
        (
            ("BF16", "transformer/DiT-fl2va-BF16.gguf", 66_280_475_904),
            ("Q8_0", "transformer/DiT-fl2va-Q8_0.gguf", 35_301_813_504),
            ("Q6_K", "transformer/DiT-fl2va-Q6_K.gguf", 30_448_790_784),
            ("Q5_K_M", "transformer/DiT-fl2va-Q5_K_M.gguf", 24_777_497_856),
            ("Q4_K_M", "transformer/DiT-fl2va-Q4_K_M.gguf", 21_653_740_800),
            ("IQ4_XS", "transformer/DiT-fl2va-IQ4_XS.gguf", 18_153_663_744),
            ("IQ3_S", "transformer/DiT-fl2va-IQ3_S.gguf", 16_118_525_184),
            ("IQ3_XXS", "transformer/DiT-fl2va-IQ3_XXS.gguf", 15_179_230_464),
            ("IQ2_S", "transformer/DiT-fl2va-IQ2_S.gguf", 13_926_837_504),
            ("IQ2_XS", "transformer/DiT-fl2va-IQ2_XS.gguf", 13_300_641_024),
        ),
        20,
        1.0,
        (
            ("BF16", "text_encoder/TE-BF16.gguf", 51_878_519_904),
            ("Q8_0", "text_encoder/TE-Q8_0.gguf", 27_564_254_304),
            ("Q6_K", "text_encoder/TE-Q6_K.gguf", 21_283_069_024),
            ("Q5_K_M", "text_encoder/TE-Q5_K_M.gguf", 18_394_472_544),
            ("Q4_K_M", "text_encoder/TE-Q4_K_M.gguf", 15_675_793_504),
            ("IQ4_XS", "text_encoder/TE-IQ4_XS.gguf", 14_051_995_968),
            ("IQ3_S", "text_encoder/TE-IQ3_S.gguf", 11_490_813_248),
            ("IQ3_XXS", "text_encoder/TE-IQ3_XXS.gguf", 10_207_848_768),
            ("IQ2_S", "text_encoder/TE-IQ2_S.gguf", 8_401_512_768),
            ("IQ2_XS", "text_encoder/TE-IQ2_XS.gguf", 7_947_722_048),
        ),
        (
            (MMPROJ_FILE, 1_196_794_912),
            (VIDEO_VAE_FILE, 10_415_548_320),
        ),
        model_type="minimax-video",
    ),
}
# 2026-11-08 から Turbo 版を既定にする。UC 版は QWEN_MODEL=uc で使える
DEFAULT_MODEL = "turbo"
# どのモデルかによらない量子化の名前（精度の高い順）
QUANT_NAMES = ["BF16", "Q8_0", "Q6_K", "Q5_K_M", "Q4_K_M", "IQ4_XS", "Q4_0", "IQ3_S", "IQ3_XXS", "IQ2_S", "IQ2_XS"]
# 画質が大きく落ちるので自動では選ばない量子化（QWEN_QUANT で指定すれば使える）。根拠はモデル種別ごとの画質の表
# （qwen は doc/quant-gguf.md、minimax は #89 の sd.cpp の評価。#95 の実測でも DiT IQ3_S は Q4_K_M より 1.6 dB 低かった）。
# 表示は exclude_reason()
AUTO_EXCLUDE = {"IQ3_S", "IQ3_XXS", "IQ2_S", "IQ2_XS"}


def get_model_type(key: str | None = None) -> ModelType:
    """モデル種別を返す（#136）。

    Args:
        key: ``MODEL_TYPES`` の名前。None か空なら環境変数 ``ATELIER_MODEL_TYPE``、それも無ければ ``DEFAULT_MODEL_TYPE``。

    Raises:
        SystemExit: 未知の名前の場合。
    """
    key = key or os.environ.get(ENV_MODEL_TYPE) or DEFAULT_MODEL_TYPE
    if key not in MODEL_TYPES:
        sys.exit(f"未知のモデル種別: {key}（{' / '.join(MODEL_TYPES)}）")
    return MODEL_TYPES[key]


def get_model(key: str | None = None, model_type: str | None = None) -> Model:
    """モデル（モデル種別の中の版）を返す。

    Args:
        key: ``MODELS`` の名前。None か空なら、モデル種別の中から選ぶ。環境変数 ``QWEN_MODEL`` がそのモデル種別の版
            （qwen の turbo・uc）なら、それを使う。そうでなければモデル種別の既定の版。
        model_type: モデル種別。None なら ``ATELIER_MODEL_TYPE``、それも無ければ ``DEFAULT_MODEL_TYPE``。
            ``key`` と一緒に渡したときは、``key`` がそのモデル種別の版であることを確かめる。

    Returns:
        Model: モデル。

    Raises:
        SystemExit: 未知の名前の場合、または ``key`` と ``model_type`` が食い違う場合。
    """
    if key:
        if key not in MODELS:
            sys.exit(f"未知のモデル: {key}（{' / '.join(MODELS)}）")
        m = MODELS[key]
        if model_type and m.model_type != get_model_type(model_type).key:
            t = get_model_type(model_type)
            sys.exit(f"モデル {key} はモデル種別 {m.model_type} の版です（--model-type {t.key} の版: {' / '.join(t.models)}）")
        return m
    t = get_model_type(model_type)
    env = os.environ.get("QWEN_MODEL")
    if env and env in t.models:
        return MODELS[env]
    return MODELS[t.default_model]


def model_type_of(model: str | None = None) -> ModelType:
    """モデル（``MODELS`` の名前。None で既定）のモデル種別。"""
    return MODEL_TYPES[get_model(model).model_type]


def env_hint(model: str | None = None) -> str:
    """そのモデルを指定する環境変数（download.sh などの案内用）。例: ``ATELIER_MODEL_TYPE=minimax``、``QWEN_MODEL=uc``。"""
    m = get_model(model)
    t = MODEL_TYPES[m.model_type]
    parts = [] if t.key == DEFAULT_MODEL_TYPE else [f"{ENV_MODEL_TYPE}={t.key}"]
    if m.key != t.default_model or t.key == DEFAULT_MODEL_TYPE:
        parts.append(f"QWEN_MODEL={m.key}")
    return " ".join(parts)


# この環境で起動できない量子化と理由（名前 → 理由）。自動選択・Web UI の選択肢から外し、明示的に指定されたら起動前に止める。
# Q5_K_M・Q4_K_M は q・k と v で量子化方式が混在してウォームアップで落ちていたが、plugin/ のパッチ（問題 5）で直した（#8）
UNSUPPORTED: dict[str, str] = {}
# 速い順。none=全部 GPU、te-layer=text encoder を層単位で CPU から流す（DiT は GPU に常駐）、
# full-layer=DiT も層単位で流す。画質が同じなら速い方式を選ぶ
OFFLOADS = ["none", "te-layer", "full-layer"]
MODES = OFFLOADS  # 旧名（bench/plan.py など）。--mode（選び方のモード）とは別物
MODE_OFFLOAD_CONFIG = {
    "none": None,
    "te-layer": {"mode": "layer", "components": ["text_encoder"]},
    "full-layer": {"mode": "layer", "components": ["dit", "text_encoder"]},
}

# --- 選び方のモード（--mode・QWEN_MODE。#103） -------------------------------
# (RAM の割合, VRAM の割合)。総容量に対する予算で、OS 分の余裕は別に取らない
RUN_MODES: dict[str, tuple[float, float]] = {"accuracy": (0.92, 0.97), "balance": (0.60, 0.97)}
DEFAULT_RUN_MODE = "balance"
# 予算の基準が端末の総容量のとき（cgroup の上限が無いか、物理メモリより大きいとき）に、OS とほかのプロセスに残す RAM。
# RAM が 20 GB 前後の端末では、accuracy の 92% だと残りが 1.5 GiB ほどしかなく、見積もりが収まってもロードできなかった（#131）。
# cgroup の上限が基準のときは、上限の外に OS の分があるので引かない
RAM_OS_RESERVE = 3 * GIB
# 組（DiT・TE・オフロード方式）をすべて固定したときに、予算に収まらなくても選ぶ（bench の試し測り用。#128）
ENV_IGNORE_BUDGET = "QWEN_IGNORE_BUDGET"

# --- text encoder の選択肢 -----------------------------------------------------
# ベースモデル（Qwen/Qwen-Image-2.1）の BF16 の safetensors。GGUF を使わない。TE の GGUF が無い UC 版だけが使う
TE_BASE = "BF16-safetensors"
# 自動で選ぶ TE の GGUF（画質の高い順。doc/quant-gguf.md ①）。IQ3_XXS 以下は画質が大きく落ちるので、
# QWEN_TE_QUANT で指定したときだけ使う。BF16 は GGUF の TE-BF16.gguf（ベースモデルの safetensors と同じ値）
AUTO_TE = ["BF16", "Q8_0", "Q6_K", "Q5_K_M", "IQ4_XS", "IQ3_S", "Q4_K_M"]
# 段 A（先に選ぶ）: DiT は Q6_K 以上、TE は IQ4_XS 以上。メモリが足りなければ TE から削る
TIER_A_DIT = {"BF16", "Q8_0", "Q6_K"}
TIER_A_TE = {TE_BASE, "BF16", "Q8_0", "Q6_K", "Q5_K_M", "IQ4_XS"}

# --- 画質（doc/quant-gguf.md の文字からの生成の PSNR、dB。基準は DiT・TE とも BF16） ----------
# ① DiT を Q8_0 に固定して TE を替えたもの（TE の BF16 は safetensors）
GEN_PSNR_BY_TE = {
    TE_BASE: 38.16, "BF16": 38.16, "Q8_0": 33.25, "Q6_K": 30.91, "Q5_K_M": 29.05, "Q4_K_M": 24.46,
    "IQ4_XS": 25.22, "IQ3_S": 24.68, "IQ3_XXS": 23.26, "IQ2_S": 22.01, "IQ2_XS": 22.25,
}
# ② TE を Q8_0 に固定して DiT を替えたもの
GEN_PSNR_BY_DIT = {
    "BF16": 34.89, "Q8_0": 33.25, "Q6_K": 32.25, "Q5_K_M": 28.22, "Q4_K_M": 26.69,
    "IQ4_XS": 25.13, "IQ3_S": 22.38, "IQ3_XXS": 20.99, "IQ2_S": 18.46, "IQ2_XS": 18.38,
}
# 基準（BF16 × BF16）と同じ画質を表す値（推定の誤差が 0 のとき）
QUALITY_REFERENCE = 99.0

# --- 部品のサイズ（バイト） ---------------------------------------------------
TE_TOTAL = 17_534_409_013        # text encoder（BF16）全体
TE_LAYERS = 14_710_000_000       # うち層単位で CPU に置く部分（言語モデル 36 層 13.89 GB＋画像 27 層 0.82 GB）
TE_REST = TE_TOTAL - TE_LAYERS   # 埋め込み・LM head など、GPU に残る部分
TE_GGUF_BF16 = 16_388_045_280    # text encoder の GGUF（BF16）。GGUF の TE の RAM をファイルの大きさから比で見積もる基準
DIT_NONBLOCK = 176_000_000       # DiT の層以外（GGUF でも BF16 のまま）
DIT_BLOCKS = 32                  # DiT の層数
VAE = 1_350_989_512

# --- 実測から決めた係数 --------------------------------------------------------
# te-layer・Q8_0 の VRAM ピーク 14,077 MiB から常駐分（DiT＋TE_REST＋VAE）を引いた残り。
# 活性化・作業領域・CUDA コンテキスト・他プロセス分を含む（1024×1024・CFG あり）
WORKSPACE = 2_862 * MIB
# 参考画像の作業領域（none・te-layer だけに足す）。VRAM 16 GB の te-layer では、参考画像あり・CFG 4.0 が Q4_K_M でも
# VRAM 不足になった（doc/how-it-works.md）。Q4_K_M の文字だけのピークは約 11,000 MiB（Q8_0 の 14,077 MiB から DiT の差を引いた値）
# なので、参考画像と CFG の分は 5.2 GiB より多い。CFG 1.0 では 1.8 GiB（Q8_0 で 15,927 MiB）だった。
# full-layer は DiT の層を流すので作業領域が空き、12 GB でも参考画像ありの編集が通った（doc/quant-gguf.md）
REF_WORKSPACE = 6 * GIB
# RAM: プロセス（1.6 GB）と、text encoder の層以外の共有メモリ（約 4.6 GB）を合わせた基礎分
RAM_BASE = int(6.5 * GIB)
# full-layer の RAM 実測（Q8_0・1024×1024、プロセス＋共有メモリ 29.8 GiB）が、積み上げより 2.7 GiB 多かった分の補正
RAM_FULL_LAYER_EXTRA = 3 * GIB
# te-layer の RAM の補正（#108）。#106 のベンチ（RTX 4090 Laptop・te-layer の 9 組）で、実測が積み上げより
# −0.1〜+2.3 GiB 多かった（DiT IQ2_S × TE BF16 で 23.7 GiB、積み上げ 21.4 GiB）。組によってばらつき、DiT の大きさとは
# 比例しない（DiT Q8_0 × TE BF16 は 20.4 GiB で積み上げより少ない）ので、最大の差を切り上げた固定の値にする
RAM_TE_LAYER_EXTRA = int(2.5 * GIB)
# doc/quant-gguf.md の full-layer の RAM ピーク（MiB）。部品ごとの RAM をここから逆算し、ファイルの大きさからの値と
# 比べて大きいほうを使う（RAM は量子化の大きさどおりには減らない。DiT の Q4_K_M・IQ4_XS などは大きさより多く使う）
# GGUF の BF16 は、#124 の測り直し（DiT Q8_0 × TE BF16・full-layer）で 33,552 MiB（RTX 4090 Laptop）・33,533 MiB（RTX 3060）。
# ほかの DiT でも safetensors の値からの見積もりを最大 1.53 GiB 上回ったので、余裕を足して 33,792 MiB（33.0 GiB）にする（#125）
RAM_PEAK_BY_TE = {  # ① DiT = Q8_0
    TE_BASE: 32139, "BF16": 33792, "Q8_0": 25593, "Q6_K": 25596, "Q5_K_M": 23351, "Q4_K_M": 21436,
    "IQ4_XS": 21280, "IQ3_S": 18203, "IQ3_XXS": 18315, "IQ2_S": 16017, "IQ2_XS": 18206,
}
RAM_PEAK_BY_DIT = {  # ② TE = Q8_0
    "BF16": 30409, "Q8_0": 25593, "Q6_K": 24641, "Q5_K_M": 23281, "Q4_K_M": 24539,
    "IQ4_XS": 23750, "IQ3_S": 21897, "IQ3_XXS": 21474, "IQ2_S": 21725, "IQ2_XS": 19396,
}
# 上の 2 つを測った構成の DiT（Q8_0）の大きさ
_DIT_Q8_0 = 7_687_164_960


# --- モデル種別（--model-type・ATELIER_MODEL_TYPE。#136） ----------------------
# MiniMax-H3（動画）のベースモデルから取らないもの。FL2VA/ の設定類・同梱のコード・音声の VAE だけを残す
_H3V_IGNORE = (
    "Ref2VA/*", "text_encoder/*", "transformer/*", "transformer_ref/*", "vae/*", "audio_vae/*", "assets/*", "docs/*",
    "scripts/*", "processor/*", "tokenizer/*", "scheduler/*", "audio_scheduler/*",
    "FL2VA/text_encoder/*.safetensors", "FL2VA/transformer/*.safetensors", "FL2VA/video_vae/source/*.safetensors",
)


@dataclass(frozen=True)
class ModelType:
    """モデル種別ごとの、ベースモデル・予算の計算に使う大きさと係数・画質の表・できること。

    上の定数（``TE_TOTAL`` など）は qwen の値で、ほかのスクリプトとの互換のために残している。
    見積もり（``estimate``）・画質（``quality``）は、モデルのモデル種別の値を使う。
    """

    key: str  # --model-type で指定する名前
    label: str
    models: tuple[str, ...]  # このモデル種別の版（MODELS の名前）。先頭が既定
    base_repo: str  # 設定類（processor・scheduler・各 config）を取るリポジトリ
    base_revision: str | None  # 固定するコミット（None なら main）
    base_ignore: tuple[str, ...]  # ベースモデルから取得しないもの（TE・VAE をベースモデルから読む版）
    base_ignore_weights: tuple[str, ...]  # 同上（TE・VAE も GGUF のリポジトリから読む版。設定類だけを取る）
    te_total: int  # text encoder（BF16）全体。none で GPU に置く分
    te_layers: int  # うち層単位で CPU に置く部分
    te_gguf_bf16: int  # TE の GGUF（BF16）の大きさ。GGUF の TE の RAM を比で見積もる基準
    dit_nonblock: int  # DiT の層以外
    dit_blocks: int  # DiT の層数
    # full-layer で GPU に置く「2 層分」を、平均の層の何倍で見積もるか（層の大きさがそろわないモデル用）
    dit_block_peak_ratio: float
    vae: int
    workspace: int
    ref_workspace: int
    ram_base: int
    ram_full_layer_extra: int
    ram_te_layer_extra: int
    ram_peak_by_te: dict[str, int]  # full-layer の RAM ピーク（MiB）の実測。無ければファイルの大きさから見積もる
    ram_peak_by_dit: dict[str, int]
    ram_peak_dit_bytes: int  # ram_peak_by_te を測ったときの DiT の大きさ
    gen_psnr_by_te: dict[str, float]  # 画質の表（DiT を Q8_0 に固定して TE を替えたもの）
    gen_psnr_by_dit: dict[str, float]  # 画質の表（TE を Q8_0 に固定して DiT を替えたもの）
    describe: bool  # 説明文・翻訳（TE で文章を生成する）が使えるか
    serve_note: str = ""  # サーバーを起動できないときの理由。空なら起動できる
    estimate_note: str = ""  # 見積もりの係数についての注意（autoconfig.py の表示に出す）。空なら出さない
    quality_source: str = "doc/quant-gguf.md"  # 画質の表（gen_psnr_by_*）の出どころ
    ram_none_extra: int = 0  # none の RAM に足す補正（ロード時の一時的な確保。ram_base だけでは足りないモデル用）
    ram_te_layer_dit: bool = False  # te-layer のロード時に、DiT も一時的に RAM に載るか（DiT の大きさを RAM に足す）
    # ベースモデルの中で、パイプラインのあるディレクトリ（MiniMax-H3 の FL2VA）。空ならスナップショットの直下
    base_subdir: str = ""
    # 作るもの。image（画像の生成・編集）か video（動画＋音声の生成。#160）
    output: str = "image"
    # --mode accuracy で、予算に収まる最良の組から DiT・TE の量子化を何段下げるか（#160）。動画は長さ・解像度で
    # 使うメモリが大きく変わるので、ロードできる限界の組ではなく、余裕を持った組を選ぶ。balance は下げない
    accuracy_step_down: int = 0
    # vLLM に足す引数。MiniMax-H3 は同梱の VAE のコードを読む（--trust-remote-code）。GGUF を HDD から読むとロードが
    # 既定の起動待ち（600 秒）を超える（#158 で 400〜640 秒）ので、上限を延ばす
    serve_args: tuple[str, ...] = ()

    @property
    def default_model(self) -> str:
        return self.models[0]

    @property
    def te_rest(self) -> int:
        """TE のうち、埋め込み・出力など GPU に残る部分。"""
        return self.te_total - self.te_layers


MODEL_TYPES: dict[str, ModelType] = {
    "qwen": ModelType(
        "qwen",
        "Qwen-Image-2.1",
        ("turbo", "uc"),
        "Qwen/Qwen-Image-2.1",
        None,
        ("transformer/*.safetensors", "assets/*"),
        ("transformer/*.safetensors", "assets/*", "text_encoder/*.safetensors", "vae/*.safetensors"),
        te_total=TE_TOTAL,
        te_layers=TE_LAYERS,
        te_gguf_bf16=TE_GGUF_BF16,
        dit_nonblock=DIT_NONBLOCK,
        dit_blocks=DIT_BLOCKS,
        dit_block_peak_ratio=1.0,
        vae=VAE,
        workspace=WORKSPACE,
        ref_workspace=REF_WORKSPACE,
        ram_base=RAM_BASE,
        ram_full_layer_extra=RAM_FULL_LAYER_EXTRA,
        ram_te_layer_extra=RAM_TE_LAYER_EXTRA,
        ram_peak_by_te=RAM_PEAK_BY_TE,
        ram_peak_by_dit=RAM_PEAK_BY_DIT,
        ram_peak_dit_bytes=_DIT_Q8_0,
        gen_psnr_by_te=GEN_PSNR_BY_TE,
        gen_psnr_by_dit=GEN_PSNR_BY_DIT,
        describe=True,
    ),
    # 大きさは公開している GGUF のテンソル一覧から数えた（2026-11-16）。TE は Qwen3-VL-32B の 50 層（1 層 975,217,664 バイト）と、
    # 埋め込み・出力（3,111,669,760）、ビジョン部（mmproj-F16。27 層 823,725,504 と、層以外 373,048,832）。
    # DiT は 50 層で、層の大きさは 2 倍ほどばらつく（BF16 で 0.77〜1.54 GB。平均 0.81 GB）。層以外は 69,976,928。
    # 作業領域と te-layer の RAM の係数は、まだ測っていない仮の値（qwen の実測の値に、TE・VAE の大きさの違いを足したもの）。
    # full-layer の RAM は #95 の実測（RTX 3060 12GB・RAM 48GB）に合わせた。VRAM の見積もりは実測より 1.8〜2.3 GiB 多い（安全側）。
    "minimax": ModelType(
        "minimax",
        "MiniMax-H3-Image",
        ("h3",),
        "MiniMaxAI/MiniMax-H3-Image",
        "5f90473023975e6271b0ed1dd84c4e88e4bbc6d3",
        ("transformer/*.safetensors", "transformer_diffusers/*", "vae_diffusers/*", "assets/*", "examples/*"),
        ("transformer/*.safetensors", "transformer_diffusers/*", "vae_diffusers/*", "assets/*", "examples/*",
         "text_encoder/*.safetensors", "vae/*.safetensors"),
        te_total=51_878_519_904 + 1_196_794_912,
        te_layers=50 * 975_217_664 + 823_725_504,
        te_gguf_bf16=51_878_519_904,
        dit_nonblock=69_976_928,
        dit_blocks=50,
        dit_block_peak_ratio=1.92,
        vae=2_336_964_672,
        workspace=WORKSPACE,
        ref_workspace=REF_WORKSPACE,
        # qwen の 6.5 GiB（プロセスと、TE の層以外・VAE の共有メモリ）に、TE の層以外と VAE の差を足して切り上げた（仮）
        ram_base=8 * GIB,
        # none のロード時のピークは 5.6〜9.5 GiB で、26 組のうち 9 組が ram_base（8 GiB）を超えた（#95。RTX PRO 6000 96GB・
        # RAM 512GB）。DiT・TE の大きさに比例しない（ロード中の一時的な確保と見ている）ので、最大の差を切り上げて足す
        ram_none_extra=2 * GIB,
        # full-layer の RAM のロード時のピークが、積み上げ（補正 3 GiB）より 3.0〜5.3 GiB 多かった（#95。Q4_K_M×Q4_K_M 40.1、
        # Q4_K_M×IQ3_S 36.1、IQ3_S×IQ3_S 34.7 GiB）。DiT・TE の大きさに比例しないので、最大の差を切り上げて足す
        ram_full_layer_extra=int(8.5 * GIB),
        # te-layer のロード時のピークは、ram_base・TE・DiT の GGUF の大きさの和より −1.3〜5.0 GiB 多かった（#95。RTX PRO 6000 96GB で
        # DiT × TE が IQ2_XS × IQ2_XS〜BF16 × Q8_0 の 6 組。生成中は DiT の分が無くなる）。ロード中に DiT も一度 RAM を通ってから
        # GPU に移ると見ている（推測）。DiT の大きさを足し、最大の差を切り上げて足す
        ram_te_layer_extra=int(5.5 * GIB),
        ram_te_layer_dit=True,
        ram_peak_by_te={},
        ram_peak_by_dit={},
        ram_peak_dit_bytes=21_536_029_632,
        # #89 の評価（sd.cpp、BF16×BF16 を基準にした文字からの生成の PSNR、dB）。① DiT = Q8_0 固定
        gen_psnr_by_te={
            TE_BASE: 31.24, "BF16": 31.24, "Q8_0": 29.68, "Q6_K": 28.68, "Q5_K_M": 28.17, "Q4_K_M": 23.61,
            "IQ4_XS": 26.69, "IQ3_S": 23.99, "IQ3_XXS": 22.89, "IQ2_S": 19.21, "IQ2_XS": 18.63,
        },
        # ② TE = Q8_0 固定
        gen_psnr_by_dit={
            "BF16": 31.34, "Q8_0": 29.68, "Q6_K": 26.69, "Q5_K_M": 23.00, "Q4_K_M": 21.29,
            "IQ4_XS": 20.04, "IQ3_S": 17.30, "IQ3_XXS": 16.79, "IQ2_S": 14.68, "IQ2_XS": 14.09,
        },
        # H3 の TE（Qwen3-VL-32B を 50 層で切ったもの）は文章を生成できない
        describe=False,
        estimate_note="見積もりの係数のうち、RAM は #95 で実測に合わせました（full-layer は RTX 3060 12GB・RAM 48GB、"
                      "none・te-layer は RTX PRO 6000 96GB）。VRAM の作業領域は実測前の仮の値です",
        quality_source="#89 の sd.cpp での評価",
    ),
    # MiniMax-H3（動画＋音声。#160）。TE は画像版と同じファイルなので、TE の大きさは画像版の値。
    # DiT は 50 層で、層以外は 181,795,392 バイト、層の大きさは平均の 1.4〜1.5 倍までばらつく（IQ3_S・IQ2_XS の GGUF から数えた）。
    # 係数は #158 の実測（RTX 4090 Laptop 16GB・RAM 64GB、full-layer、864×480・107 フレーム）に合わせた。動画の長さ・解像度を
    # 増やすと作業領域が増える（未測定）。none・te-layer の RAM は画像版の係数を流用した仮の値
    "minimax-video": ModelType(
        "minimax-video",
        "MiniMax-H3（動画）",
        ("h3v",),
        "MiniMaxAI/MiniMax-H3",
        "0919fb684102ef115126612f3fbb84d1027e7317",
        # FL2VA の設定類・同梱のコード・音声の VAE（0.6 GB）だけを取る。Ref2VA（参考画像から）と、直下の重みは取らない
        _H3V_IGNORE,
        _H3V_IGNORE,
        te_total=51_878_519_904 + 1_196_794_912,
        te_layers=50 * 975_217_664 + 823_725_504,
        te_gguf_bf16=51_878_519_904,
        dit_nonblock=181_795_392,
        dit_blocks=50,
        dit_block_peak_ratio=1.5,
        # 動画の VAE（F32 10.4 GB）・音声の VAE は GPU に常駐しない（使うときだけ載せる）ので、作業領域に含める
        vae=0,
        # full-layer の VRAM のピーク（IQ3_S で 15,306 MiB、IQ2_XS で 15,102 MiB。#158）から、DiT の層以外・2 層分・TE の層以外を
        # 引いた残り（10.6 GiB）を切り上げた。動画の活性化と VAE のデコードの分。量子化によらずほぼ同じ
        workspace=int(10.75 * GIB),
        ref_workspace=REF_WORKSPACE,
        # プロセスと、RAM に置く動画の VAE（F32 10.4 GB）・音声の VAE（0.6 GB）など
        ram_base=10 * GIB,
        ram_none_extra=2 * GIB,
        # full-layer の RAM（ユニットの anon＋shmem）が、ram_base・DiT の層・TE の層の和より 4.3〜5.8 GiB 多かった
        # （#158。IQ3_S×IQ3_S 41.0 GiB、IQ2_XS×IQ2_XS 33.7 GiB）。#160 の Q4_K_M×Q5_K_M はロード中に 53.0 GiB 以上
        # （積み上げより 6.6 GiB 以上多い）で、上限 59G のユニットで起動した。最大の差を切り上げて足す。
        # Q4_K_M×Q4_K_M は見積もり 51.1 GiB で、メモリ上限 48G で起動しなかったのと合う
        ram_full_layer_extra=7 * GIB,
        ram_te_layer_extra=int(5.5 * GIB),
        ram_te_layer_dit=True,
        ram_peak_by_te={},
        ram_peak_by_dit={},
        ram_peak_dit_bytes=35_301_813_504,
        # 画質の表は、画像版（#89）の値を流用する（DiT の構造と TE が同じなので、量子化の順は同じと見ている。推測）。
        # 動画で BF16 と比べた値（#158、先頭のフレームから・DiT と TE が同じ量子化）は Q8_0 36.5、Q4_K_M 24.1、IQ3_S 23.0、IQ2_XS 12.3 dB
        gen_psnr_by_te={
            TE_BASE: 31.24, "BF16": 31.24, "Q8_0": 29.68, "Q6_K": 28.68, "Q5_K_M": 28.17, "Q4_K_M": 23.61,
            "IQ4_XS": 26.69, "IQ3_S": 23.99, "IQ3_XXS": 22.89, "IQ2_S": 19.21, "IQ2_XS": 18.63,
        },
        gen_psnr_by_dit={
            "BF16": 31.34, "Q8_0": 29.68, "Q6_K": 26.69, "Q5_K_M": 23.00, "Q4_K_M": 21.29,
            "IQ4_XS": 20.04, "IQ3_S": 17.30, "IQ3_XXS": 16.79, "IQ2_S": 14.68, "IQ2_XS": 14.09,
        },
        describe=False,
        estimate_note="見積もりの係数は、#158 の実測（RTX 4090 Laptop 16GB・RAM 64GB、full-layer、864×480・4.5 秒）に合わせました。"
                      "長い動画・大きい解像度は VRAM を多く使います（未測定）。none・te-layer の RAM は仮の値です",
        quality_source="MiniMax-H3-Image の #89 の評価を流用（動画では未測定）",
        base_subdir="FL2VA",
        output="video",
        accuracy_step_down=2,
        serve_args=("--trust-remote-code",),
    ),
}
DEFAULT_MODEL_TYPE = "qwen"
ENV_MODEL_TYPE = "ATELIER_MODEL_TYPE"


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
    ram_limit_bytes: int | None = None  # cgroup のメモリ上限（MemoryMax）。あれば RAM の予算はこれと総容量の小さいほうから
    # CPU と GPU でメモリを共有する（GB10 など。nvidia-smi の memory.total が [N/A]）。vram_bytes は RAM の総量にする。
    # VRAM と RAM が同じメモリから取られるので、見積もりの合計を RAM の予算に収め、オフロード方式は none だけにする（#122）
    unified: bool = False


@dataclass
class Candidate:
    """DiT の量子化・TE・オフロード方式の 1 組と、その見積もり。"""

    model: str
    quant: str
    gguf_file: str
    offload: str
    vram_bytes: int
    ram_bytes: int
    fits: bool
    te_quant: str = TE_BASE  # TE_BASE か、TE の GGUF の量子化
    te_file: str = ""  # TE の GGUF のファイル名（TE_BASE なら空）
    quality: float = 0.0  # 推定の画質（生成の PSNR、dB。Turbo 版のみ。UC 版は精度の順位を負の数で）
    tier: int = 0  # 0 = 段 A、1 = 段 B
    tail_file: str = ""  # 読む TE の残層（tail の GGUF）。空なら読まない（説明文・翻訳は使えない。#153）
    tail_bytes: int = 0  # その大きさ（ram_bytes に含めてある）
    stepped_from: str = ""  # accuracy で段を下げたときの、元の組（``label``。#160）。下げていなければ空


@dataclass
class Budget:
    """--mode の予算（バイト）。"""

    mode: str
    ram_bytes: int
    vram_bytes: int
    ram_ratio: float
    vram_ratio: float
    limited: bool = False  # cgroup のメモリ上限を総容量の代わりにした
    reserved: bool = False  # 割合より、総容量から OS の分（RAM_OS_RESERVE）を引いた値のほうが小さかった（#131）

    def describe(self, machine: Machine) -> str:
        total = f"メモリ上限 {fmt(ram_total(machine))}" if self.limited else f"総容量 {fmt(machine.ram_bytes)}"
        share = f"{total} − OS の分 {fmt(RAM_OS_RESERVE)}" if self.reserved else f"{total} の {self.ram_ratio:.0%}"
        if machine.unified:
            return f"メモリ（RAM と VRAM で共有）{fmt(self.ram_bytes)}（{share}）"
        return (f"RAM {fmt(self.ram_bytes)}（{share}）・"
                f"VRAM {fmt(self.vram_bytes)}（総容量 {fmt(machine.vram_bytes)} の {self.vram_ratio:.0%}）")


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
    return f"{env_hint(model)} QWEN_QUANT={quant} scripts/download.sh で取得してください"


def te_download_hint(te_quant: str, model: str | None = None) -> str:
    """TE の GGUF を取得する案内（モデル種別の環境変数を付ける。#144）。"""
    return f"{env_hint(model)} QWEN_TE_QUANT={te_quant} scripts/download.sh で取得してください"


def autoconfig_hint(model: str | None = None, mode: str | None = None) -> str:
    """見積もりを確かめるコマンド（モデル種別・版・モードを付ける。#144）。"""
    m = get_model(model)
    t = MODEL_TYPES[m.model_type]
    args = [] if t.key == DEFAULT_MODEL_TYPE else [f"--model-type {t.key}"]
    if m.key != t.default_model:
        args.append(f"--model {m.key}")
    if mode:
        args.append(f"--mode {mode}")
    return " ".join(["python3 scripts/autoconfig.py", *args])


def exclude_reason(quant: str, model: str | None = None) -> str:
    """DiT の量子化を自動で選ばない理由（AUTO_EXCLUDE の表示用）。画質の表の値を、モデル種別ごとに出す（#144）。"""
    m = get_model(model)
    t = MODEL_TYPES[m.model_type]
    ref, low = t.gen_psnr_by_dit.get("Q4_K_M"), t.gen_psnr_by_dit.get(quant)
    detail = (f"文字からの生成の PSNR が DiT Q4_K_M の {ref:.1f} dB に対し {low:.1f} dB。{t.quality_source}"
              if ref is not None and low is not None else t.quality_source)
    return (f"画質が大きく落ちるので自動では選びません（{detail}）。"
            f"{' '.join(x for x in (env_hint(m.key), f'QWEN_QUANT={quant}') if x)} で指定できます")


def te_quant_choice(model: str | None = None, te_quant: str | None = None) -> tuple[str, str, int] | None:
    """text encoder の GGUF の指定（``QWEN_TE_QUANT``）を確かめて返す。

    Args:
        model: ``MODELS`` の名前（None で既定）。
        te_quant: 量子化の名前。None なら環境変数 ``QWEN_TE_QUANT``。空なら、TE の GGUF があるモデル（Turbo 版）は
            ``BF16``、無いモデル（UC 版）はベースモデルの safetensors。``BF16-safetensors`` も同じ扱い。

    Returns:
        tuple | None: (名前, ファイル名, バイト数)。ベースモデルの safetensors を使うなら None。

    Raises:
        SystemExit: そのモデルに text encoder の GGUF が無い、または未知の量子化の場合。
    """
    m = get_model(model)
    name = (os.environ.get("QWEN_TE_QUANT", "") if te_quant is None else te_quant).strip()
    if name in ("", TE_BASE):
        # Turbo 版は TE も GGUF のリポジトリで完結させる（ベースモデルの safetensors は取得しない）
        return next((t for t in m.te_quants if t[0] == "BF16"), None)
    if not m.te_quants:
        sys.exit(f"{m.label}には text encoder の GGUF がありません（QWEN_TE_QUANT を外してください）")
    for t in m.te_quants:
        if t[0] == name:
            return t
    sys.exit(f"{m.label}に無い text encoder の量子化: {name}（{' / '.join(t[0] for t in m.te_quants)}）")


def _cpu_name() -> str:
    """CPU の型番を返す。

    ``/proc/cpuinfo`` の ``model name`` が無い ARM（GB10 など）は、``lscpu`` の型番（コアの種類ごと。例:
    ``Cortex-X925 + Cortex-A725``）。どちらも取れなければ ``platform.processor()``。
    """
    try:
        with open("/proc/cpuinfo", encoding="utf-8") as f:
            for line in f:
                if line.startswith(("model name", "Model")):
                    return line.split(":", 1)[1].strip()
    except OSError:
        pass
    try:
        out = subprocess.run(["lscpu"], capture_output=True, text=True, timeout=10, env={**os.environ, "LC_ALL": "C"}).stdout
    except (OSError, subprocess.TimeoutExpired):
        out = ""
    names = list(dict.fromkeys(ln.split(":", 1)[1].strip() for ln in out.splitlines() if ln.startswith("Model name:")))
    if names:
        return " + ".join(names)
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


def _cgroup_mem_limit() -> int | None:
    """このプロセスの cgroup（v2）のメモリ上限（memory.max・memory.high）。祖先も含めていちばん小さい値。無ければ None。

    scripts/run_job.sh・scripts/service.sh は MemoryMax を付けて起動するので、その中では上限が総容量の代わりになる。
    memory.high も見る（超えると回収とスワップで極端に遅くなるため。run_job.sh の既定は MemoryHigh=44G・MemoryMax=48G）。
    """
    try:
        with open("/proc/self/cgroup", encoding="utf-8") as f:
            rel = next((ln.split(":", 2)[2].strip() for ln in f if ln.startswith("0::")), None)
    except OSError:
        return None
    if rel is None:
        return None
    limits = []
    path = Path("/sys/fs/cgroup") / rel.lstrip("/")
    root = Path("/sys/fs/cgroup")
    while True:
        for name in ("memory.max", "memory.high"):
            try:
                value = (path / name).read_text().strip()
                if value != "max":
                    limits.append(int(value))
            except (OSError, ValueError):
                pass
        if path == root or path == path.parent:
            break
        path = path.parent
    return min(limits) if limits else None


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


def _gpu() -> tuple[str, int, str, bool]:
    """使う GPU（CUDA_VISIBLE_DEVICES の先頭、なければ 0 番）の名前・VRAM・compute capability・メモリを共有するかを返す。

    CPU と GPU でメモリを共有する GPU（GB10 など）は ``memory.total`` が ``[N/A]`` になる。そのときは VRAM を RAM の総量とする。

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
    try:
        return pick[2], int(float(pick[3])) * MIB, pick[4], False
    except ValueError:
        return pick[2], _ram_bytes(), pick[4], True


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


# --- GPU を使っているほかのプロセス（#147） ------------------------------------
# 見積もりは GPU の総容量で選ぶので、ほかのプロセスが VRAM を使っているとロード中に VRAM 不足で落ちる。
# 空きに合わせて小さい組を選び直すことはせず（ほかのプロセスの使用量は後から増えうる）、警告して止まる。
# 1 にすると、ほかのプロセスがいても止まらずに進む（setup.sh の --allow-busy-gpu）
ENV_ALLOW_BUSY_GPU = "ATELIER_ALLOW_BUSY_GPU"
# serve.sh が書く起動の構成。前回起動したこのリポジトリのサーバーを、ほかのプロセスと分けて案内するのに使う
SERVER_INFO = Path(__file__).resolve().parent.parent / "logs" / "server.json"


@dataclass(frozen=True)
class GpuProcess:
    """GPU を使っているプロセス（``nvidia-smi --query-compute-apps``）。"""

    gpu: str  # nvidia-smi の番号
    pid: int
    name: str
    used_bytes: int  # 取れなければ 0
    own: bool = False  # 前回起動したこのリポジトリのサーバー（logs/server.json の pid とその子）


def _smi(*args: str) -> list[list[str]] | None:
    """nvidia-smi を CSV（見出し・単位なし）で流して行に分ける。流せなければ None。"""
    try:
        res = subprocess.run(["nvidia-smi", *args, "--format=csv,noheader,nounits"],
                             capture_output=True, text=True, timeout=30)
    except (OSError, subprocess.TimeoutExpired):
        return None
    if res.returncode != 0:
        return None
    return [[c.strip() for c in ln.split(",")] for ln in res.stdout.splitlines() if ln.strip()]


def visible_gpus() -> list[tuple[str, str]]:
    """サーバーが使う GPU の (nvidia-smi の番号, UUID)。CUDA_VISIBLE_DEVICES（番号か UUID）で絞る。

    serve.sh は CUDA_DEVICE_ORDER=PCI_BUS_ID で起動するので、CUDA の番号は nvidia-smi の番号と同じになる。
    """
    rows = _smi("--query-gpu=index,uuid") or []
    visible = os.environ.get("CUDA_VISIBLE_DEVICES")
    if visible is None:
        return [(r[0], r[1]) for r in rows if len(r) >= 2]
    out = []
    for v in (v.strip() for v in visible.split(",")):
        out += [(r[0], r[1]) for r in rows if len(r) >= 2 and v in (r[0], r[1]) and (r[0], r[1]) not in out]
    return out


def _parent(pid: int) -> int | None:
    """/proc から親の PID を読む（読めなければ None）。"""
    try:
        with open(f"/proc/{pid}/stat", encoding="ascii", errors="replace") as f:
            stat = f.read()
    except OSError:
        return None
    # 2 番目の項目（プロセス名）は括弧の中に空白を含みうるので、最後の ')' の後ろから数える
    fields = stat[stat.rfind(")") + 2:].split()
    try:
        return int(fields[1])
    except (IndexError, ValueError):
        return None


def _descends_from(pid: int, root: int) -> bool:
    """pid が root そのものか、root の子孫なら True。"""
    seen = set()
    while pid and pid not in seen:
        if pid == root:
            return True
        seen.add(pid)
        pid = _parent(pid) or 0
    return False


def own_server(path: Path | None = None) -> dict | None:
    """前回起動したこのリポジトリのサーバー（logs/server.json）が生きていれば、その中身を返す。"""
    try:
        info = json.loads((path or SERVER_INFO).read_text(encoding="utf-8"))
        pid = int(info["pid"])
    except (OSError, ValueError, KeyError, TypeError):
        return None
    return info if pid > 0 and os.path.exists(f"/proc/{pid}") else None


def gpu_processes(server_info: Path | None = None) -> list[GpuProcess]:
    """サーバーが使う GPU（visible_gpus）を使っているプロセス。nvidia-smi が流せなければ空。"""
    gpus = visible_gpus()
    if not gpus:
        return []
    by_uuid = {uuid: index for index, uuid in gpus}
    rows = _smi("--query-compute-apps=gpu_uuid,pid,process_name,used_memory") or []
    own = own_server(server_info)
    own_pid = int(own["pid"]) if own else 0
    procs = []
    for r in rows:
        if len(r) < 4 or r[0] not in by_uuid:
            continue
        try:
            pid = int(r[1])
        except ValueError:
            continue
        try:
            used = int(float(r[3])) * MIB
        except ValueError:  # [N/A]（メモリを RAM と共有する GPU など）
            used = 0
        procs.append(GpuProcess(gpu=by_uuid[r[0]], pid=pid, name=os.path.basename(r[2]) or r[2], used_bytes=used,
                                own=bool(own_pid) and _descends_from(pid, own_pid)))
    return procs


def busy_gpu_message(procs: list[GpuProcess], server_info: Path | None = None) -> str:
    """ほかのプロセスが GPU を使っているときの案内（いなければ空文字）。"""
    if not procs:
        return ""

    def items(ps: list[GpuProcess]) -> str:
        return "、".join(f"PID {p.pid} {p.name}" + (f" {fmt(p.used_bytes)}" if p.used_bytes else "") for p in ps)

    gpus = "・".join(dict.fromkeys(p.gpu for p in procs))
    lines = []
    own = [p for p in procs if p.own]
    other = [p for p in procs if not p.own]
    if own:
        info = own_server(server_info) or {}
        port = info.get("port", "?")
        lines.append(
            f"前回起動したこのリポジトリの vLLM（PID {info.get('pid', '?')}、ポート {port}）が GPU {gpus} を使っています"
            f"（{items(own)}）。止めてから流し直してください（端末で起動したなら kill {info.get('pid', '?')}、"
            "サービスなら scripts/service.sh stop vllm）"
        )
    if other:
        lines.append(f"GPU {gpus} をほかのプロセスが使っています（{items(other)}）。"
                     "止めるか、--gpu（環境変数 ATELIER_GPU）で別の GPU を選んでください")
    lines.append(f"それでも動かすときは --allow-busy-gpu（環境変数 {ENV_ALLOW_BUSY_GPU}=1）。"
                 "その場合も見積もりは GPU の総容量のままで、ロード中に VRAM が足りなくなることがあります")
    return "\n".join(lines)


def check_gpu(server_info: Path | None = None, wait: float = 10.0) -> int:
    """ほかのプロセスが GPU を使っていれば案内を出して 1 を返す（ATELIER_ALLOW_BUSY_GPU=1 なら警告だけで 0）。

    止めたばかりのサーバー（fallback・bench の組の切り替え・サービスの再起動）は、終わるまで少し GPU に残るので、
    wait 秒までは 2 秒おきに確かめ直す。
    """
    deadline = time.monotonic() + wait
    while (procs := gpu_processes(server_info)) and time.monotonic() < deadline \
            and os.environ.get(ENV_ALLOW_BUSY_GPU) != "1":
        time.sleep(2)
    msg = busy_gpu_message(procs, server_info)
    if not msg:
        return 0
    if os.environ.get(ENV_ALLOW_BUSY_GPU) == "1":
        body = "\n".join(msg.splitlines()[:-1])
        print(f"警告: {body}\n  {ENV_ALLOW_BUSY_GPU}=1 なので、このまま進みます"
              "（見積もりは GPU の総容量のままです）", file=sys.stderr)
        return 0
    print(f"エラー: {msg}", file=sys.stderr)
    return 1


def detect() -> Machine:
    """端末の CPU・RAM・GPU を検出する。

    Returns:
        Machine: 検出結果。

    Raises:
        DeviceNotFoundError: GPU デバイスを検出できない場合。
        RuntimeError: RAM の総量を読めない場合。
    """
    name, vram, cc, unified = _gpu()
    return Machine(
        cpu=_cpu_name(),
        cpu_cores=os.cpu_count() or 1,
        arch=platform.machine(),
        ram_bytes=_ram_bytes(),
        gpu_name=name,
        vram_bytes=vram,
        compute_capability=cc,
        ram_limit_bytes=_cgroup_mem_limit(),
        unified=unified,
    )


def _mse(psnr: float) -> float:
    return 10 ** (-psnr / 10)


def quality(model: str, dit_quant: str, te_quant: str = TE_BASE) -> float:
    """推定の画質（文字からの生成の PSNR、dB）。大きいほど良い。

    DiT と TE の誤差（MSE）は足し合わさるとみなし、doc/quant-gguf.md の①（DiT = Q8_0）と②（TE = Q8_0）から
    それぞれの誤差を求めて足す。③（同じ量子化の組）の実測より 0〜1.4 dB 低めに出る（Q6_K×Q6_K: 推定 30.3、実測 30.84。Q5_K_M×Q5_K_M: 26.4、27.80）。
    UC 版は測っていないので、DiT の精度の順位を負の数で返す（TE は BF16 で固定）。
    表はモデル種別ごと（``ModelType.gen_psnr_by_*``）。MiniMax-H3-Image は #89 の sd.cpp での評価の値で、
    ③ の実測との差は −1.8〜+2.1 dB（Q8_0×Q8_0: 推定 31.8、実測 29.7。Q4_K_M×Q4_K_M: 19.9、21.7）。順位は実測と同じ。
    """
    m = get_model(model)
    if not m.measured_quality:
        return -float(QUANT_NAMES.index(dit_quant))
    t = MODEL_TYPES[m.model_type]
    dit_err = _mse(t.gen_psnr_by_dit[dit_quant]) - _mse(t.gen_psnr_by_dit["BF16"])
    te_err = _mse(t.gen_psnr_by_te[te_quant]) - _mse(t.gen_psnr_by_te[TE_BASE])
    err = max(dit_err, 0.0) + max(te_err, 0.0)
    if err <= 0:
        return QUALITY_REFERENCE
    return min(round(-10 * math.log10(err), 2), QUALITY_REFERENCE)


def tier(dit_quant: str, te_quant: str = TE_BASE) -> int:
    """段 A（DiT が Q6_K 以上・TE が IQ4_XS 以上）なら 0、それ以外は 1。"""
    return 0 if dit_quant in TIER_A_DIT and te_quant in TIER_A_TE else 1


def _te_ram(te: tuple[str, str, int] | None, t: ModelType | None = None) -> int:
    """TE のうち、層単位で CPU に置く分の RAM。ファイルの大きさからの値と、実測から逆算した値の大きいほう。"""
    t = t or MODEL_TYPES[DEFAULT_MODEL_TYPE]
    name = te[0] if te else TE_BASE
    by_size = t.te_layers if te is None else t.te_layers * te[2] // t.te_gguf_bf16
    peak = t.ram_peak_by_te.get(name)
    if peak is None:
        return by_size
    measured = peak * MIB - (t.ram_base + (t.ram_peak_dit_bytes - t.dit_nonblock) + t.ram_full_layer_extra)
    return max(by_size, measured)


def _dit_ram(dit_bytes: int, dit_quant: str | None, t: ModelType | None = None) -> int:
    """full-layer で CPU に置く DiT の層の RAM。ファイルの大きさからの値と、実測から逆算した値の大きいほう。"""
    t = t or MODEL_TYPES[DEFAULT_MODEL_TYPE]
    by_size = dit_bytes - t.dit_nonblock
    peak = t.ram_peak_by_dit.get(dit_quant or "")
    if peak is None:
        return by_size
    measured = peak * MIB - (t.ram_base + _te_ram(("Q8_0", "", 0), t) + t.ram_full_layer_extra)
    return max(by_size, measured)


def estimate(
    dit_bytes: int,
    offload: str,
    te: tuple[str, str, int] | None = None,
    *,
    dit_quant: str | None = None,
    model_type: str | None = None,
) -> tuple[int, int]:
    """1 組の DiT・TE・オフロード方式に必要な VRAM と RAM（バイト）を見積もる。余裕は足さない。

    Args:
        dit_bytes: DiT（GGUF ファイル）のサイズ。
        offload: ``OFFLOADS`` のいずれか。
        te: TE の GGUF（名前, ファイル名, バイト数）。None ならベースモデルの BF16（safetensors）。
        dit_quant: DiT の量子化の名前。実測の RAM を引くのに使う（None ならファイルの大きさだけで見積もる）。
        model_type: 大きさと係数を使うモデル種別（None なら ``DEFAULT_MODEL_TYPE``）。

    Returns:
        tuple[int, int]: 必要な VRAM と RAM。

    Raises:
        ValueError: 未知のオフロード方式の場合。
    """
    t = MODEL_TYPES[model_type or DEFAULT_MODEL_TYPE]
    block = (dit_bytes - t.dit_nonblock) // t.dit_blocks
    te_gpu = t.te_total if te is None else te[2] + t.te_rest  # none で TE を丸ごと GPU に置く分（GGUF は埋め込みを二重に数える）
    te_ram = _te_ram(te, t)
    if offload == "none":
        vram = dit_bytes + te_gpu + t.vae + t.workspace + t.ref_workspace
        ram = t.ram_base + t.ram_none_extra
    elif offload == "te-layer":
        vram = dit_bytes + t.te_rest + t.vae + t.workspace + t.ref_workspace
        ram = t.ram_base + te_ram + (dit_bytes if t.ram_te_layer_dit else 0) + t.ram_te_layer_extra
    elif offload == "full-layer":
        # 常駐するのは DiT の層以外と、転送中・次の層の 2 層分。Q8_0・1024×1024 の実測 VRAM ピークは 6,561 MiB で、
        # この式（作業領域は te-layer の値を流用）は約 1.4 GiB 大きめに出る。その分で参考画像の作業領域もまかなえる
        vram = t.dit_nonblock + int(2 * block * t.dit_block_peak_ratio) + t.te_rest + t.vae + t.workspace
        ram = t.ram_base + te_ram + _dit_ram(dit_bytes, dit_quant, t) + t.ram_full_layer_extra
    else:
        raise ValueError(f"未知のオフロード方式: {offload}")
    return vram, ram


def run_mode(mode: str | None = None) -> str:
    """選び方のモード。None か空なら環境変数 ``QWEN_MODE``、それも無ければ ``DEFAULT_RUN_MODE``。"""
    mode = mode or os.environ.get("QWEN_MODE") or DEFAULT_RUN_MODE
    if mode not in RUN_MODES:
        sys.exit(f"未知のモード: {mode}（{' / '.join(RUN_MODES)}）")
    return mode


def budget(machine: Machine, mode: str | None = None) -> Budget:
    """--mode の予算。"""
    mode = run_mode(mode)
    ram_ratio, vram_ratio = RUN_MODES[mode]
    total = ram_total(machine)
    limited = total < machine.ram_bytes
    ram = int(total * ram_ratio)
    # 総容量が基準なら、OS とほかのプロセスの分を残す（#131）。cgroup の上限が基準なら、上限の外に残っている
    reserved = not limited and total - RAM_OS_RESERVE < ram
    if reserved:
        ram = max(total - RAM_OS_RESERVE, 0)
    if machine.unified:
        # VRAM も同じメモリから取るので、予算は RAM の予算 1 つ（candidates が VRAM と RAM の合計で判定する）
        return Budget(mode, ram, ram, ram_ratio, ram_ratio, limited=limited, reserved=reserved)
    return Budget(mode, ram, int(machine.vram_bytes * vram_ratio), ram_ratio, vram_ratio,
                  limited=limited, reserved=reserved)


def ram_total(machine: Machine) -> int:
    """予算の基準にする RAM の総容量。cgroup のメモリ上限があり、物理メモリより小さければそちら。"""
    limit = machine.ram_limit_bytes
    return min(machine.ram_bytes, limit) if limit else machine.ram_bytes


def te_options(model: str | None = None) -> list[tuple[str, str, int] | None]:
    """自動で選ぶ TE（None はベースモデルの BF16）。TE の GGUF が無い UC 版はベースモデルの BF16 だけ。"""
    m = get_model(model)
    if not m.te_quants:
        return [None]
    by_name = {t[0]: t for t in m.te_quants}
    return [by_name[name] for name in AUTO_TE if name in by_name]


def candidates(
    machine: Machine,
    model: str | None = None,
    *,
    mode: str | None = None,
    tes: list[tuple[str, str, int] | None] | None = None,
) -> list[Candidate]:
    """全組み合わせの見積もりを返す（DiT の精度の高い順 → TE → 速い順）。

    Args:
        machine: ``detect`` の戻り値。
        model: ``MODELS`` の名前（None で既定）。
        mode: 予算に使うモード。None なら総容量そのもので判定する（bench/plan.py の「この端末に収まるか」）。
        tes: 組み合わせる TE。None ならベースモデルの BF16 だけ。
    """
    m = get_model(model)
    if mode is None:
        ram_limit, vram_limit = machine.ram_bytes, machine.vram_bytes
    else:
        b = budget(machine, mode)
        ram_limit, vram_limit = b.ram_bytes, b.vram_bytes
    out = []
    for quant, fname, size in m.quants:
        for te in tes if tes is not None else [None]:
            te_quant = te[0] if te else TE_BASE
            for offload in OFFLOADS:
                vram, ram = estimate(size, offload, te, dit_quant=quant, model_type=m.model_type)

                def ok(ram: int) -> bool:
                    if machine.unified:
                        # CPU に逃がしても同じメモリを使うので、オフロードしても減らない。none だけを、合計で判定する
                        return offload == "none" and vram + ram <= ram_limit
                    return vram <= vram_limit and ram <= ram_limit

                # TE の残層（#153）は CPU に置き、説明文・翻訳のときだけ GPU に載せる。RAM にその分を足しても予算に
                # 収まるときだけ読む（収まらなければ、残層なしで画像の生成だけを使えるようにする）
                tail = te_tail(m, te_quant)
                tail_file, tail_bytes = "", 0
                if tail is not None and text_enabled() and ok(ram + tail_ram(tail)):
                    tail_file, tail_bytes = tail[1], tail[2]
                    ram += tail_ram(tail)
                out.append(Candidate(m.key, quant, fname, offload, vram, ram, ok(ram), te_quant, te[1] if te else "",
                                     quality(m.key, quant, te_quant), tier(quant, te_quant), tail_file, tail_bytes))
    return out


# 1 以外（0 など）にすると、MiniMax-H3-Image で TE の残層を読まない（説明文・翻訳を使わず、RAM を減らす。#153）
ENV_H3_TEXT = "ATELIER_H3_TEXT"


def text_enabled() -> bool:
    """TE の残層を読むか（環境変数 ``ATELIER_H3_TEXT``。既定は読む）。"""
    return os.environ.get(ENV_H3_TEXT, "1").strip() in ("", "1")


# TE の残層を読んだときに、ファイルの大きさより多く使う RAM。RTX 3060 12GB・RAM 48GB で、IQ3_S の残層（2.74 GiB）を足すと
# RAM のピークが 3.1〜3.7 GiB 増えた（DiT IQ3_S・Q4_K_M × TE IQ3_S、full-layer。#153）ので、差の最大を切り上げた
TAIL_RAM_EXTRA = 1 * GIB


def tail_ram(tail: tuple[str, str, int]) -> int:
    """TE の残層を読むと増える RAM の見積もり（ファイルの大きさ＋``TAIL_RAM_EXTRA``）。"""
    return tail[2] + TAIL_RAM_EXTRA


def te_tail(model: Model, te_quant: str) -> tuple[str, str, int] | None:
    """TE の量子化に対応する TE の残層（名前, ファイル名, バイト数）。無ければ None。"""
    return next((t for t in model.te_tails if t[0] == te_quant), None)


def text_generation(pick: Candidate, model: Model) -> bool:
    """選んだ組で説明文・翻訳（TE に文章を生成させる）が使えるか。"""
    return MODEL_TYPES[model.model_type].describe or bool(pick.tail_file)


def rank_key(c: Candidate) -> tuple[int, float, int]:
    """並べ替えの鍵（小さいほど良い）: 段 → 推定の画質 → 速いオフロード方式。"""
    return (c.tier, -c.quality, OFFLOADS.index(c.offload))


def choose(
    machine: Machine,
    quant: str | None = None,
    offload: str | None = None,
    *,
    local_only: bool = False,
    model: str | None = None,
    mode: str | None = None,
    te_quant: str | None = None,
) -> Candidate:
    """--mode の予算に収まる組み合わせのうち、画質のもっとも高いものを選ぶ。

    ``quant``（DiT）・``te_quant``・``offload`` を指定すると、その条件の中から選ぶ。

    Args:
        machine: ``detect`` の戻り値。
        quant: DiT の量子化の指定（``None`` または ``"auto"`` で自動）。
        offload: オフロード方式の指定（``None`` または ``"auto"`` で自動）。
        local_only: True なら取得済み（キャッシュにある）GGUF だけから選ぶ。
        model: ``MODELS`` の名前（None なら ``QWEN_MODEL``、それも無ければ ``DEFAULT_MODEL``）。
        mode: 選び方のモード（None なら ``QWEN_MODE``、それも無ければ ``DEFAULT_RUN_MODE``）。
        te_quant: TE の指定（None なら ``QWEN_TE_QUANT``。空か ``"auto"`` で自動。Turbo 版の ``TE_BASE`` は GGUF の BF16）。

    Returns:
        Candidate: 選んだ組み合わせ。

    Raises:
        SystemExit: 指定が不正、予算に収まる組み合わせが無い（指定した組み合わせが収まらない場合も）、
            または ``local_only`` で使える GGUF が無い場合。
    """
    m, b, quant, offload, te_name, pool = _pool(machine, quant, offload, local_only=local_only, model=model, mode=mode,
                                                te_quant=te_quant)
    ordered = _ordered(pool, quant)
    if ordered:
        return _step_down(m, b, ordered[0], pool, quant, te_name, local_only)
    return _no_fit(machine, m, b, quant, offload, te_name, pool, local_only)


def _step_down(
    m: Model,
    b: Budget,
    best: Candidate,
    pool: list[Candidate],
    quant: str | None,
    te_name: str | None,
    local_only: bool,
) -> Candidate:
    """モデル種別の ``accuracy_step_down`` の分、DiT・TE の量子化を下げた組（--mode accuracy のときだけ。#160）。

    下げるのは自動で選んだ側だけ（``QWEN_QUANT``・``QWEN_TE_QUANT`` で指定した側はそのまま）。段は精度の順の並びで数え、
    いちばん下で止める。オフロード方式は ``best`` と同じ（小さい組なので、同じ方式で収まる）。
    """
    steps = MODEL_TYPES[m.model_type].accuracy_step_down
    if not steps or b.mode != "accuracy":
        return best

    def lower(names: list[str], name: str) -> str:
        return names[min(names.index(name) + steps, len(names) - 1)]

    dit = best.quant if quant is not None else lower([q[0] for q in m.quants if q[0] not in UNSUPPORTED], best.quant)
    te = best.te_quant
    if te_name is None and m.te_quants:
        te = lower([t[0] for t in m.te_quants if t[0] in AUTO_TE or t[0] == best.te_quant], best.te_quant)
    if (dit, te) == (best.quant, best.te_quant):
        return best
    for c in pool:
        if (c.quant, c.te_quant, c.offload) == (dit, te, best.offload):
            return replace(c, stepped_from=label(best))
    if local_only:
        sys.exit(f"{m.label}は --mode accuracy で、収まる最良の組（{label(best)}）から {steps} 段下げた DiT {dit} × TE {te} を使います。"
                 f"その GGUF がキャッシュにありません。{env_hint(m.key)} QWEN_MODE=accuracy scripts/download.sh で取得してください")
    return best


def _pool(
    machine: Machine,
    quant: str | None,
    offload: str | None,
    *,
    local_only: bool,
    model: str | None,
    mode: str | None,
    te_quant: str | None,
) -> tuple[Model, Budget, str | None, str | None, str | None, list[Candidate]]:
    """``choose``・``fallback`` の候補（予算に収まるかによらない）。指定が不正なら止まる。"""
    m = get_model(model)
    b = budget(machine, mode)
    quant = None if quant in (None, "", "auto") else quant
    offload = None if offload in (None, "", "auto") else offload
    te_name = (os.environ.get("QWEN_TE_QUANT", "") if te_quant is None else te_quant).strip()
    te_name = None if te_name in ("", "auto") else te_name
    names = [q[0] for q in m.quants]
    if quant is not None and quant not in names:
        sys.exit(f"{m.label}に無い量子化: {quant}（{' / '.join(names)}）")
    if offload is not None and offload not in OFFLOADS:
        sys.exit(f"未知のオフロード方式: {offload}（{' / '.join(OFFLOADS)}）")
    if quant in UNSUPPORTED:
        sys.exit(f"{quant} はこの環境では使えません: {UNSUPPORTED[quant]}")
    tes = [te_quant_choice(m.key, te_name)] if te_name is not None else te_options(m.key)

    pool = [
        c
        for c in candidates(machine, m.key, mode=b.mode, tes=tes)
        if c.quant not in UNSUPPORTED
        and (quant is None or c.quant == quant)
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
                f"{env_hint(m.key)} scripts/download.sh で取得してください"
            )
        if te_name is not None and tes[0] and local_gguf(tes[0][1], m.key) is None:
            sys.exit(f"text encoder の {te_name} の GGUF がキャッシュにありません（{snap}）。"
                     f"{te_download_hint(te_name, m.key)}")
        pool = [c for c in pool if c.quant in have and (not c.te_file or local_gguf(c.te_file, m.key))]
        if (missing := missing_shared(m.key)) and pool:
            sys.exit(f"{m.label}の TE・VAE のファイルがキャッシュにありません（{snap}: {' '.join(missing)}）。"
                     "scripts/download.sh で取得してください")
    return m, b, quant, offload, te_name, pool


def _ordered(pool: list[Candidate], quant: str | None) -> list[Candidate]:
    """予算に収まる候補を、選ぶ順に並べる。

    自動で選ぶ量子化（``AUTO_EXCLUDE`` 以外）を先に、画質の順に並べる。IQ3・IQ2 系（``AUTO_EXCLUDE``）は、
    DiT を指定しないときはその後ろに並べ、ほかに収まる組が無い端末（RAM 20 GB 前後など）でだけ選ばれるようにする（#131）。
    """
    fits = [c for c in pool if c.fits]
    main = [c for c in fits if quant is not None or c.quant not in AUTO_EXCLUDE]
    low = [c for c in fits if quant is None and c.quant in AUTO_EXCLUDE]
    return sorted(main, key=rank_key) + sorted(low, key=rank_key)


def fallback(
    machine: Machine,
    failed: tuple[str, str, str],
    quant: str | None = None,
    offload: str | None = None,
    *,
    model: str | None = None,
    mode: str | None = None,
    te_quant: str | None = None,
) -> Candidate | None:
    """ロードに失敗した組（DiT, TE, オフロード方式）の 1 段下の組（#104）。

    ``choose`` と同じ順（予算に収まる組を画質の順に並べたもの）で、失敗した組より後ろにあり、見積もりの RAM・VRAM が
    どちらも失敗した組以下で、少なくとも片方が少ないもののうち最初のもの。取得済みかは問わない（取得は呼び出し側）。
    ``quant``・``offload``・``te_quant`` は利用者の指定（その中から選ぶ）。無ければ None。
    """
    _, _, quant, _, _, pool = _pool(machine, quant, offload, local_only=False, model=model, mode=mode, te_quant=te_quant)
    def key(c: Candidate) -> tuple[str, str, str]:
        return (c.quant, c.te_quant, c.offload)

    # 失敗した組の見積もり（指定の外でも、全候補から探す）
    m = get_model(model)
    tes = [t for t in m.te_quants] or [None]
    f = next((c for c in candidates(machine, m.key, mode=mode, tes=tes) if key(c) == tuple(failed)), None)
    if f is None:
        return None
    ordered = _ordered(pool, quant)
    idx = next((i for i, c in enumerate(ordered) if key(c) == tuple(failed)), None)
    rest = ordered[idx + 1:] if idx is not None else ordered
    for c in rest:
        if (c.ram_bytes <= f.ram_bytes and c.vram_bytes <= f.vram_bytes
                and (c.ram_bytes, c.vram_bytes) != (f.ram_bytes, f.vram_bytes)):
            return c
    return None


def _no_fit(
    machine: Machine,
    m: Model,
    b: Budget,
    quant: str | None,
    offload: str | None,
    te_name: str | None,
    pool: list[Candidate],
    local_only: bool,
) -> Candidate:
    """予算に収まる組が無いとき。試し測りなら予算外の組を返し、それ以外は理由を出して止まる。"""
    # ベンチの試し測り（bench/plan.py の --try）: 組をすべて固定したときだけ、予算に収まらなくても選ぶ（#128）
    if os.environ.get(ENV_IGNORE_BUDGET) == "1" and quant and te_name and offload and pool:
        c = pool[0]
        print(f"警告: {label(c)} は --mode {b.mode} の予算（{b.describe(machine)}）に収まりませんが、"
              f"{ENV_IGNORE_BUDGET}=1 なので選びます（見積もり RAM {fmt(c.ram_bytes)}・VRAM {fmt(c.vram_bytes)}）", file=sys.stderr)
        return c

    fixed = [f"DiT {quant}" if quant else "", f"TE {te_name}" if te_name else "", offload or ""]
    fixed_text = "・".join(x for x in fixed if x)
    scope = f"取得済みの GGUF（DiT: {' / '.join(local_quants(m.key))}）で、" if local_only else ""
    # 予算をはみ出す割合がいちばん小さいもの（RAM と VRAM の大きいほう）
    if machine.unified:
        pool = [c for c in pool if c.offload == "none"]
        smallest = min(pool, key=lambda c: c.ram_bytes + c.vram_bytes, default=None)
        need = (f"いちばん小さいもの（{label(smallest)}）でもメモリ {fmt(smallest.ram_bytes + smallest.vram_bytes)}"
                f"（VRAM {fmt(smallest.vram_bytes)}＋RAM {fmt(smallest.ram_bytes)}）要ります。" if smallest else "")
    else:
        smallest = min(pool, key=lambda c: max(c.ram_bytes / b.ram_bytes, c.vram_bytes / b.vram_bytes), default=None)
        need = f"いちばん小さいもの（{label(smallest)}）でも RAM {fmt(smallest.ram_bytes)}・VRAM {fmt(smallest.vram_bytes)} 要ります。" if smallest else ""
    hint = (
        "--mode accuracy を試すか、QWEN_QUANT・QWEN_TE_QUANT で小さい量子化を指定してください"
        if b.mode != "accuracy" else "QWEN_QUANT・QWEN_TE_QUANT で小さい量子化を指定してください"
    )
    sys.exit(
        f"エラー: {scope}--mode {b.mode} の予算（{b.describe(machine)}）に収まる組み合わせがありません"
        + (f"（固定: {fixed_text}）" if fixed_text else "")
        + f"。{need}{hint}。見積もりは {autoconfig_hint(m.key, b.mode)} で確認できます"
    )


def label(c: Candidate) -> str:
    """組み合わせの短い表記（例: DiT Q8_0 × TE Q8_0・full-layer）。"""
    te = "BF16（safetensors）" if c.te_quant == TE_BASE else c.te_quant
    return f"DiT {c.quant} × TE {te}・{c.offload}"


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


# qwen のベースモデル（ほかのスクリプトとの互換のために残す。モデル種別ごとの値は ModelType.base_*）
BASE_REPO = MODEL_TYPES["qwen"].base_repo
# ベースモデルから取得しないもの（BF16 の DiT と画像）。UC 版は text encoder・VAE・設定類を取得する
BASE_IGNORE = list(MODEL_TYPES["qwen"].base_ignore)
# TE・VAE も GGUF のリポジトリから読むモデル（Turbo 版）は、重みを取らず設定類だけを取得する
BASE_IGNORE_WEIGHTS = list(MODEL_TYPES["qwen"].base_ignore_weights)
BASE_BYTES_FALLBACK = TE_TOTAL + VAE + 50 * MIB
BASE_CONFIG_BYTES_FALLBACK = 50 * MIB


def base_repo(model: str | None = None) -> tuple[str, str | None]:
    """そのモデルのベースモデル（設定類を取るリポジトリ）と、固定するリビジョン（None なら main）。"""
    t = model_type_of(model)
    return t.base_repo, t.base_revision


def base_ignore(model: str | None = None) -> list[str]:
    """ベースモデルから取得しないもの（``snapshot_download`` の ``ignore_patterns``）。"""
    t = model_type_of(model)
    return list(t.base_ignore_weights if get_model(model).shared_files else t.base_ignore)


def base_snapshot(model: str | None = None) -> str:
    """取得済みのベースモデルのスナップショットのパス（``ModelType.base_subdir`` があれば、その中）。

    Raises:
        Exception: 未取得・不完全な場合（``huggingface_hub`` の例外）。
    """
    from huggingface_hub import snapshot_download

    repo, revision = base_repo(model)
    snap = snapshot_download(repo, revision=revision, ignore_patterns=base_ignore(model), local_files_only=True)
    sub = model_type_of(model).base_subdir
    if sub:
        snap = str(Path(snap) / sub)
    # リビジョンを固定すると、スナップショットのフォルダがあるだけで返る（一部のファイルしか無い場合も）。
    # パイプラインの目印（model_index.json）が無ければ未取得とみなす
    if not (Path(snap) / "model_index.json").is_file():
        raise FileNotFoundError(f"{repo} のスナップショットに model_index.json がありません: {snap}")
    return snap


def base_is_local(model: str | None = None) -> bool:
    """ベースモデル（モデルに要る分）を取得済みか（``serve.sh`` と同じ条件で HF キャッシュを見る）。"""
    try:
        base_snapshot(model)
    except Exception:  # noqa: BLE001  未取得・不完全なキャッシュはどれも「要取得」
        return False
    return True


def base_bytes(model: str | None = None) -> int:
    """ベースモデルの取得する分の大きさ。HF API で数え、取れなければ目安を返す。"""
    import fnmatch

    ignore = base_ignore(model)
    repo, revision = base_repo(model)
    try:
        from huggingface_hub import HfApi

        info = HfApi().model_info(repo, revision=revision, files_metadata=True, timeout=15)
        return sum(
            f.size or 0
            for f in info.siblings or []
            if not any(fnmatch.fnmatch(f.rfilename, pat) for pat in ignore)
        )
    except Exception:  # noqa: BLE001  オフラインなど
        return BASE_CONFIG_BYTES_FALLBACK if get_model(model).shared_files else BASE_BYTES_FALLBACK


def missing_shared(model: str | None = None) -> list[str]:
    """GGUF のリポジトリの、量子化によらないファイル（mmproj・VAE）のうち、キャッシュに無いもの。"""
    m = get_model(model)
    return [f for f, _ in m.shared_files if local_gguf(f, m.key) is None]


def pipeline_dir(model: str | None = None, transformer_dir: str | None = None, root: Path | None = None) -> Path:
    """サーバー・オフライン生成に渡すパイプラインのディレクトリを作って返す。

    ベースモデルのスナップショットの中身を並べ（シンボリックリンク）、TE・VAE も GGUF のリポジトリから読むモデルでは
    ``vae/`` を GGUF のリポジトリの ``vae/`` に差し替える。``transformer_dir`` を渡すと ``transformer/`` も差し替える
    （完全精度の DiT。serve.sh の ``QWEN_TRANSFORMER_DIR``）。

    MiniMax-H3（動画）は、ベースモデルの ``FL2VA/`` の中身を並べ、``video_vae/source/model.safetensors`` だけを
    GGUF のリポジトリの ``vae/source/model.safetensors`` にリンクする。vLLM-Omni はディレクトリの名前（``FL2VA``）で
    パーティションを決めるので、``<置き場所>/h3v/FL2VA`` を返す（#160）。

    同じ内容のディレクトリがすでにあればそのまま使う。作り直すときは一時ディレクトリに作ってから置き換える
    （別のサーバーが起動中に読んでいても、リンクが途中で消えないように）。

    Args:
        model: ``MODELS`` の名前（None で既定）。
        transformer_dir: 差し替える transformer のディレクトリ。
        root: 置き場所の親（既定はリポジトリの ``outputs/pipelines``）。

    Raises:
        SystemExit: ベースモデル・GGUF のリポジトリのファイルが足りない場合。
    """
    import tempfile

    m = get_model(model)
    try:
        base = Path(base_snapshot(m.key))
    except Exception:  # noqa: BLE001
        sys.exit(f"ベースモデル（{base_repo(m.key)[0]}）がキャッシュにありません。{env_hint(m.key)} scripts/download.sh で取得してください")
    t = MODEL_TYPES[m.model_type]
    # 名前 → リンク先。値が dict ならディレクトリを作り、その中を並べる
    links: dict[str, Path | dict] = {e.name: e for e in base.iterdir()}
    if m.shared_files:
        if missing := missing_shared(m.key):
            sys.exit(f"{m.label}の TE・VAE のファイルがキャッシュにありません（{' '.join(missing)}）。"
                     f"{env_hint(m.key)} scripts/download.sh で取得してください")
        if t.output == "video":
            vae = {e.name: e for e in (base / "video_vae").iterdir()}
            src = {e.name: e for e in (base / "video_vae" / "source").iterdir()} if (base / "video_vae" / "source").is_dir() else {}
            src["model.safetensors"] = gguf_snapshot(m.key) / VIDEO_VAE_FILE
            vae["source"] = src
            links["video_vae"] = vae
        else:
            links["vae"] = gguf_snapshot(m.key) / "vae"
    if transformer_dir:
        links["transformer"] = Path(transformer_dir).resolve()
    root = root or Path(__file__).resolve().parent.parent / "outputs" / "pipelines"
    if t.base_subdir:
        root = root / m.key
    dest = root / (t.base_subdir or (m.key + ("-transformer" if transformer_dir else "")))

    def same(d: Path, want: dict) -> bool:
        try:
            entries = {e.name: e for e in d.iterdir()}
        except OSError:
            return False
        if set(entries) != set(want):
            return False
        for name, target in want.items():
            e = entries[name]
            if isinstance(target, dict):
                if e.is_symlink() or not same(e, target):
                    return False
            elif not e.is_symlink() or Path(os.readlink(e)) != Path(target):
                return False
        return True

    def build(d: Path, want: dict) -> None:
        for name, target in want.items():
            if isinstance(target, dict):
                (d / name).mkdir()
                build(d / name, target)
            else:
                (d / name).symlink_to(target)

    if same(dest, links):
        return dest
    root.mkdir(parents=True, exist_ok=True)
    tmp = Path(tempfile.mkdtemp(prefix=f".{dest.name}-", dir=root))
    build(tmp, links)
    if dest.exists():
        old = Path(tempfile.mkdtemp(prefix=f".{dest.name}-old-", dir=root))
        dest.rename(old / dest.name)
        tmp.rename(dest)
        shutil.rmtree(old)
    else:
        tmp.rename(dest)
    return dest


def hf_cache_dir() -> Path:
    """HF キャッシュの場所（``HF_HUB_CACHE``・``HF_HOME`` を反映）。"""
    from huggingface_hub import constants

    return Path(constants.HF_HUB_CACHE)


def pick_te(pick: Candidate, model: Model) -> tuple[str, str, int] | None:
    """選んだ組み合わせの TE の GGUF（名前, ファイル名, バイト数）。ベースモデルの BF16 なら None。"""
    return next((t for t in model.te_quants if t[1] == pick.te_file), None) if pick.te_file else None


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
    te = pick_te(pick, model)
    if te and local_gguf(te[1], model.key) is None:
        gguf_needed = True
        gguf_size += te[2]
    if pick.tail_file and local_gguf(pick.tail_file, model.key) is None:
        gguf_needed = True
        gguf_size += pick.tail_bytes
    shared = dict(model.shared_files)
    for f in missing_shared(model.key):
        gguf_needed = True
        gguf_size += shared[f]
    base_needed = not base_is_local(model.key)
    cache = hf_cache_dir()
    probe = cache
    while not probe.exists() and probe != probe.parent:
        probe = probe.parent
    return {
        "gguf_needed": int(gguf_needed),
        "gguf_bytes": gguf_size if gguf_needed else 0,
        "base_needed": int(base_needed),
        "base_bytes": base_bytes(model.key) if base_needed else 0,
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
        "--model-type",
        default=None,
        choices=list(MODEL_TYPES),
        help=f"モデル種別（qwen: Qwen-Image-2.1、minimax: MiniMax-H3-Image、minimax-video: MiniMax-H3（動画）。既定は {DEFAULT_MODEL_TYPE}。"
        f"環境変数 {ENV_MODEL_TYPE} でも指定できる）",
    )
    p.add_argument(
        "--model",
        default=None,
        choices=list(MODELS),
        help="モデル種別の中の版（qwen は turbo・uc。既定はモデル種別の既定の版。qwen では環境変数 QWEN_MODEL でも指定できる）",
    )
    p.add_argument(
        "--mode",
        default=os.environ.get("QWEN_MODE") or DEFAULT_RUN_MODE,
        choices=list(RUN_MODES),
        help="選び方（accuracy: RAM 92%%・VRAM 97%% まで使って画質を優先、balance: RAM 60%%・VRAM 97%%。"
        f"既定は {DEFAULT_RUN_MODE}。環境変数 QWEN_MODE でも指定できる）",
    )
    p.add_argument("--quant", default=os.environ.get("QWEN_QUANT"), help="DiT の量子化を固定する（既定は自動）")
    p.add_argument("--te-quant", default=os.environ.get("QWEN_TE_QUANT"),
                   help="TE を固定する（GGUF の量子化。UC 版は使えない。既定は自動）")
    p.add_argument("--offload", default=os.environ.get("QWEN_OFFLOAD"), help="オフロード方式を固定する（既定は自動）")
    p.add_argument("--local", action="store_true", help="取得済み（HF キャッシュにある）GGUF の中から選ぶ")
    p.add_argument("--after", metavar="DIT:TE:OFFLOAD", default=None,
                   help="ロードに失敗した組。その 1 段下の組を選ぶ（setup.sh の fallback。#104）。--local は効かない")
    g = p.add_mutually_exclusive_group()
    g.add_argument("--json", action="store_true", help="JSON で出力する")
    g.add_argument("--env", action="store_true", help="シェルで eval できる形で出力する")
    g.add_argument("--plan", action="store_true", help="取得が要るもの・大きさ・空きディスクを、シェルで eval できる形で出力する")
    g.add_argument("--check-gpu", action="store_true",
                   help=f"使う GPU をほかのプロセスが使っていれば、案内を出して終了コード 1 で止まる（{ENV_ALLOW_BUSY_GPU}=1 なら警告だけ。#147）")
    args = p.parse_args()
    if args.check_gpu:
        sys.exit(check_gpu())
    args.model = get_model(args.model, args.model_type).key

    machine = detect_or_exit()
    b = budget(machine, args.mode)
    if args.after:
        failed = tuple(args.after.split(":"))
        if len(failed) != 3:
            p.error("--after は DIT:TE:OFFLOAD の形で指定してください")
        fb = fallback(machine, failed, args.quant, args.offload, model=args.model, mode=b.mode, te_quant=args.te_quant or "")
        if fb is None:
            sys.exit(f"DiT {failed[0]} × TE {failed[1]}・{failed[2]} より 1 段下で、--mode {b.mode} の予算"
                     f"（{b.describe(machine)}）に収まる組がありません")
        pick = fb
    else:
        pick = choose(machine, args.quant, args.offload, local_only=args.local, model=args.model, mode=b.mode,
                      te_quant=args.te_quant or "")
    model = MODELS[pick.model]
    mt = MODEL_TYPES[model.model_type]
    path = local_gguf(pick.gguf_file, pick.model)
    te = pick_te(pick, model)
    te_path = local_gguf(te[1], model.key) if te else None
    if args.plan:
        for k, v in download_plan(pick, model).items():
            print(f"PLAN_{k.upper()}={shlex.quote(str(v))}")
        print(f"PLAN_QUANT={pick.quant}")
        print(f"PLAN_TE_QUANT={pick.te_quant}")
        print(f"PLAN_OFFLOAD={pick.offload}")
        print(f"PLAN_GGUF_FILE={pick.gguf_file}")
        print(f"PLAN_TE_GGUF_FILE={pick.te_file}")
        print(f"PLAN_TE_TAIL_FILE={pick.tail_file}")
        return
    if args.env:
        print(f"RUN_MODE={b.mode}")
        print(f"MODEL_TYPE={mt.key}")
        print(f"MODEL={model.key}")
        print(f"MODEL_LABEL={shlex.quote(model.label)}")
        print(f"STEPS={model.steps}")
        print(f"CFG_SCALE={model.cfg_scale}")
        # 説明文・翻訳が使えるか（H3 は TE の残層を読むときだけ。#153）
        print(f"DESCRIBE={int(text_generation(pick, model))}")
        print(f"SERVE_NOTE={shlex.quote(mt.serve_note)}")
        # 作るもの（image / video）と、vLLM に足す引数（#160）
        print(f"OUTPUT={mt.output}")
        print(f"SERVE_ARGS={shlex.quote(' '.join(mt.serve_args))}")
        print(f"BASE_REPO={mt.base_repo}")
        print(f"BASE_REVISION={mt.base_revision or ''}")
        print(f"GGUF_REPO={model.repo}")
        print(f"GGUF_REVISION={model.revision}")
        print(f"QUANT={pick.quant}")
        print(f"GGUF_FILE={pick.gguf_file}")
        print(f"GGUF_PATH={shlex.quote(str(path)) if path else ''}")
        print(f"OFFLOAD={pick.offload}")
        print(f"TE_QUANT={te[0] if te else ''}")
        print(f"TE_GGUF_FILE={te[1] if te else ''}")
        print(f"TE_GGUF_PATH={shlex.quote(str(te_path)) if te_path else ''}")
        tail_path = local_gguf(pick.tail_file, model.key) if pick.tail_file else None
        print(f"TE_TAIL_FILE={pick.tail_file}")
        print(f"TE_TAIL_PATH={shlex.quote(str(tail_path)) if tail_path else ''}")
        print(f"SHARED_FILES={shlex.quote(' '.join(f for f, _ in model.shared_files))}")
        print(f"BASE_IGNORE={shlex.quote(' '.join(base_ignore(model.key)))}")
        print(f"EST_VRAM_GIB={pick.vram_bytes / GIB:.1f}")
        print(f"EST_RAM_GIB={pick.ram_bytes / GIB:.1f}")
        print(f"BUDGET={shlex.quote(b.describe(machine))}")
        print(f"PICK_LABEL={shlex.quote(label(pick))}")
        print(f"PICK_TE_QUANT={shlex.quote(pick.te_quant)}")
        # 段を下げた組（#160）は、ほかに収まる組が無いから選んだのではないので、#131 の案内を出さない
        print(f"PICK_LOW={int(pick.quant in AUTO_EXCLUDE and not pick.stepped_from)}")
        print(f"PICK_STEPPED_FROM={shlex.quote(pick.stepped_from)}")
        cfg = MODE_OFFLOAD_CONFIG[pick.offload]
        print(f"OFFLOAD_CONFIG='{json.dumps(cfg) if cfg else ''}'")
        return
    if args.json:
        print(json.dumps({"model_type": mt.key, "machine": asdict(machine), "budget": asdict(b), "choice": asdict(pick),
                          "gguf_path": str(path) if path else None, "te_gguf_path": str(te_path) if te_path else None,
                          "offload_config": MODE_OFFLOAD_CONFIG[pick.offload]}, ensure_ascii=False, indent=2))
        return

    print(f"CPU : {machine.cpu}（{machine.cpu_cores} スレッド, {machine.arch}）")
    print(f"RAM : {fmt(machine.ram_bytes)}")
    vram_desc = "メモリを RAM と共有" if machine.unified else f"VRAM {fmt(machine.vram_bytes)}"
    print(f"GPU : {machine.gpu_name}（{vram_desc}, compute capability {machine.compute_capability}）")
    if (n := gpu_count()) > 1:
        # 複数枚の並列化（--usp 2 など）は、worker ごとに text encoder などの重みを RAM に持つので、RAM を約 2 倍使う。
        # RTX 3060 12 GB×2・RAM 46.9 GiB では、どの並列化もロード中に RAM が足りなくなった（2026-11-10）
        print(f"      GPU は {n} 枚見えています。サーバーが使うのは 1 枚目だけで、上の見積もりも 1 枚分です"
              "（複数枚で並列化するときの注意は doc/setup.md「GPU が複数あるとき」）")
    if busy := busy_gpu_message(gpu_processes()):
        # 見積もりは総容量のままなので、サーバーの起動（setup.sh・serve.sh）はここで止まる（#147）
        print("      注意: " + "\n      ".join(busy.splitlines()[:-1]))
        if os.environ.get(ENV_ALLOW_BUSY_GPU) == "1":
            print(f"      {ENV_ALLOW_BUSY_GPU}=1 なので、サーバーは起動します（見積もりは GPU の総容量のままです）")
        else:
            print("      このままでは、サーバーの起動の前に止まります（--gpu で別の GPU を選ぶか、--allow-busy-gpu）")
    print(f"モデル: {model.label}（モデル種別 {mt.key}。{model.repo}@{model.revision[:7]}、"
          f"既定 {model.steps} ステップ・CFG {model.cfg_scale}）")
    if mt.serve_note:
        print(f"      注意: {mt.serve_note}（見積もりと取得はできます）")
    if mt.estimate_note:
        print(f"      {mt.estimate_note}")
    print(f"モード: {b.mode}（予算 {b.describe(machine)}）")
    print()
    have = set(local_quants(model.key))
    tes = [te_quant_choice(model.key, args.te_quant)] if args.te_quant not in (None, "", "auto") else te_options(model.key)
    ranked = sorted(
        (c for c in candidates(machine, model.key, mode=b.mode, tes=tes)
         if c.quant not in UNSUPPORTED
         and (args.quant not in (None, "", "auto") or c.quant not in AUTO_EXCLUDE or pick.quant in AUTO_EXCLUDE)),
        key=lambda c: (not c.fits, *rank_key(c)),
    )
    print(f"画質の高い順（予算に収まるもの。上位 {TOP_N} 件）")
    print(f"{'DiT':<8}{'TE':<18}{'オフロード':<12}{'段':<3}{'画質':>7}{'VRAM 見積':>11}{'RAM 見積':>11}  取得済  判定")
    shown = [c for c in ranked if c.fits][:TOP_N]
    if pick not in shown:
        shown.append(pick)
    for c in shown:
        mark = "選択" if c == pick else ("収まる" if c.fits else "-")
        got = "○" if c.quant in have and (not c.te_file or local_gguf(c.te_file, model.key)) else "-"
        q = "基準" if c.quality >= QUALITY_REFERENCE else (f"{c.quality:.1f}" if model.measured_quality else "-")
        te_label = c.te_quant
        print(f"{c.quant:<8}{te_label:<18}{c.offload:<12}{'AB'[c.tier]:<3}{q:>7}{fmt(c.vram_bytes):>11}"
              f"{fmt(c.ram_bytes):>11}  {got:^6}  {mark}")
    print(f"（画質は {mt.quality_source} から推定した文字からの生成の PSNR、dB。段 A = DiT が Q6_K 以上・TE が IQ4_XS 以上）")
    print()
    for q, why in UNSUPPORTED.items():
        print(f"× {q}: {why}")
    for q in sorted(AUTO_EXCLUDE & {c[0] for c in model.quants}, key=QUANT_NAMES.index):
        print(f"△ DiT {q}: {exclude_reason(q, model.key)}")
    if pick.quant in AUTO_EXCLUDE and args.quant in (None, "", "auto") and not pick.stepped_from:
        print("※ ほかに予算に収まる組が無いので、自動では選ばない IQ3・IQ2 系から選びました（#131）")
    print(f"→ {label(pick)}（VRAM {fmt(pick.vram_bytes)}・RAM {fmt(pick.ram_bytes)}）")
    if pick.stepped_from:
        print(f"  {mt.label}は、動画の長さ・解像度で使うメモリが増えるので、予算に収まる最良の組（{pick.stepped_from}）から"
              f" {mt.accuracy_step_down} 段下げました（#160。量子化は QWEN_QUANT・QWEN_TE_QUANT で指定できます）")
    print(f"  DiT: {path}" if path else f"  DiT: 未取得（{pick.gguf_file}）")
    if te:
        print(f"  TE : {te_path}" if te_path else f"  TE : 未取得（{te[1]}）")
    if model.te_tails:
        # TE の残層（#153）。読めば説明文・翻訳が使える
        if pick.tail_file:
            tail_path = local_gguf(pick.tail_file, model.key)
            print(f"  残層: {tail_path}" if tail_path else f"  残層: 未取得（{pick.tail_file}）")
            print(f"  説明文・翻訳: 使える（TE の残層 {fmt(pick.tail_bytes)} を RAM に置く。見積もりに含めた）")
        elif not text_enabled():
            print(f"  説明文・翻訳: 使わない（{ENV_H3_TEXT}=0）")
        else:
            print(f"  説明文・翻訳: 使えない（TE の残層を足すと --mode {b.mode} の予算に収まらない）")


TOP_N = 8


if __name__ == "__main__":
    main()
