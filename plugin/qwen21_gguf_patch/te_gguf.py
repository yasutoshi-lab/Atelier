"""TE（Qwen3-VL text encoder）を GGUF から組み立てる（#82）。

環境変数 ``QWEN_TE_GGUF`` に llama.cpp 形式の GGUF（``convert_hf_to_gguf.py`` → ``llama-quantize`` で作った
言語側のファイル）のパスを指定すると、パイプラインが ``Qwen3VLForConditionalGeneration.from_pretrained`` で
BF16 の TE（16.4GB）を読む代わりに、次のように組み立てる。

- 重みを持たない空のモデルを作る（``accelerate.init_empty_weights``。バッファは CPU に作る）
- 言語側の線形層（q/k/v/o、gate/up/down）と ``lm_head`` を ``GGUFLinear`` に差し替え、量子化済みの重み（uint8）を
  そのまま持たせる。計算は vllm-gguf-plugin の ``_fused_mul_mat_gguf``（トークン数に応じて量子化のままの GEMV・GEMM か、
  dequant → GEMM を選ぶ）
- 埋め込み・norm など線形層以外は、GGUF から BF16 に戻して入れる
- ビジョン部（``model.visual.*``）は量子化しない設計（vLLM-Omni と同じ）なので、元の safetensors から BF16 で読む

GGUF のテンソル名は gguf-py の対応表（``MODEL_ARCH.QWEN3VL``）で HF の名前に戻す。llama.cpp の変換は Qwen3 系の
q・k を並べ替えない（NEOX 形式の RoPE）ので、値はそのまま使える。
"""

from __future__ import annotations

import glob
import logging
import os

import numpy as np

logger = logging.getLogger(__name__)

ENV_TE_GGUF = "QWEN_TE_GGUF"

# 受け付けない量子化の型。IQ3_S は vllm-gguf-plugin 0.0.5 の CUDA カーネルの表が誤っているが、
# dequant と行列積の両方を Triton 版に替えるパッチ（__init__.py の問題 7）で正しく計算できるので、受け付ける
_REJECTED_TYPES: set[str] = set()


def te_gguf_path() -> str | None:
    """環境変数で指定された TE の GGUF のパス。指定が無ければ None。"""
    path = os.environ.get(ENV_TE_GGUF, "").strip()
    return path or None


def _gguf_linear_class():
    import torch
    from torch import nn

    class GGUFLinear(nn.Module):
        """量子化済みの重み（uint8、行ごとにブロックを並べたもの）を持つ線形層。バイアスは持たない（Qwen3 は無い）。"""

        def __init__(self, qweight: torch.Tensor, qweight_type: int, in_features: int, out_features: int):
            super().__init__()
            self.in_features = in_features
            self.out_features = out_features
            self.qweight_type = int(qweight_type)
            # Parameter にしておくと、.to() と層単位オフロードの転送の対象になる
            self.qweight = nn.Parameter(qweight, requires_grad=False)

        def forward(self, x: torch.Tensor) -> torch.Tensor:
            shape = x.shape
            y = torch.ops.vllm._fused_mul_mat_gguf(x.reshape(-1, shape[-1]).contiguous(), self.qweight, self.qweight_type)
            return y.reshape(*shape[:-1], self.out_features)

        def extra_repr(self) -> str:
            return f"in_features={self.in_features}, out_features={self.out_features}, qweight_type={self.qweight_type}"

    return GGUFLinear


def _hf_to_gguf_names(hf_names, n_layers: int) -> dict[str, str]:
    """言語側の HF のパラメータ名 → GGUF のテンソル名。対応しない名前は含めない。"""
    import gguf

    tmap = gguf.get_tensor_name_map(gguf.MODEL_ARCH.QWEN3VL, n_layers)
    out = {}
    for name in hf_names:
        base, dot, suffix = name.rpartition(".")
        if not dot:
            continue
        # gguf-py の対応表は Qwen3 の言語モデルの名前（model.layers.N...）で引く
        candidates = (base.replace("model.language_model.", "model.", 1), base)
        for cand in candidates:
            g = tmap.get_name(cand)
            if g:
                out[name] = f"{g}.{suffix}"
                break
    return out


def _set_tensor(root, name: str, tensor) -> None:
    import torch
    from torch import nn

    module_name, _, attr = name.rpartition(".")
    module = root.get_submodule(module_name) if module_name else root
    if attr in module._parameters:
        module._parameters[attr] = nn.Parameter(tensor, requires_grad=False)
    else:
        module._buffers[attr] = tensor if isinstance(tensor, torch.Tensor) else torch.as_tensor(tensor)


def _text_encoder_dir(model: str, subfolder: str, local_files_only: bool) -> str:
    if os.path.isdir(os.path.join(model, subfolder)):
        return os.path.join(model, subfolder)
    from huggingface_hub import snapshot_download

    root = snapshot_download(model, allow_patterns=[f"{subfolder}/*"], local_files_only=local_files_only)
    return os.path.join(root, subfolder)


