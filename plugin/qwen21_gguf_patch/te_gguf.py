"""TE（Qwen3-VL text encoder）を GGUF から組み立てる（#82）。

環境変数 ``QWEN_TE_GGUF`` に llama.cpp 形式の GGUF（``convert_hf_to_gguf.py`` → ``llama-quantize`` で作った
言語側のファイル）のパスを指定すると、パイプラインが ``Qwen3VLForConditionalGeneration.from_pretrained`` で
BF16 の TE（16.4GB）を読む代わりに、次のように組み立てる。

- 重みを持たない空のモデルを作る（``accelerate.init_empty_weights``。バッファは CPU に作る）
- 言語側の線形層（q/k/v/o、gate/up/down）と ``lm_head`` を ``GGUFLinear`` に差し替え、量子化済みの重み（uint8）を
  そのまま持たせる。計算は vllm-gguf-plugin の ``_fused_mul_mat_gguf``（トークン数に応じて量子化のままの GEMV・GEMM か、
  dequant → GEMM を選ぶ）
- 埋め込み・norm など線形層以外は、GGUF から BF16 に戻して入れる
- ビジョン部（``model.visual.*``）は量子化しない設計（vLLM-Omni と同じ）。llama.cpp の mmproj（``mmproj-F16.gguf``。
  TE の GGUF と同じディレクトリか、環境変数 ``QWEN_TE_MMPROJ``）から BF16 に戻して入れる。mmproj が無ければ、
  ベースモデルの ``text_encoder/*.safetensors`` から読む。
  mmproj の重みは F16 なので、ベースモデルの BF16 と比べて、絶対値が F16 の正規化数より小さい要素だけが最大 3e-8 ずれる
  （バイアス・norm などの F32 のテンソルは一致する）。設定（``config.json``）はベースモデルの ``text_encoder/`` から読む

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
ENV_TE_MMPROJ = "QWEN_TE_MMPROJ"
MMPROJ_NAME = "mmproj-F16.gguf"

# mmproj（llama.cpp の clip。Qwen3-VL）のテンソル名。HF の ``model.visual.`` 以下の名前 → GGUF の名前
_MMPROJ_BLOCK = {"attn.qkv": "attn_qkv", "attn.proj": "attn_out", "mlp.linear_fc1": "ffn_up",
                 "mlp.linear_fc2": "ffn_down", "norm1": "ln1", "norm2": "ln2"}
_MMPROJ_DEEPSTACK = {"linear_fc1": "fc1", "linear_fc2": "fc2", "norm": "norm"}
_MMPROJ_OTHER = {"patch_embed.proj": "v.patch_embd", "pos_embed": "v.position_embd",
                 "merger.linear_fc1": "mm.0", "merger.linear_fc2": "mm.2", "merger.norm": "v.post_ln"}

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


def mmproj_path(gguf_path: str) -> str | None:
    """ビジョン部の mmproj のパス（``QWEN_TE_MMPROJ``、無ければ TE の GGUF と同じディレクトリの ``mmproj-F16.gguf``）。"""
    path = os.environ.get(ENV_TE_MMPROJ, "").strip()
    if path:
        return path
    path = os.path.join(os.path.dirname(gguf_path), MMPROJ_NAME)
    return path if os.path.isfile(path) else None


def mmproj_name(hf_name: str, deepstack_indexes) -> str | None:
    """ビジョン部の HF のパラメータ名（``model.visual.`` から）→ mmproj のテンソル名。対応しなければ None。

    deepstack の merger は、HF ではリストの番号、mmproj では取り出す層の番号（``deepstack_visual_indexes``）で並ぶ。
    patch_embed の Conv3d の重みは、時間方向の 2 枚を ``v.patch_embd.weight`` と ``.weight.1`` に分けて持つ（呼び出し側で積む）。
    """
    import re

    if not hf_name.startswith("model.visual."):
        return None
    base, _, suffix = hf_name.removeprefix("model.visual.").rpartition(".")
    if m := re.fullmatch(r"blocks\.(\d+)\.(.+)", base):
        g = _MMPROJ_BLOCK.get(m.group(2))
        return f"v.blk.{m.group(1)}.{g}.{suffix}" if g else None
    if m := re.fullmatch(r"deepstack_merger_list\.(\d+)\.(.+)", base):
        g = _MMPROJ_DEEPSTACK.get(m.group(2))
        i = int(m.group(1))
        return f"v.deepstack.{deepstack_indexes[i]}.{g}.{suffix}" if g and i < len(deepstack_indexes) else None
    g = _MMPROJ_OTHER.get(base)
    return f"{g}.{suffix}" if g else None


def _gguf_float(t):
    """量子化していない GGUF のテンソル（F32・F16・BF16）を float32 の numpy 配列にする。"""
    import gguf

    arr = np.array(t.data)
    if gguf.GGMLQuantizationType(t.tensor_type) == gguf.GGMLQuantizationType.BF16:
        return (arr.view(np.uint16).astype(np.uint32) << 16).view(np.float32)
    return arr.astype(np.float32)


def load_visual_from_mmproj(te, path: str, config) -> int:
    """mmproj からビジョン部の重みを入れる。入れたテンソルの数を返す。"""
    shapes = {name: tuple(p.shape) for name, p in te.named_parameters() if name.startswith("model.visual.")}
    n = 0
    for name, value in visual_tensors_from_mmproj(path, config, shapes):
        _set_tensor(te, name, value)
        n += 1
    return n


def visual_tensors_from_mmproj(path: str, config, shapes: dict[str, tuple[int, ...]]):
    """mmproj から、ビジョン部の各テンソル（HF の名前 → BF16）を順に返す。

    ``shapes`` は HF の名前（``model.visual.`` から）→ 形。Qwen-Image-2.1 の TE（HF の実装）と
    MiniMax-H3-Image の TE（vLLM-Omni の独自実装。``vision.`` 以下が HF の ``model.visual.`` 以下と同じ名前）で共通に使う。
    """
    import gguf
    import torch

    reader = gguf.GGUFReader(path)
    arch = reader.fields["general.architecture"].contents()
    proj = reader.fields.get("clip.projector_type")
    if arch != "clip" or (proj is not None and proj.contents() != "qwen3vl_merger"):
        raise ValueError(f"{ENV_TE_MMPROJ}: Qwen3-VL の mmproj ではない（{arch}・{proj.contents() if proj else None}）: {path}")
    tensors = {t.name: t for t in reader.tensors}
    deepstack = list(getattr(config.vision_config, "deepstack_visual_indexes", []) or [])
    for name, shape in shapes.items():
        g = mmproj_name(name, deepstack)
        if g is None:
            raise ValueError(f"{ENV_TE_MMPROJ}: mmproj の名前に対応しないビジョン部のテンソル: {name}")
        if name == "model.visual.patch_embed.proj.weight":
            # (out, in, t, h, w)。mmproj は t ごとに (out, in, h, w) の 2 枚
            parts = [tensors.get(g), tensors.get(g + ".1")]
            if None in parts or shape[2] != 2:
                raise ValueError(f"{ENV_TE_MMPROJ}: patch_embed の重みの形が想定と違う: {name} {shape}")
            planes = [_gguf_float(t).reshape(shape[0], shape[1], shape[3], shape[4]) for t in parts]
            value = np.stack(planes, axis=2)
        else:
            if g not in tensors:
                raise ValueError(f"{ENV_TE_MMPROJ}: mmproj に無いテンソル: {g}（{name}）")
            value = _gguf_float(tensors[g])
        if value.size != int(np.prod(shape)):
            raise ValueError(f"{ENV_TE_MMPROJ}: 形が合わない {name}: {value.shape} vs {shape}")
        yield name, torch.from_numpy(np.ascontiguousarray(value).reshape(shape)).to(torch.bfloat16)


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

    # ビジョン部は mmproj から。無ければベースモデルの safetensors から（BF16）
    n_visual = 0
    mmproj = mmproj_path(gguf_path)
    if mmproj:
        n_visual = load_visual_from_mmproj(te, mmproj, config)
        visual_src = os.path.basename(mmproj)
    else:
        visual_src = "safetensors"
        for f in sorted(glob.glob(os.path.join(te_dir, "*.safetensors"))):
            with safe_open(f, "pt") as h:
                for key in h.keys():
                    if key.startswith("model.visual.") and key in params:
                        _set_tensor(te, key, h.get_tensor(key).to(torch.bfloat16))
                        n_visual += 1

    left = [n for n, p in te.named_parameters() if p.is_meta]
    if left:
        hint = "" if mmproj else f"（ビジョン部は {MMPROJ_NAME} を TE の GGUF と同じディレクトリに置くか、{ENV_TE_MMPROJ} で指定する）"
        raise ValueError(f"{ENV_TE_GGUF}: 重みが入らなかったパラメータがある（{len(left)} 個、例: {left[:3]}）{hint}")
    logger.info(
        "qwen21_gguf_patch: built text encoder from GGUF %s (quantized linear %d, visual tensors %d from %s)",
        os.path.basename(gguf_path), n_quant, n_visual, visual_src,
    )
    return te
