"""MiniMax-H3-Image の GGUF を読む部分（#91）のテスト（CPU だけで動く部分）。

- TE の GGUF の名前 → HF の名前
- qkv の行の並び（sd.cpp → 公式）を戻すと、上流の並べ替えで sd.cpp の並びに戻ること
- AdaLN の表：7 つの時刻で one-hot になり、表の列（上流の BF16 の出力）がそのまま出ること。表に無い時刻はエラー
"""

import math

import pytest

torch = pytest.importorskip("torch")
pytest.importorskip("gguf")

from qwen21_gguf_patch import h3_gguf

# #89 の build_dit.py と同じ時刻（pdd_config.json の sigma と参照画像の 0.999）
SIGMAS = [1.0, 0.9675236940383911, 0.8875485062599182, 0.75, 0.5327739119529724, 0.23200887441635132, 0.0]
TIMES = [1.0 - s for s in SIGMAS[:-1]] + [0.999]


def test_te_hf_name():
    assert h3_gguf.te_hf_name("token_embd.weight") == "model.language_model.embed_tokens.weight"
    assert h3_gguf.te_hf_name("blk.0.attn_q.weight") == "model.language_model.layers.0.self_attn.q_proj.weight"
    assert h3_gguf.te_hf_name("blk.49.attn_v.weight") == "model.language_model.layers.49.self_attn.v_proj.weight"
    assert h3_gguf.te_hf_name("blk.3.attn_k_norm.weight") == "model.language_model.layers.3.self_attn.k_norm.weight"
    assert h3_gguf.te_hf_name("blk.7.attn_norm.weight") == "model.language_model.layers.7.input_layernorm.weight"
    assert h3_gguf.te_hf_name("blk.7.ffn_norm.weight") == "model.language_model.layers.7.post_attention_layernorm.weight"
    assert h3_gguf.te_hf_name("blk.2.ffn_gate.weight") == "model.language_model.layers.2.mlp.gate_proj.weight"
    assert h3_gguf.te_hf_name("blk.2.ffn_up.weight") == "model.language_model.layers.2.mlp.up_proj.weight"
    assert h3_gguf.te_hf_name("blk.2.ffn_down.weight") == "model.language_model.layers.2.mlp.down_proj.weight"
    assert h3_gguf.te_hf_name("output_norm.weight") == "model.language_model.norm.weight"
    assert h3_gguf.te_hf_name("output.weight") is None


def test_te_names_match_upstream_mapping():
    """GGUF の名前から作った HF の名前を、上流の H3 の TE がどのパラメータに入れるか。"""
    pytest.importorskip("vllm_omni")
    from vllm_omni.diffusion.models.minimax_h3.encoder import MiniMaxH3Qwen3VLEncoder

    enc = MiniMaxH3Qwen3VLEncoder.__new__(MiniMaxH3Qwen3VLEncoder)
    m = lambda g: enc._map_weight_name(h3_gguf.te_hf_name(g))
    assert m("blk.0.attn_q.weight") == ("text_model.layers.0.self_attn.qkv_proj.weight", "q")
    assert m("blk.0.attn_v.weight") == ("text_model.layers.0.self_attn.qkv_proj.weight", "v")
    assert m("blk.0.ffn_gate.weight") == ("text_model.layers.0.mlp.gate_up_proj.weight", 0)
    assert m("blk.0.ffn_up.weight") == ("text_model.layers.0.mlp.gate_up_proj.weight", 1)
    assert m("blk.0.attn_output.weight") == ("text_model.layers.0.self_attn.o_proj.weight", None)
    assert m("token_embd.weight") == ("text_model.embed_tokens.weight", None)
    # 50 層目以降と最後の norm は読まない
    assert m("blk.50.attn_q.weight") is None
    assert m("output_norm.weight") is None


def test_qkv_round_trip():
    """GGUF（sd.cpp の並び）→ 公式の並びに戻す → 上流の並べ替え で、GGUF の並びに戻る（量子化済みの uint8 の行でも同じ）。"""
    pytest.importorskip("vllm_omni")
    from vllm_omni.diffusion.models.minimax_h3.minimax_h3_transformer import (
        _reorder_grouped_qkv_to_qkv,
    )

    heads, dim = 4, 3
    official = torch.arange(heads * 3 * dim * 5, dtype=torch.int32).reshape(heads * 3 * dim, 5)
    # #89 の build_dit.py と同じ並べ替え（公式 → sd.cpp）
    sdcpp = official.view(heads, 3, dim, 5).permute(1, 0, 2, 3).reshape(-1, 5)
    back = h3_gguf.qkv_rows_to_grouped(sdcpp, heads, dim)
    assert torch.equal(back, official)
    assert torch.equal(_reorder_grouped_qkv_to_qkv(back, num_query_groups=heads, heads_per_group=1, head_dim=dim), sdcpp)
    raw = torch.randint(0, 256, (heads * 3 * dim, 11), dtype=torch.uint8)
    assert torch.equal(
        _reorder_grouped_qkv_to_qkv(h3_gguf.qkv_rows_to_grouped(raw, heads, dim), num_query_groups=heads,
                                    heads_per_group=1, head_dim=dim),
        raw,
    )


