"""TE（Qwen3-VL text encoder）を、DiT とは別の GPU に置く（問題 9）。

環境変数 ``QWEN_TE_DEVICE``（例: ``cuda:1``）を指定すると、パイプラインの初期化で作る TE をその GPU に置く。
DiT・VAE・プレフィックスの K/V はこれまでどおりワーカーの GPU（``cuda:0``）に置く。12GB の GPU が 2 枚ある端末で、
オフロードせずに（``QWEN_OFFLOAD=none``）TE と DiT をそれぞれの GPU に収めるための設定。

- パイプラインは TE を作ったあと ``.to(self.device)`` で GPU0 へ移すので、作った TE の ``to`` を差し替え、
  デバイスの指定だけを無視させる（dtype の変換は通す）。最初から GPU1 に置くので、GPU0 に TE が一時的に載ることも無い
- TE の ``forward`` を包み、入力のテンソルを GPU1 へ移し、出力（``hidden_states``・``logits`` など）を GPU0 へ戻す。
  生成（説明文・翻訳）の K/V キャッシュ（``past_key_values``）は GPU1 に置いたままにする
- 量子化した重みの計算（CUDA カーネル・Triton）は現在のデバイスで動くので、TE の計算の間は GPU1 を現在のデバイスにする

層単位オフロード（``te-layer``・``full-layer``）とは併用できない（オフロードのフックが TE を CPU と GPU0 の間で動かすため）。
"""

from __future__ import annotations

import functools
import logging
import os

logger = logging.getLogger(__name__)

ENV_TE_DEVICE = "QWEN_TE_DEVICE"


def te_device():
    """環境変数で指定された TE のデバイス。指定が無ければ None。"""
    name = os.environ.get(ENV_TE_DEVICE, "").strip()
    if not name:
        return None
    import torch

    dev = torch.device(name)
    if dev.type != "cuda" or dev.index is None:
        raise ValueError(f"{ENV_TE_DEVICE} には cuda:<番号> を指定する（{name!r}）")
    if dev.index >= torch.cuda.device_count():
        raise ValueError(f"{ENV_TE_DEVICE}={name}: 見えている GPU は {torch.cuda.device_count()} 枚（CUDA_VISIBLE_DEVICES を確かめる）")
    return dev


def _move(obj, device):
    import torch

    if isinstance(obj, torch.Tensor):
        return obj.to(device, non_blocking=True)
    if isinstance(obj, tuple):
        return tuple(_move(o, device) for o in obj)
    if isinstance(obj, list):
        return [_move(o, device) for o in obj]
    if isinstance(obj, dict):
        return {k: _move(v, device) for k, v in obj.items()}
    return obj


def place_text_encoder(te, device, main_device):
    """TE を ``device`` に置き、入出力を ``main_device`` との間で受け渡すようにする。

    Args:
        te: ``Qwen3VLForConditionalGeneration``（BF16 でも GGUF から組み立てたものでもよい）。
        device: TE を置くデバイス（例: ``cuda:1``）。
        main_device: DiT などを置くデバイス（例: ``cuda:0``）。

    Returns:
        te（同じオブジェクト）。
    """
    import torch

    te.to(device)
    orig_to = te.to

    def to(*args, **kwargs):
        # デバイスの指定は無視し、dtype の変換だけ通す（パイプラインの .to(self.device) で GPU0 へ戻されないように）
        dtype = kwargs.get("dtype")
        for a in args:
            if isinstance(a, torch.dtype):
                dtype = a
            elif isinstance(a, torch.Tensor):
                dtype = a.dtype
        return orig_to(device, dtype=dtype) if dtype is not None else te

    te.to = to

    orig_forward = te.forward

    @functools.wraps(orig_forward)
    def forward(*args, **kwargs):
        if device.type == "cuda":
            with torch.cuda.device(device):
                out = orig_forward(*_move(args, device), **_move(kwargs, device))
                torch.cuda.current_stream(device).synchronize()
        else:
            out = orig_forward(*_move(args, device), **_move(kwargs, device))
        if hasattr(out, "keys"):
            for k in list(out.keys()):
                if k != "past_key_values":
                    out[k] = _move(out[k], main_device)
            return out
        return _move(out, main_device)

    te.forward = forward
    logger.info("qwen21_gguf_patch: text encoder placed on %s (main device %s)", device, main_device)
    return te
