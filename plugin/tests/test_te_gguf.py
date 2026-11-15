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


def test_mmproj_path(monkeypatch, tmp_path):
    """ビジョン部の mmproj は QWEN_TE_MMPROJ、無ければ TE の GGUF と同じディレクトリの mmproj-F16.gguf。"""
    monkeypatch.delenv(te_gguf.ENV_TE_MMPROJ, raising=False)
    te = tmp_path / "TE-BF16.gguf"
    assert te_gguf.mmproj_path(str(te)) is None
    (tmp_path / te_gguf.MMPROJ_NAME).write_bytes(b"")
    assert te_gguf.mmproj_path(str(te)) == str(tmp_path / te_gguf.MMPROJ_NAME)
    monkeypatch.setenv(te_gguf.ENV_TE_MMPROJ, "/models/other.gguf")
    assert te_gguf.mmproj_path(str(te)) == "/models/other.gguf"


def test_mmproj_names():
    """HF のビジョン部の名前 → llama.cpp の mmproj の名前。deepstack は取り出す層の番号で引く。"""
    ds = [8, 16, 24]
    expect = {
        "model.visual.blocks.0.attn.qkv.weight": "v.blk.0.attn_qkv.weight",
        "model.visual.blocks.26.attn.proj.bias": "v.blk.26.attn_out.bias",
        "model.visual.blocks.3.mlp.linear_fc1.weight": "v.blk.3.ffn_up.weight",
        "model.visual.blocks.3.mlp.linear_fc2.bias": "v.blk.3.ffn_down.bias",
        "model.visual.blocks.5.norm1.weight": "v.blk.5.ln1.weight",
        "model.visual.blocks.5.norm2.bias": "v.blk.5.ln2.bias",
        "model.visual.deepstack_merger_list.0.linear_fc1.weight": "v.deepstack.8.fc1.weight",
        "model.visual.deepstack_merger_list.2.norm.bias": "v.deepstack.24.norm.bias",
        "model.visual.merger.linear_fc1.weight": "mm.0.weight",
        "model.visual.merger.linear_fc2.bias": "mm.2.bias",
        "model.visual.merger.norm.weight": "v.post_ln.weight",
        "model.visual.patch_embed.proj.weight": "v.patch_embd.weight",
        "model.visual.pos_embed.weight": "v.position_embd.weight",
    }
    for hf, g in expect.items():
        assert te_gguf.mmproj_name(hf, ds) == g
    assert te_gguf.mmproj_name("model.visual.blocks.0.attn.unknown.weight", ds) is None
    assert te_gguf.mmproj_name("model.visual.deepstack_merger_list.3.norm.weight", ds) is None
    assert te_gguf.mmproj_name("model.language_model.norm.weight", ds) is None


def _cached(repo: str, rel: str):
    import glob
    import os

    hub = os.environ.get("HF_HUB_CACHE") or os.path.join(os.path.expanduser("~/.cache/huggingface"), "hub")
    hits = sorted(glob.glob(os.path.join(hub, f"models--{repo.replace('/', '--')}", "snapshots", "*", rel)))
    return hits[0] if hits else None


def test_visual_from_mmproj_matches_base():
    """公開している mmproj-F16.gguf から入れたビジョン部が、ベースモデルの safetensors（BF16）と一致すること。

    F32 のテンソル（バイアス・norm）は一致し、F16 の重みは F16 の正規化数より小さい要素だけが 3e-8 以内でずれる。
    HF キャッシュに両方のファイルが無ければ飛ばす（読み込みに数十秒かかる）。
    """
    import glob
    import os

    from accelerate import init_empty_weights
    from safetensors import safe_open
    from transformers import AutoConfig, Qwen3VLForConditionalGeneration

    mmproj = _cached("yasutoshi-lab/Qwen-Image-2.1-Turbo-GGUF", "text_encoder/mmproj-F16.gguf")
    cfg_path = _cached("Qwen/Qwen-Image-2.1", "text_encoder/config.json")
    shards = sorted(glob.glob(os.path.join(os.path.dirname(cfg_path), "*.safetensors"))) if cfg_path else []
    if not (mmproj and shards):
        pytest.skip("mmproj-F16.gguf かベースモデルの text encoder の safetensors がキャッシュに無い")
    config = AutoConfig.from_pretrained(os.path.dirname(cfg_path))
    with init_empty_weights(include_buffers=False):
        te = Qwen3VLForConditionalGeneration._from_config(config, dtype=torch.bfloat16)
    n = te_gguf.load_visual_from_mmproj(te, mmproj, config)
    params = dict(te.named_parameters())
    exact = 0
    seen = 0
    for f in shards:
        with safe_open(f, "pt") as h:
            for key in h.keys():
                if not key.startswith("model.visual."):
                    continue
                seen += 1
                a, b = params[key].data, h.get_tensor(key)
                assert a.dtype == torch.bfloat16 and a.shape == b.shape, key
                if torch.equal(a, b):
                    exact += 1
                else:
                    assert (a.float() - b.float()).abs().max().item() <= 3e-8, key
    assert n == seen == sum(1 for k in params if k.startswith("model.visual."))
    assert exact >= 200  # F32 のテンソル（234 個）は一致する