def _table():
    """#89 の build_dit.py と同じ格子の表（各行 = 最も近い時刻の one-hot）。"""
    grid = h3_gguf.ADALN_TABLE_GRID
    t = torch.tensor(TIMES, dtype=torch.float64)
    nearest = (torch.linspace(0.0, 1.0, grid, dtype=torch.float64)[:, None] - t[None, :]).abs().argmin(dim=1)
    table = torch.zeros(grid, h3_gguf.ADALN_TABLE_K, dtype=torch.float32)
    table[torch.arange(grid), nearest] = 1.0
    return table


def test_adaln_table_lookup():
    AdalnTimeTable, AdalnTable = h3_gguf._table_modules()
    emb = AdalnTimeTable()
    getattr(emb, h3_gguf.ADALN_TABLE_NAME).copy_(_table())
    # 上流と同じく、python の float の 1 - sigma を float32 にした時刻
    t = torch.tensor(TIMES, dtype=torch.float32)
    w = emb(t)
    assert torch.equal(w, torch.eye(h3_gguf.ADALN_TABLE_K)[: len(TIMES)])

    proj = AdalnTable(5)
    values = torch.randn(5, len(TIMES)).to(torch.bfloat16)  # 上流の BF16 の出力
    proj.weight.data[:, : len(TIMES)] = values.float()
    out = proj.lookup(w[[3, 0, 6]])
    assert out.dtype == torch.bfloat16
    assert out.is_contiguous()  # 上流の MiniMaxH3AdalnProj.forward が view で分ける
    assert torch.equal(out, values.t()[[3, 0, 6]])


def test_adaln_table_rejects_unknown_time():
    AdalnTimeTable, _ = h3_gguf._table_modules()
    emb = AdalnTimeTable()
    getattr(emb, h3_gguf.ADALN_TABLE_NAME).copy_(_table())
    # 2 つの時刻の担当範囲の境目（one-hot の行どうしの補間になる）
    t0, t1 = TIMES[2], TIMES[3]
    grid = h3_gguf.ADALN_TABLE_GRID - 1
    mid_row = (t0 + t1) / 2 * grid
    boundary = (math.floor(mid_row) + 0.5) / grid
    with pytest.raises(ValueError, match="表に無い時刻"):
        emb(torch.tensor([TIMES[0], boundary], dtype=torch.float32))


def test_is_gguf_quant_config():
    class Q:
        def __init__(self, name):
            self.name = name

        def get_name(self):
            return self.name

    assert h3_gguf.is_gguf_quant_config(Q("gguf"))
    assert not h3_gguf.is_gguf_quant_config(Q("fp8"))
    assert not h3_gguf.is_gguf_quant_config(None)


def test_adapter_reads_small_gguf(tmp_path):
    """小さな sd.cpp 形式の GGUF（BF16 の q_norm、Q8_0 の qkv、F32 の AdaLN の表・出力ヘッド）をアダプタに通す。

    BF16 のテンソルは GGUFReader の data がバイト列になり、形が 2 倍に見える。head_dim をそこから取ると qkv の
    並べ替えを誤る（実際に起きた不具合）。
    """
    gguf = pytest.importorskip("gguf")
    np = pytest.importorskip("numpy")
    pytest.importorskip("vllm_gguf_plugin")

    heads, dim, hidden, patch, steps = 2, 32, 64, 4, 6
    p = "model.diffusion_model."
    rng = np.random.default_rng(0)
    w = gguf.GGUFWriter(str(tmp_path / "dit.gguf"), "minimax_h3")
    qkv = rng.standard_normal((3 * heads * dim, hidden)).astype(np.float32)  # sd.cpp の並び [3, heads, dim]
    w.add_tensor(p + "blocks.0.attn.qkv_proj.weight", gguf.quants.quantize(qkv, gguf.GGMLQuantizationType.Q8_0),
                 raw_dtype=gguf.GGMLQuantizationType.Q8_0)
    qn = torch.randn(dim).to(torch.bfloat16)
    w.add_tensor(p + "blocks.0.attn.q_norm.weight", qn.view(torch.int16).numpy().view(np.uint16),
                 raw_shape=(dim,), raw_dtype=gguf.GGMLQuantizationType.BF16)
    w.add_tensor(p + "video_patch_proj.weight", rng.standard_normal((hidden, patch)).astype(np.float32))
    heads_w = rng.standard_normal((steps * patch, hidden)).astype(np.float32)
    w.add_tensor(p + "final_layer.video_out.weight", heads_w)
    w.add_tensor(p + h3_gguf.ADALN_TABLE_NAME, _table().numpy())
    w.write_header_to_file()
    w.write_kv_data_to_file()
    w.write_tensors_to_file()
    w.close()

    adapter = h3_gguf._adapter_class()(str(tmp_path / "dit.gguf"))
    got = dict(adapter.weights_iterator())
    raw = torch.from_numpy(gguf.quants.quantize(qkv, gguf.GGMLQuantizationType.Q8_0))
    assert torch.equal(got["blocks.0.attn.qkv_proj.qweight"], h3_gguf.qkv_rows_to_grouped(raw, heads, dim))
    assert torch.equal(got["final_layer.video_out.weight"], torch.from_numpy(heads_w[:patch]))
    assert got[f"time_embedder.{h3_gguf.ADALN_TABLE_NAME}"].shape == (h3_gguf.ADALN_TABLE_GRID, h3_gguf.ADALN_TABLE_K)
    assert "blocks.0.attn.q_norm.weight" in set(adapter.unquantized_weight_names())


