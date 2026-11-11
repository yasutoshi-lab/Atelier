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
