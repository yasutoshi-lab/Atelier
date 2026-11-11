"""TE を GGUF から組み立てる部分（問題 8・#82）のテスト。

- 環境変数の読み方と、HF の名前 → GGUF の名前の対応（CPU だけで動く）
- ``GGUFLinear`` の計算が、dequant した重みでの行列積と一致すること（CUDA と vllm-gguf-plugin が要る）
"""

import numpy as np
import pytest

torch = pytest.importorskip("torch")
gguf = pytest.importorskip("gguf")

from qwen21_gguf_patch import te_gguf  # noqa: E402


def test_te_gguf_path(monkeypatch):
    monkeypatch.delenv(te_gguf.ENV_TE_GGUF, raising=False)
    assert te_gguf.te_gguf_path() is None
    monkeypatch.setenv(te_gguf.ENV_TE_GGUF, "  ")
    assert te_gguf.te_gguf_path() is None
    monkeypatch.setenv(te_gguf.ENV_TE_GGUF, "/models/te.gguf")
    assert te_gguf.te_gguf_path() == "/models/te.gguf"


def test_hf_to_gguf_names():
    names = [
        "model.language_model.embed_tokens.weight",
        "model.language_model.layers.0.self_attn.q_proj.weight",
        "model.language_model.layers.35.mlp.down_proj.weight",
        "model.language_model.layers.3.self_attn.k_norm.weight",
        "model.language_model.norm.weight",
        "lm_head.weight",
        "model.visual.blocks.0.attn.qkv.weight",
    ]
    m = te_gguf._hf_to_gguf_names(names, 36)
    assert m["model.language_model.embed_tokens.weight"] == "token_embd.weight"
    assert m["model.language_model.layers.0.self_attn.q_proj.weight"] == "blk.0.attn_q.weight"
    assert m["model.language_model.layers.35.mlp.down_proj.weight"] == "blk.35.ffn_down.weight"
    assert m["model.language_model.layers.3.self_attn.k_norm.weight"] == "blk.3.attn_k_norm.weight"
    assert m["model.language_model.norm.weight"] == "output_norm.weight"
    assert m["lm_head.weight"] == "output.weight"
    # ビジョン部は GGUF（言語側）から読まない
    assert "model.visual.blocks.0.attn.qkv.weight" not in m


# gguf-py は K-quant の量子化を持たないので、gguf-py で作れる型で確かめる（計算の経路は同じ _fused_mul_mat_gguf）
@pytest.mark.parametrize("name", ["Q8_0", "Q5_0", "Q4_0"])
@pytest.mark.parametrize("tokens", [1, 7, 64])
def test_gguf_linear_matches_dequant(name, tokens):
    """1 トークン（GEMV）から複数トークン（GEMM）まで、dequant した重みでの行列積と近いこと。"""
    pytest.importorskip("vllm_gguf_plugin")
    if not torch.cuda.is_available():
        pytest.skip("CUDA が無い")
    import vllm_gguf_plugin.quantization.linear  # noqa: F401  _fused_mul_mat_gguf を登録する

    qtype = gguf.GGMLQuantizationType[name]
    out_f, in_f = 256, 1024
    rng = np.random.default_rng(0)
    w = rng.standard_normal((out_f, in_f)).astype(np.float32) * 0.02
    raw = gguf.quants.quantize(w, qtype)
    w_deq = torch.from_numpy(gguf.quants.dequantize(raw, qtype).astype(np.float32)).cuda()

    lin = te_gguf._gguf_linear_class()(torch.from_numpy(np.ascontiguousarray(raw)), int(qtype), in_f, out_f).cuda()
    x = torch.randn(2, tokens, in_f, device="cuda", dtype=torch.bfloat16)
    with torch.no_grad():
        y = lin(x)
    assert y.shape == (2, tokens, out_f)
    ref = (x.float() @ w_deq.T)
    cos = torch.nn.functional.cosine_similarity(y.float().flatten(), ref.flatten(), dim=0).item()
    assert cos > 0.999, cos
