"""Qwen-Image-2.1 を GGUF・VRAM 16GB で動かすための vLLM-Omni 向けパッチ。

vLLM-Omni の ``QwenImage21Pipeline``（と vllm-gguf-plugin 0.0.5）には、次の問題がある。0.32.0 で見つけ、
MiniMax-H3-Image に対応した main の ``fc308a7``（vLLM 0.33.0。#90）でも変わっていないことを確かめた。

1. グローバルの量子化設定を Qwen3-VL text encoder にもそのまま渡す。事前量子化形式は
   ``PRE_QUANTIZED_METHODS`` に入っていれば text encoder 側で外されるが、``gguf`` は登録されていない。
   そのため BF16 の text encoder に GGUF 用の重み枠が作られ、読み込みが失敗する。
2. CPU オフロードを指定しても、初期化時に text encoder（BF16・17.5GB）と VAE を ``.to(self.device)`` で
   GPU に載せる。初代 Qwen-Image にはオフロード時に CPU へ置く修正（#7555）があるが、2.1 には無い。
3. text encoder を層単位でオフロードするための ``OffloadPlan`` が宣言されていない。text encoder は
   単体で 16GB を超えるので、モデル単位の入れ替えでは GPU に載らない。
4. 層単位オフロードは 1 層分の重みをデータ型ごとに隙間なく詰めて転送する。GGUF の DiT を層単位で流すと、
   量子化済みの重み（uint8）の先頭が 16 バイト境界からずれ、GGUF の Triton カーネルが ``misaligned address`` で落ちる。
5. vllm-gguf-plugin の拡散モデル用 ``DiffusionGGUFLinearMethod.apply`` は、q・k・v で量子化方式が混在する融合層
   （Q5_K_M・Q4_K_M の ``to_qkv``）でシャードごとの出力を ``axis=1`` で連結する。入力は ``(B, L, C)`` の 3 次元なので
   トークンの軸で連結されて ``(B, 3L, C)`` になり、``qkv.split`` で落ちる（#8）。
6. ComfyUI 形式の GGUF（abenzerps の Turbo 版など）は、テンソル名に ``model.diffusion_model.`` の接頭辞が付き、
   RMSNorm の重み（``attn.norm_q`` / ``attn.norm_k``）まで Q8_0 などに量子化されている。vllm-gguf-plugin の
   Qwen-Image 用アダプタは接頭辞を外さず、量子化された 1 次元の重みを受け取る先も無いので、読み込みが失敗する（#11）。
7. vllm-gguf-plugin 0.0.5 の CUDA カーネルは、IQ3_S の表（``iq3xs_grid``）の 150 箇所が誤っていて、約 4% の要素が
   最大 3.3% 大きく復元される（#83。上流の vllm-project/vllm-gguf-plugin#136 で修正済み・未リリース）。
   dequant だけでなく、量子化のまま計算する行列積（GEMV の ``mmvq``）も同じ表を使う。TE を 1 トークンずつ動かす生成
   （説明文・翻訳）はこちらを通るので、IQ3_S の行列積も Triton 版に替える。
8. TE（Qwen3-VL）は BF16 の safetensors（16.4GB）でしか読めず、RAM の大半を占める。環境変数 ``QWEN_TE_GGUF`` で
   llama.cpp 形式の GGUF を指定したときは、言語側を量子化したまま組み立てる（``te_gguf.py``、#82）。
9. vllm-gguf-plugin 0.0.5 の CUDA 拡張は CUDA 13 向けで、cu129 版の環境（ドライバが CUDA 12.x）では読み込めず、
   dequant はすべて Triton 版になる。Triton 版の IQ 系は、最初の呼び出しで gguf-py の表を numpy で作る。これが
   DiT の ``torch.compile`` の中で起きると dynamo が扱えずに落ちる（オフロードなしで DiT が IQ 系・TE が IQ 系以外の組）。
   Triton 版を通る IQ 系の dequant は、compile の外で動かす。
10. 層単位オフロードは 1 層分の詰め直し先を ``torch.empty(..., pin_memory=True)`` で取る。PyTorch の pinned memory の
    割り当ては 2 の累乗に切り上げられるため、層の大きさによっては RAM を最大で 2 倍近く使う（#95。IQ3_S の DiT・TE で
    重みは計 21.5GB なのに 41GB を超えた）。普通に取った領域を ``cudaHostRegister`` で pin し、大きさどおりにする。

MiniMax-H3-Image の DiT・TE を自作の GGUF（#89）から読むためのパッチは ``h3_gguf.py``（#91）。H3-Image のクラスにだけ当てる。

``vllm.general_plugins`` のエントリポイントとして登録するので、エンジンのワーカープロセスでも読み込まれる。

Patches vLLM-Omni (0.32.0 / main fc308a7) so Qwen-Image-2.1 runs with a GGUF transformer on 8-16 GB GPUs.
"""