def build_text_encoder(gguf_path: str, model: str, subfolder: str = "text_encoder", local_files_only: bool = False):
    """GGUF から Qwen3-VL の TE を組み立てて返す（CPU 上。呼び出し側で ``.to(device)`` する）。"""
    import gguf
    import torch
    from accelerate import init_empty_weights
    from safetensors import safe_open
    from torch import nn
    from transformers import AutoConfig, Qwen3VLForConditionalGeneration

    # IQ3_S の計算を正しい Triton 版に替えるパッチ（冪等）。サーバーでは register() で済んでいるが、単体で使うときのため
    from . import _patch_iq3s_dequant, _patch_iq3s_matmul

    _patch_iq3s_dequant()
    _patch_iq3s_matmul()
    GGUFLinear = _gguf_linear_class()
    te_dir = _text_encoder_dir(model, subfolder, local_files_only)
    config = AutoConfig.from_pretrained(te_dir)
    with init_empty_weights(include_buffers=False):
        te = Qwen3VLForConditionalGeneration._from_config(config, torch_dtype=torch.bfloat16)
    te.eval()

    reader = gguf.GGUFReader(gguf_path)
    arch = reader.fields["general.architecture"].contents()
    if arch != "qwen3vl":
        raise ValueError(f"{ENV_TE_GGUF}: qwen3vl の GGUF ではない（general.architecture={arch}）: {gguf_path}")
    tensors = {t.name: t for t in reader.tensors}
    n_layers = config.text_config.num_hidden_layers

    params = dict(te.named_parameters())
    text_names = [n for n in params if not n.startswith("model.visual.")]
    hf2g = _hf_to_gguf_names(text_names, n_layers)
    missing = [n for n in text_names if n not in hf2g or hf2g[n] not in tensors]
    if missing:
        raise ValueError(f"{ENV_TE_GGUF}: GGUF に無い言語側のテンソルがある（{len(missing)} 個、例: {missing[:3]}）")

    unquantized = {gguf.GGMLQuantizationType.F32, gguf.GGMLQuantizationType.F16, gguf.GGMLQuantizationType.BF16}
    n_quant = 0
    for name in text_names:
        t = tensors[hf2g[name]]
        qtype = gguf.GGMLQuantizationType(t.tensor_type)
        if qtype.name in _REJECTED_TYPES:
            raise ValueError(f"{ENV_TE_GGUF}: {qtype.name} の TE は使えない（vllm-gguf-plugin 0.0.5 の不具合、#83）")
        module_name, _, attr = name.rpartition(".")
        module = te.get_submodule(module_name)
        if isinstance(module, nn.Linear) and attr == "weight" and qtype not in unquantized:
            if module.bias is not None:
                raise ValueError(f"{ENV_TE_GGUF}: バイアス付きの線形層は未対応: {module_name}")
            qweight = torch.from_numpy(np.array(t.data, dtype=np.uint8))
            parent_name, _, child = module_name.rpartition(".")
            parent = te.get_submodule(parent_name) if parent_name else te
            setattr(parent, child, GGUFLinear(qweight, int(qtype), module.in_features, module.out_features))
            n_quant += 1
            continue
        if qtype in unquantized:
            arr = np.array(t.data)
            value = torch.from_numpy(arr.view(np.int16).copy()).view(torch.bfloat16) if qtype == gguf.GGMLQuantizationType.BF16 \
                else torch.from_numpy(arr.astype(np.float32)).to(torch.bfloat16)
        else:
            value = torch.from_numpy(gguf.quants.dequantize(np.array(t.data), qtype)).to(torch.bfloat16)
        expected = tuple(params[name].shape)
        if value.numel() != int(np.prod(expected)):
            raise ValueError(f"{ENV_TE_GGUF}: 形が合わない {name}: {tuple(value.shape)} vs {expected}")
        _set_tensor(te, name, value.reshape(expected).contiguous())

    # ビジョン部は元の safetensors から（BF16）
    n_visual = 0
    for f in sorted(glob.glob(os.path.join(te_dir, "*.safetensors"))):
        with safe_open(f, "pt") as h:
            for key in h.keys():
                if key.startswith("model.visual.") and key in params:
                    _set_tensor(te, key, h.get_tensor(key).to(torch.bfloat16))
                    n_visual += 1

    left = [n for n, p in te.named_parameters() if p.is_meta]
    if left:
        raise ValueError(f"{ENV_TE_GGUF}: 重みが入らなかったパラメータがある（{len(left)} 個、例: {left[:3]}）")
    logger.info(
        "qwen21_gguf_patch: built text encoder from GGUF %s (quantized linear %d, visual tensors %d)",
        os.path.basename(gguf_path), n_quant, n_visual,
    )
    return te
