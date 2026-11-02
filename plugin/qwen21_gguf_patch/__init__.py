"""Qwen-Image-2.1 を GGUF・VRAM 16GB で動かすための vLLM-Omni 向けパッチ。

vLLM-Omni 0.32.0 の ``QwenImage21Pipeline`` には、次の 3 つの問題がある。

1. グローバルの量子化設定を Qwen3-VL text encoder にもそのまま渡す。事前量子化形式は
   ``PRE_QUANTIZED_METHODS`` に入っていれば text encoder 側で外されるが、``gguf`` は登録されていない。
   そのため BF16 の text encoder に GGUF 用の重み枠が作られ、読み込みが失敗する。
2. CPU オフロードを指定しても、初期化時に text encoder（BF16・17.5GB）と VAE を ``.to(self.device)`` で
   GPU に載せる。初代 Qwen-Image にはオフロード時に CPU へ置く修正（#7555）があるが、2.1 には無い。
3. text encoder を層単位でオフロードするための ``OffloadPlan`` が宣言されていない。text encoder は
   単体で 16GB を超えるので、モデル単位の入れ替えでは GPU に載らない。
4. 層単位オフロードは 1 層分の重みをデータ型ごとに隙間なく詰めて転送する。GGUF の DiT を層単位で流すと、
   量子化済みの重み（uint8）の先頭が 16 バイト境界からずれ、GGUF の Triton カーネルが ``misaligned address`` で落ちる。

``vllm.general_plugins`` のエントリポイントとして登録するので、エンジンのワーカープロセスでも読み込まれる。

Patches vLLM-Omni 0.32.0 so Qwen-Image-2.1 runs with a GGUF transformer on 8-16 GB GPUs.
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
        _patch_layerwise_alignment()
    except ImportError:
        return


# 層単位オフロードで詰め直すときの、各テンソル先頭の境界（バイト）。CUDA の割り当て粒度に合わせる
_LAYERWISE_ALIGN_BYTES = 256


def _patch_layerwise_alignment() -> None:
    """層単位オフロードの詰め直しで、各テンソルの先頭を 256 バイト境界に揃える（問題 4）。

    vLLM-Omni 0.32.0 の ``LayerwiseOffloadHook._to_cpu`` は、1 層分のパラメータをデータ型ごとに 1 本の
    連続領域へ隙間なく詰め、GPU 側ではその領域を ``offset`` で切り出して各パラメータの実体にする。
    GGUF の DiT では ``uint8`` の領域に ``qweight``（量子化済みの重み）と 1 バイトの ``qweight_type`` が
    交互に並ぶため、後続の ``qweight`` の先頭が 16 バイト境界からずれ、GGUF の Triton カーネルが
    ``misaligned address`` で落ちる。各テンソルの開始位置を境界まで詰め物で進めれば揃う。

    環境変数 ``QWEN21_LAYERWISE_ALIGN=0`` で無効にできる（原因の切り分け用）。

    Raises:
        ImportError: 対象モジュールが無い場合（呼び出し側で握りつぶす）。
    """
    import os

    import torch
    from vllm_omni.diffusion.offloader import layerwise_backend as lb

    hook_cls = lb.LayerwiseOffloadHook
    if getattr(hook_cls, "_qwen21_align_patched", False):
        return
    enabled = os.environ.get("QWEN21_LAYERWISE_ALIGN", "1") != "0"
    logged = {"done": False}

    def _to_cpu(params, bufs, pin_memory=True):
        dtype_cpu_flattened_weights = {}
        dtype_metadata = {}
        targets_to_offload = []
        unaligned = total = 0
        for dtype, named_weights in lb.group_named_tensors_by_dtype(params, bufs).items():
            specs = lb.describe_tensor_storage(named_weights)
            elem = torch.empty((), dtype=dtype).element_size()
            align = max(1, _LAYERWISE_ALIGN_BYTES // elem) if enabled else 1
            offsets, cursor, packed_cursor = [], 0, 0
            for spec in specs:
                # 詰め物なしで並べた場合に 16 バイト境界からずれるかを数える（ログ用）
                total += 1
                unaligned += (packed_cursor * elem) % 16 != 0
                packed_cursor += spec.storage_numel
                cursor = -(-cursor // align) * align
                offsets.append(cursor)
                cursor += spec.storage_numel
            cpu_tensor = torch.empty(cursor, dtype=dtype, device="cpu", pin_memory=pin_memory)
            for spec, offset in zip(specs, offsets):
                flat = lb.flatten_physical_storage(spec.value, spec.storage_numel)
                cpu_tensor[offset : offset + spec.storage_numel].copy_(flat)
                dtype_metadata.setdefault(dtype, []).append(lb.tensor_storage_metadata(spec, offset, include_device=True))
                targets_to_offload.append(spec.target)
            dtype_cpu_flattened_weights[dtype] = cpu_tensor
        lb.clear_tensor_storage(targets_to_offload)
        if unaligned and not logged["done"]:
            # 境界からずれるテンソルを含む最初の層についてだけ記録する
            logged["done"] = True
            logger.warning(
                "qwen21_gguf_patch: layerwise align=%s; without padding %d/%d tensors in this block "
                "would start off a 16-byte boundary (dtypes: %s)",
                f"{_LAYERWISE_ALIGN_BYTES}B" if enabled else "off",
                unaligned,
                total,
                ", ".join(str(d) for d in dtype_cpu_flattened_weights),
            )
        return dtype_cpu_flattened_weights, dtype_metadata

    hook_cls._to_cpu = staticmethod(_to_cpu)
    hook_cls._qwen21_align_patched = True