from __future__ import annotations

import contextlib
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
        with _text_encoder_from_gguf(mod):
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


@contextlib.contextmanager
def _text_encoder_from_gguf(mod):
    """``QWEN_TE_GGUF`` が指定されていれば、初期化の間だけ TE の読み込みを GGUF からの組み立てに替える（問題 8・#82）。

    パイプラインは ``Qwen3VLForConditionalGeneration.from_pretrained`` を呼ぶ時点でモジュールの名前を引くので、
    その名前を、``from_pretrained`` だけを持つ代わりのクラスに一時的に差し替える。
    """
    from .te_gguf import build_text_encoder, te_gguf_path

    path = te_gguf_path()
    if path is None:
        yield
        return

    class _GGUFTextEncoder:
        @staticmethod
        def from_pretrained(model, *args, subfolder="text_encoder", local_files_only=False, **kwargs):
            return build_text_encoder(path, model, subfolder=subfolder, local_files_only=local_files_only)

    real = mod.Qwen3VLForConditionalGeneration
    mod.Qwen3VLForConditionalGeneration = _GGUFTextEncoder
    try:
        yield
    finally:
        mod.Qwen3VLForConditionalGeneration = real


def register() -> None:
    """パッチを適用する（冪等）。vLLM-Omni が無い環境では何もしない。"""
    try:
        _register_gguf_as_prequantized()
        _patch_pipeline()
        _patch_layerwise_alignment()
        _patch_gguf_mixed_shard_concat()
        _patch_qwen_image_gguf_adapter()
        _patch_iq3s_dequant()
        _patch_iq3s_matmul()
    except ImportError:
        return
    from . import describe, h3_gguf, server_info, translate

    describe.register()
    translate.register()
    server_info.register()
    h3_gguf.register()


# 層単位オフロードで詰め直すときの、各テンソル先頭の境界（バイト）。CUDA の割り当て粒度に合わせる
_LAYERWISE_ALIGN_BYTES = 256


