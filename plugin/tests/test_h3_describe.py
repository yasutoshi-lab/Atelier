"""MiniMax-H3-Image の TE の残層（tail の GGUF）の名前の対応・場所・組み合わせの確認（#153）。

GPU と vLLM-Omni の H3 の実装を使わない部分だけを確かめる（文章の生成は、研究用の端末と 12 GB の端末で実機で確かめた）。
"""

from __future__ import annotations

import os

import gguf
import numpy as np
import pytest

from qwen21_gguf_patch import h3_describe as hd


def _write_gguf(path, tensors: list[str], **kv) -> None:
    w = gguf.GGUFWriter(str(path), "qwen3vl")
    for k, v in kv.items():
        if isinstance(v, int):
            w.add_uint32(k, v)
        else:
            w.add_string(k, v)
    for name in tensors:
        w.add_tensor(name, np.zeros(4, dtype=np.float32))
    w.write_header_to_file()
    w.write_kv_data_to_file()
    w.write_tensors_to_file()
    w.close()


def test_tail_names() -> None:
    assert hd._tail_names("blk.50.attn_q.weight", 50) == ("layers.0.self_attn.qkv_proj.weight", "q")
    assert hd._tail_names("blk.63.attn_v.weight", 50) == ("layers.13.self_attn.qkv_proj.weight", "v")
    assert hd._tail_names("blk.51.ffn_up.weight", 50) == ("layers.1.mlp.gate_up_proj.weight", 1)
    assert hd._tail_names("blk.52.ffn_down.weight", 50) == ("layers.2.mlp.down_proj.weight", None)
    assert hd._tail_names("blk.50.attn_norm.weight", 50) == ("layers.0.input_layernorm.weight", None)
    assert hd._tail_names("output.weight", 50) == ("lm_head.weight", None)
    assert hd._tail_names("output_norm.weight", 50) == ("norm.weight", None)
    # 本体の層（0〜49）と埋め込みは、残層には入れない
    assert hd._tail_names("blk.49.attn_q.weight", 50) is None
    assert hd._tail_names("token_embd.weight", 50) is None


def test_tail_path_next_to_snapshot(tmp_path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv(hd.ENV_TE_TAIL, raising=False)
    base = tmp_path / "text_encoder" / "TE-Q4_K_M.gguf"
    base.parent.mkdir()
    base.write_bytes(b"")
    assert hd.te_tail_path(str(base)) is None
    tail = tmp_path / "text_encoder_tail" / "TE-Q4_K_M-tail.gguf"
    tail.parent.mkdir()
    tail.write_bytes(b"")
    assert hd.te_tail_path(str(base)) == str(tail)
    # 環境変数が空なら読まない（serve.sh が「読まない」と決めたとき）。値があればそれ
    monkeypatch.setenv(hd.ENV_TE_TAIL, "")
    assert hd.te_tail_path(str(base)) is None
    monkeypatch.setenv(hd.ENV_TE_TAIL, "/x/y.gguf")
    assert hd.te_tail_path(str(base)) == "/x/y.gguf"


def test_check_pair(tmp_path) -> None:
    tail = tmp_path / "TE-Q4_K_M-tail.gguf"
    _write_gguf(tail, ["blk.50.attn_q.weight"], **{
        "atelier.te_tail.first_block": 50, "atelier.te_tail.block_count": 64,
        "atelier.te_tail.base_file": "TE-Q4_K_M.gguf", "atelier.te_tail.base_sha256": "0" * 64,
    })
    base = tmp_path / "TE-Q4_K_M.gguf"
    base.write_bytes(b"")
    info = hd.check_pair(str(base), str(tail), 50)
    assert (info["first_block"], info["block_count"]) == (50, 64)
    # HF キャッシュの実体（名前がハッシュの blob）でも、リンクの名前で比べる
    blob = tmp_path / "blobs-abc"
    blob.write_bytes(b"")
    link = tmp_path / "snap" / "TE-Q4_K_M.gguf"
    link.parent.mkdir()
    os.symlink(blob, link)
    hd.check_pair(str(link), str(tail), 50)
    with pytest.raises(ValueError, match="本体"):
        hd.check_pair(str(tmp_path / "TE-IQ3_S.gguf"), str(tail), 50)
    with pytest.raises(ValueError, match="最初の層"):
        hd.check_pair(str(base), str(tail), 49)


def test_not_a_tail(tmp_path) -> None:
    other = tmp_path / "TE-Q4_K_M.gguf"
    _write_gguf(other, ["blk.0.attn_q.weight"])
    with pytest.raises(ValueError, match="tail の GGUF ではない"):
        hd.tail_info(str(other))
