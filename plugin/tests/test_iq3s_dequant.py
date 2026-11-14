"""IQ3_S の dequant を Triton 版に差し替えるパッチ（問題 7・#83）のテスト。

IQ3_S のブロック（110 バイト）を乱数で作り、パッチ後の ``ops.ggml_dequantize`` が gguf-py の参照実装と一致することを確かめる。
ブロック先頭の 2 バイト（fp16 のスケール）だけは有限の値にする。CUDA と vllm-gguf-plugin が無い環境では飛ばす。
"""

import numpy as np
import pytest

torch = pytest.importorskip("torch")
gguf = pytest.importorskip("gguf")
pytest.importorskip("vllm_gguf_plugin")
if not torch.cuda.is_available():
    pytest.skip("CUDA が無い", allow_module_level=True)

from vllm_gguf_plugin import ops  # noqa: E402

import qwen21_gguf_patch  # noqa: E402

ROWS, COLS = 64, 4096  # COLS は 256（QK_K）の倍数


def _random_blocks(qtype: gguf.GGMLQuantizationType, seed: int) -> np.ndarray:
    block_size, type_size = gguf.GGML_QUANT_SIZES[qtype]
    n_blocks = ROWS * COLS // block_size
    rng = np.random.default_rng(seed)
    raw = rng.integers(0, 256, size=(n_blocks, type_size), dtype=np.uint8)
    raw[:, 0:2] = np.frombuffer(np.float16(0.01).tobytes(), dtype=np.uint8)  # スケール d
    return raw.reshape(ROWS, COLS // block_size * type_size)


def _reference(raw: np.ndarray, qtype: gguf.GGMLQuantizationType) -> torch.Tensor:
    return torch.from_numpy(gguf.quants.dequantize(raw, qtype).astype(np.float32))


def _dequantize(raw: np.ndarray, qtype: gguf.GGMLQuantizationType) -> torch.Tensor:
    W = torch.from_numpy(raw.copy()).cuda()
    return ops.ggml_dequantize(W, int(qtype), ROWS, COLS, torch.float32).cpu()


@pytest.fixture(scope="module", autouse=True)
def _patched():
    qwen21_gguf_patch._patch_iq3s_dequant()


def test_iq3s_matches_reference():
    qtype = gguf.GGMLQuantizationType.IQ3_S
    raw = _random_blocks(qtype, seed=0)
    assert torch.equal(_dequantize(raw, qtype), _reference(raw, qtype))


def test_patch_is_idempotent():
    patched = ops.ggml_dequantize
    qwen21_gguf_patch._patch_iq3s_dequant()
    assert ops.ggml_dequantize is patched


@pytest.mark.parametrize("name", ["Q8_0", "Q4_K", "IQ3_XXS", "IQ4_XS"])
def test_other_types_unchanged(name):
    """IQ3_S 以外は元の経路（CUDA カーネルを直接呼んだ結果）と同じ。"""
    qtype = gguf.GGMLQuantizationType[name]
    raw = _random_blocks(qtype, seed=1)
    W = torch.from_numpy(raw.copy()).cuda()
    direct = torch.ops._C_gguf.ggml_dequantize(W, int(qtype), ROWS, COLS, torch.float32).cpu()
    # K-quant は乱数の 2 つ目のスケール（dmin）が NaN になることがあるので、NaN どうしも等しいとみなす
    torch.testing.assert_close(_dequantize(raw, qtype), direct, rtol=0, atol=0, equal_nan=True)


@pytest.mark.parametrize("tokens", [1, 4, 16, 64])
def test_iq3s_fused_matmul_matches_reference(tokens):
    """IQ3_S の行列積（GEMV・GEMM の両経路）が、gguf-py で dequant した重みでの行列積と一致すること（問題 7・行列積）。"""
    import vllm_gguf_plugin.quantization.linear  # noqa: F401  _fused_mul_mat_gguf を登録する

    qwen21_gguf_patch._patch_iq3s_matmul()
    qtype = gguf.GGMLQuantizationType.IQ3_S
    raw = _random_blocks(qtype, seed=2)
    W = torch.from_numpy(raw.copy()).cuda()
    ref_w = _reference(raw, qtype).cuda()
    gen = torch.Generator(device="cuda").manual_seed(tokens)
    x = torch.randn(tokens, COLS, device="cuda", dtype=torch.bfloat16, generator=gen)
    y = torch.ops.vllm._fused_mul_mat_gguf(x, W, int(qtype)).float()
    ref = x.float() @ ref_w.T
    cos = torch.nn.functional.cosine_similarity(y.flatten(), ref.flatten(), dim=0).item()
    rel = ((y - ref).norm() / ref.norm()).item()
    assert cos > 0.9999 and rel < 0.02, (cos, rel)


def test_iq3s_cuda_gemv_is_wrong_without_patch():
    """パッチを当てない CUDA の GEMV は、参照から外れること（パッチが要る理由の確認。上流が直したら失敗する）。"""
    qtype = gguf.GGMLQuantizationType.IQ3_S
    raw = _random_blocks(qtype, seed=3)
    W = torch.from_numpy(raw.copy()).cuda()
    ref_w = _reference(raw, qtype).cuda()
    gen = torch.Generator(device="cuda").manual_seed(0)
    x = torch.randn(1, COLS, device="cuda", dtype=torch.bfloat16, generator=gen)
    y = torch.ops._C_gguf.ggml_mul_mat_vec_a8(W, x, int(qtype), ROWS).float()
    ref = x.float() @ ref_w.T
    # 表の誤りで 2% 前後ずれる（入力によって 1.9〜2.5%）。パッチ後の誤差（0.5% 以下）とは十分に離れている
    assert ((y - ref).norm() / ref.norm()).item() > 0.01


def test_iq3s_matmul_patch_is_idempotent():
    from vllm_gguf_plugin import ops

    qwen21_gguf_patch._patch_iq3s_matmul()
    a, b = ops.ggml_mul_mat_vec_a8, ops.ggml_mul_mat_a8
    qwen21_gguf_patch._patch_iq3s_matmul()
    assert ops.ggml_mul_mat_vec_a8 is a and ops.ggml_mul_mat_a8 is b


@pytest.mark.parametrize("name", ["IQ4_XS", "IQ2_XS"])
def test_iq_triton_dequant_under_compile(name, monkeypatch):
    """CUDA 拡張が読めない環境（cu129 版）を模し、表を作る前の IQ 系の dequant を torch.compile の中から呼べること（問題 9）。"""
    from vllm_gguf_plugin.triton.gemm.iq_quant import iq_tables

    monkeypatch.setattr(ops, "_cuda_kernel_available", lambda *a, **k: False)
    # 表をまだ作っていない状態に戻す（最初の呼び出しで numpy の表を作るところが compile と合わない）
    iq_tables._cpu_iq_tables.cache_clear()
    iq_tables._DEVICE_TABLES.clear()
    for cls in (gguf.quants.IQ1_S, gguf.quants.IQ2_XXS, gguf.quants.IQ2_S, gguf.quants.IQ2_XS, gguf.quants.IQ3_S, gguf.quants.IQ3_XXS):
        monkeypatch.setattr(cls, "grid", None)
    torch._dynamo.reset()

    qtype = gguf.GGMLQuantizationType[name]
    raw = _random_blocks(qtype, seed=3)
    W = torch.from_numpy(raw.copy()).cuda()

    @torch.compile
    def f(w):
        return ops.ggml_dequantize(w, int(qtype), ROWS, COLS, torch.float32) * 1.0

    assert torch.equal(f(W).cpu(), _reference(raw, qtype))