def _patch_layerwise_alignment() -> None:
    """層単位オフロードの詰め直しで、各テンソルの先頭を 256 バイト境界に揃える（問題 4）。

    vLLM-Omni（0.32.0・fc308a7）の ``LayerwiseOffloadHook._to_cpu`` は、1 層分のパラメータをデータ型ごとに 1 本の
    連続領域へ隙間なく詰め、GPU 側ではその領域を ``offset`` で切り出して各パラメータの実体にする。
    GGUF の DiT では ``uint8`` の領域に ``qweight``（量子化済みの重み）と 1 バイトの ``qweight_type`` が
    交互に並ぶため、後続の ``qweight`` の先頭が 16 バイト境界からずれ、GGUF の Triton カーネルが
    ``misaligned address`` で落ちる。各テンソルの開始位置を境界まで詰め物で進めれば揃う。

    詰め直し先は ``_pinned_empty`` で、切り上げずに pin する（問題 10）。

    環境変数 ``QWEN21_LAYERWISE_ALIGN=0`` で境界合わせを、``QWEN21_PIN_REGISTER=0`` で切り上げない pin を無効にできる
    （原因の切り分け用）。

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
    register = os.environ.get("QWEN21_PIN_REGISTER", "1") != "0"
    logged = {"done": False}

    def _pinned_empty(numel, dtype, pin_memory):
        """CPU のテンソルを取る。pin するときは、PyTorch の割り当て（2 の累乗に切り上げ）を通さない。

        登録した領域はサーバーが終わるまで使うので、登録は解除しない。登録に失敗したら PyTorch の割り当てに戻す。
        """
        if not pin_memory or not register:
            return torch.empty(numel, dtype=dtype, device="cpu", pin_memory=pin_memory)
        t = torch.empty(numel, dtype=dtype, device="cpu")
        nbytes = t.numel() * t.element_size()
        if nbytes == 0:
            return t
        err = torch.cuda.cudart().cudaHostRegister(t.data_ptr(), nbytes, 0)
        if err != torch.cuda.cudart().cudaError.success:
            logger.warning("qwen21_gguf_patch: cudaHostRegister failed (%s); falling back to pin_memory=True", err)
            return torch.empty(numel, dtype=dtype, device="cpu", pin_memory=True)
        return t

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
            cpu_tensor = _pinned_empty(cursor, dtype, pin_memory)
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


def _patch_gguf_mixed_shard_concat() -> None:
    """量子化方式が混在する融合層の出力を、最後の軸で連結するように直す（問題 5）。

    ``DiffusionGGUFLinearMethod.apply`` のうち、シャードごとに計算して連結する分岐だけを置き換える。
    全シャードが同じ量子化方式の層や、融合していない層は元の処理に任せる。

    Raises:
        ImportError: 対象モジュールが無い場合（呼び出し側で握りつぶす）。
    """
    import torch
    from vllm_gguf_plugin.quantization import diffusion_config as dc

    cls = dc.DiffusionGGUFLinearMethod
    if getattr(cls, "_qwen21_concat_patched", False):
        return
    orig_apply = cls.apply

    @functools.wraps(orig_apply)
    def apply(self, layer, x, bias=None):
        shard_id = getattr(layer.qweight, "shard_id", [])
        if not shard_id:
            return orig_apply(self, layer, x, bias)
        shard_id = ["q", "k", "v"] if "q" in shard_id else shard_id
        type_param = layer.qweight_type
        fallback = getattr(type_param, "weight_type", None)
        if fallback is None:
            fallback = next(iter(type_param.shard_weight_type.values()))
        types = [type_param.shard_weight_type.get(idx, fallback) for idx in shard_id]
        if len(set(types)) == 1:
            return orig_apply(self, layer, x, bias)
        qweight = layer.qweight
        result = []
        for idx, qweight_type in zip(shard_id, types):
            start, end, size = qweight.shard_offset_map[idx]
            result.append(dc.dequant_gemm_gguf(x, qweight[start:end, :size].contiguous(), qweight_type))
        out = torch.cat(result, dim=-1)
        if bias is not None:
            out.add_(bias)
        return out

    cls.apply = apply
    cls._qwen21_concat_patched = True


# ggml の型番号（gguf.GGMLQuantizationType.IQ3_S）
_GGML_TYPE_IQ3_S = 21
# IQ 系の型番号（IQ2_XXS・IQ2_XS・IQ3_XXS・IQ1_S・IQ4_NL・IQ3_S・IQ2_S・IQ4_XS・IQ1_M）。Triton 版は gguf-py の表を使う
_GGML_TYPES_IQ = frozenset({16, 17, 18, 19, 20, 21, 22, 23, 29})


def _patch_iq3s_dequant() -> None:
    """IQ3_S の dequant を Triton 版に替え、Triton 版を通る IQ 系の dequant を compile の外で動かす（問題 7・9）。

    拡散モデルの GGUF の線形層は、どれも ``ops.ggml_dequantize`` → GEMM で計算する（``dequant_gemm_gguf``）。
    IQ3_S は、CUDA カーネルの表が誤っているので Triton 版を通す（問題 7）。Triton 版は gguf-py の表（``IQ3_S.grid``）を
    使うので正しい。ただし Python で書かれていて、最初の呼び出しで numpy の表を作る。vLLM-Omni が DiT にかける
    ``torch.compile`` から追われると、numpy の表を扱えずに落ちる。そのため ``torch.compiler.disable`` で包む。
    CUDA 拡張が読み込めない環境（cu129 版、問題 9）では、ほかの IQ 系も Triton 版を通るので、同じく compile の外で動かす。
    CUDA カーネルで計算する型と IQ 系以外の型は元の処理のまま。上流が修正版をリリースして入れ替えたら外す。

    Raises:
        ImportError: 対象モジュールが無い場合（呼び出し側で握りつぶす）。
    """
    import torch
    from vllm_gguf_plugin import ops
    from vllm_gguf_plugin.triton.dequantize.interface import ggml_dequantize_triton

    if getattr(ops.ggml_dequantize, "_qwen21_iq3s_patched", False):
        return
    orig_dequantize = ops.ggml_dequantize

    @torch.compiler.disable
    def _dequantize_triton_eager(W, quant_type, m, n, dtype):
        return ggml_dequantize_triton(W, quant_type, m, n, dtype)

    @functools.wraps(orig_dequantize)
    def ggml_dequantize(W, quant_type, m, n, dtype):
        qt = int(quant_type)
        if qt == _GGML_TYPE_IQ3_S or (
            qt in _GGML_TYPES_IQ and not ops._cuda_kernel_available("ggml_dequantize", qt)
        ):
            return _dequantize_triton_eager(W, quant_type, m, n, dtype)
        return orig_dequantize(W, quant_type, m, n, dtype)

    ggml_dequantize._qwen21_iq3s_patched = True
    ops.ggml_dequantize = ggml_dequantize


def _patch_iq3s_matmul() -> None:
    """IQ3_S の行列積（``ggml_mul_mat_vec_a8``・``ggml_mul_mat_a8``）を Triton 版に替える（問題 7）。

    vllm-gguf-plugin の ``_fused_mul_mat_gguf`` は、トークン数が少ないときに CUDA の GEMV（``mmvq``）で量子化のまま
    計算する。この CUDA カーネルも dequant と同じ誤った表を使うので、IQ3_S の TE で説明文・翻訳を作ると結果がずれる。
    IQ3_S だけ、Triton 版の dequant（gguf-py の表を使うので正しい）で BF16 に戻してから行列積をする。Triton 版の GEMM
    （``ggml_mul_mat_a8_triton``）も正しいが、RTX 4090 Laptop で 1 トークンあたり 10〜25 倍遅く（4096×12288 で 12.4ms 対 0.5ms）、
    説明文 64 トークンに 78 秒かかったので使わない。dequant と同じく ``torch.compiler.disable`` で包む。ほかの型は元の処理のまま。

    Raises:
        ImportError: 対象モジュールが無い場合（呼び出し側で握りつぶす）。
    """
    import torch
    from vllm_gguf_plugin import ops
    from vllm_gguf_plugin.triton.dequantize.interface import ggml_dequantize_triton

    @torch.compiler.disable
    def _mul_mat_iq3s(W, X, quant_type, row):
        # IQ3_S は 256 要素を 110 バイトに詰める
        cols = W.shape[1] // 110 * 256
        weight = ggml_dequantize_triton(W, quant_type, row, cols, X.dtype)
        return X @ weight.T

    for name in ("ggml_mul_mat_vec_a8", "ggml_mul_mat_a8"):
        orig = getattr(ops, name)
        if getattr(orig, "_qwen21_iq3s_patched", False):
            continue

        def make(orig):
            @functools.wraps(orig)
            def wrapper(W, X, quant_type, row):
                if int(quant_type) == _GGML_TYPE_IQ3_S:
                    return _mul_mat_iq3s(W, X, quant_type, row)
                return orig(W, X, quant_type, row)

            wrapper._qwen21_iq3s_patched = True
            return wrapper

        setattr(ops, name, make(orig))


_COMFY_PREFIX = "model.diffusion_model."


def _patch_qwen_image_gguf_adapter() -> None:
    """ComfyUI 形式の Qwen-Image GGUF を読めるようにする（問題 6）。

    - テンソル名の先頭の ``model.diffusion_model.`` を外す（BF16 のまま置く層の判定に使う名前も同じ）
    - 量子化された 1 次元のテンソル（RMSNorm の重み）は、読み込み時に BF16 へ逆量子化して通常の重みとして渡す

    接頭辞も量子化された 1 次元のテンソルも無い GGUF（UC 版など）では、元の処理と同じ結果になる。

    Raises:
        ImportError: 対象モジュールが無い場合（呼び出し側で握りつぶす）。
    """
    import gguf
    import torch
    from vllm_gguf_plugin.weights_adapter.diffusion import base
    from vllm_gguf_plugin.weights_adapter.diffusion import qwen_image as qi

    cls = qi.QwenImageDiffusionGGUFAdapter
    if getattr(cls, "_qwen21_comfy_patched", False):
        return

    def _dequant_targets(gguf_file: str) -> dict[str, gguf.GGMLQuantizationType]:
        """量子化された 1 次元のテンソル（元の名前 → 量子化方式）を返す。"""
        reader = gguf.GGUFReader(gguf_file)
        return {
            t.name: t.tensor_type
            for t in reader.tensors
            if t.tensor_type.name not in base.UNQUANTIZED_GGUF_TYPE_NAMES and len(t.shape) == 1
        }

    def weights_iterator(self):
        targets = _dequant_targets(self.gguf_file)
        qtype_names = {name.replace("weight", "qweight_type"): name for name in targets}
        qweight_names = {name.replace("weight", "qweight"): name for name in targets}
        converted = 0
        for name, tensor in base.gguf_quant_weights_iterator(self.gguf_file):
            if name in qtype_names:
                continue  # 逆量子化して渡すので、量子化方式の情報は要らない
            if name in qweight_names:
                orig = qweight_names[name]
                data = gguf.quants.dequantize(tensor.numpy(), targets[orig])
                tensor = torch.from_numpy(data.astype("float32").reshape(-1)).to(torch.bfloat16)
                name = orig
                converted += 1
            yield name.removeprefix(_COMFY_PREFIX), tensor
        if converted:
            logger.info("qwen21_gguf_patch: dequantized %d 1-D GGUF tensors (RMSNorm weights) to BF16", converted)

    orig_unquantized = cls.unquantized_weight_names

    def unquantized_weight_names(self):
        for name in orig_unquantized(self):
            yield name.removeprefix(_COMFY_PREFIX)

    cls.weights_iterator = weights_iterator
    cls.unquantized_weight_names = unquantized_weight_names
    cls._qwen21_comfy_patched = True