def test_adapter_reads_video_gguf(tmp_path):
    """MiniMax-H3（動画）の GGUF（#158）。AdaLN の表が無く、出力ヘッドは 1 本・時刻の埋め込みは F32 のまま。

    qkv は H3-Image と同じく並べ替え、出力ヘッドは切り出さず、ほかはそのまま渡す。表があるかの判定も確かめる。
    """
    gguf = pytest.importorskip("gguf")
    np = pytest.importorskip("numpy")
    pytest.importorskip("vllm_gguf_plugin")

    heads, dim, hidden, patch = 2, 32, 64, 4
    p = "model.diffusion_model."
    rng = np.random.default_rng(1)
    path = tmp_path / "dit-fl2va.gguf"
    w = gguf.GGUFWriter(str(path), "minimax_h3")
    qkv = rng.standard_normal((3 * heads * dim, hidden)).astype(np.float32)
    w.add_tensor(p + "blocks.0.attn.qkv_proj.weight", gguf.quants.quantize(qkv, gguf.GGMLQuantizationType.Q8_0),
                 raw_dtype=gguf.GGMLQuantizationType.Q8_0)
    qn = torch.randn(dim).to(torch.bfloat16)
    w.add_tensor(p + "blocks.0.attn.q_norm.weight", qn.view(torch.int16).numpy().view(np.uint16),
                 raw_shape=(dim,), raw_dtype=gguf.GGMLQuantizationType.BF16)
    w.add_tensor(p + "video_patch_proj.weight", rng.standard_normal((hidden, patch)).astype(np.float32))
    out_w = rng.standard_normal((patch, hidden)).astype(np.float32)
    w.add_tensor(p + "final_layer.video_out.weight", out_w)
    t_in = rng.standard_normal((hidden, 16)).astype(np.float32)
    w.add_tensor(p + "time_embedder.proj_in.weight", t_in)
    w.write_header_to_file()
    w.write_kv_data_to_file()
    w.write_tensors_to_file()
    w.close()

    assert not h3_gguf.gguf_has_adaln_table(str(path))
    assert h3_gguf._adapter_class().is_compatible("MiniMaxH3Pipeline", None)
    got = dict(h3_gguf._adapter_class()(str(path)).weights_iterator())
    raw = torch.from_numpy(gguf.quants.quantize(qkv, gguf.GGMLQuantizationType.Q8_0))
    assert torch.equal(got["blocks.0.attn.qkv_proj.qweight"], h3_gguf.qkv_rows_to_grouped(raw, heads, dim))
    assert torch.equal(got["final_layer.video_out.weight"], torch.from_numpy(out_w))
    assert torch.equal(got["time_embedder.proj_in.weight"], torch.from_numpy(t_in))
    assert not any(n.endswith(h3_gguf.ADALN_TABLE_NAME) for n in got)

    class Q:
        gguf_model = str(path)

        def get_name(self):
            return "gguf"

    assert not h3_gguf._uses_adaln_table(Q())


def test_hf_filter_keeps_h3_text_encoder():
    """DiT を GGUF・TE を BF16 で読むとき、H3 の TE の HF の名前を捨てない。Qwen-Image（TE が HF の名前のまま）は元のまま。"""
    pytest.importorskip("vllm_gguf_plugin")
    from vllm_gguf_plugin.weights_adapter.diffusion import loader

    h3_gguf._patch_hf_filter()
    weights = [("text_encoder.model.language_model.layers.0.mlp.up_proj.weight", 1), ("text_encoder.lm_head.weight", 2),
               ("vae.decoder.weight", 3)]
    h3 = {"text_encoder.text_model.layers.0.mlp.gate_up_proj.weight", "vae.decoder.weight"}
    assert [n for n, _ in loader._hf_weights_for_loadable_names(iter(weights), h3)] == [n for n, _ in weights]
    qwen = {"text_encoder.model.language_model.layers.0.mlp.up_proj.weight"}
    assert [n for n, _ in loader._hf_weights_for_loadable_names(iter(weights), qwen)] == [weights[0][0]]
