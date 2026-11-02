"""Qwen-Image-2.1 を GGUF・VRAM 16GB で動かすための vLLM-Omni 向けパッチ。

vLLM-Omni 0.32.0 の ``QwenImage21Pipeline`` には、次の 3 つの問題がある。

1. グローバルの量子化設定を Qwen3-VL text encoder にもそのまま渡す。事前量子化形式は
   ``PRE_QUANTIZED_METHODS`` に入っていれば text encoder 側で外されるが、``gguf`` は登録されていない。
   そのため BF16 の text encoder に GGUF 用の重み枠が作られ、読み込みが失敗する。
2. CPU オフロードを指定しても、初期化時に text encoder（BF16・17.5GB）と VAE を ``.to(self.device)`` で
   GPU に載せる。初代 Qwen-Image にはオフロード時に CPU へ置く修正（#7555）があるが、2.1 には無い。
3. text encoder を層単位でオフロードするための ``OffloadPlan`` が宣言されていない。text encoder は
   単体で 16GB を超えるので、モデル単位の入れ替えでは GPU に載らない。

``vllm.general_plugins`` のエントリポイントとして登録するので、エンジンのワーカープロセスでも読み込まれる。

Patches vLLM-Omni 0.32.0 so Qwen-Image-2.1 runs with a GGUF transformer on a 16 GB GPU.
"""

from __future__ import annotations

import functools
import logging

logger = logging.getLogger(__name__)

# Qwen3-VL text encoder 内で層単位に流すブロック列（HF transformers 5.x のモジュール構成）
_TEXT_ENCODER_BLOCK_ATTRS = ("model.language_model.layers", "model.visual.blocks")


def _register_gguf_as_prequantized() -> None:
    """``gguf`` を事前量子化形式に加え、text encoder を BF16 のまま読ませる（問題 1）。"""
    from vllm_omni.quantization import component_config

    if "gguf" not in component_config.PRE_QUANTIZED_METHODS:
        component_config.PRE_QUANTIZED_METHODS = component_config.PRE_QUANTIZED_METHODS | {"gguf"}


def _patch_pipeline() -> None:
    """初期化を CPU 上で行い、text encoder の層単位オフロードを宣言する（問題 2・3）。

    Raises:
        ImportError: 対象モジュールが無い場合（呼び出し側で握りつぶす）。
    """
    import torch
    from vllm_omni.diffusion.models.qwen_image_21 import pipeline_qwen_image_21 as mod
    from vllm_omni.diffusion.offloader import OffloadPlan
    from vllm_omni.diffusion.offloader.config import offload_enabled

    cls = mod.QwenImage21Pipeline
    if getattr(cls, "_qwen21_patch_applied", False):
        return

    cls._offload_plan = OffloadPlan(
        encoder_component_types={"text_encoder": "text_encoder"},
        encoder_block_attrs={"text_encoder": _TEXT_ENCODER_BLOCK_ATTRS},
    )

    orig_init = cls.__init__

    @functools.wraps(orig_init)
    def __init__(self, *args, **kwargs):  # noqa: N807
        od_config = kwargs.get("od_config", args[0] if args else None)
        if od_config is None or not offload_enabled(od_config):
            return orig_init(self, *args, **kwargs)
        # 初期化中だけ get_local_device を CPU に向け、text encoder と VAE を CPU 上に作る。
        # 常駐させるモジュールは、オフロードの準備段階で GPU へ移される。
        real_get_local_device = mod.get_local_device
        mod.get_local_device = lambda: torch.device("cpu")
        try:
            orig_init(self, *args, **kwargs)
        finally:
            mod.get_local_device = real_get_local_device
        self.device = real_get_local_device()
        logger.info("qwen21_gguf_patch: built text encoder / VAE on CPU for offload (device=%s)", self.device)

    cls.__init__ = __init__
    cls._qwen21_patch_applied = True


def register() -> None:
    """パッチを適用する（冪等）。vLLM-Omni が無い環境では何もしない。"""
    try:
        _register_gguf_as_prequantized()
        _patch_pipeline()
    except ImportError:
        return
