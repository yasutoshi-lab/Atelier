"""TE を別の GPU に置く処理（問題 9・te_device.py）のテスト。

2 枚目の GPU が無い環境でも確かめられるよう、置き先と元のデバイスを CPU にして、``to`` の差し替えと入出力の受け渡しの
形だけを確かめる（GPU 間の実際の動作は 2 枚の GPU の端末で確かめた）。
"""

import pytest

torch = pytest.importorskip("torch")
transformers = pytest.importorskip("transformers")

from transformers.modeling_outputs import CausalLMOutputWithPast  # noqa: E402

from qwen21_gguf_patch import te_device  # noqa: E402


class _Tiny(torch.nn.Module):
    def __init__(self):
        super().__init__()
        self.lin = torch.nn.Linear(4, 4)

    def forward(self, x, past_key_values=None):
        h = self.lin(x)
        return CausalLMOutputWithPast(logits=h, hidden_states=(x, h), past_key_values=("cache",))


def test_to_ignores_device_but_keeps_dtype(monkeypatch):
    te = te_device.place_text_encoder(_Tiny(), torch.device("cpu"), torch.device("cpu"))
    assert te.to("cuda:0") is te  # デバイスだけの指定は無視される（GPU が無くても例外にならない）
    te.to(torch.float64)
    assert te.lin.weight.dtype == torch.float64


def test_forward_moves_outputs_but_not_cache():
    te = te_device.place_text_encoder(_Tiny(), torch.device("cpu"), torch.device("cpu"))
    out = te(torch.randn(2, 4))
    assert out.logits.shape == (2, 4)
    assert isinstance(out.hidden_states, tuple) and len(out.hidden_states) == 2
    assert out.past_key_values == ("cache",)  # K/V キャッシュは触らない


def test_env_parsing(monkeypatch):
    monkeypatch.delenv(te_device.ENV_TE_DEVICE, raising=False)
    assert te_device.te_device() is None
    monkeypatch.setenv(te_device.ENV_TE_DEVICE, "cpu")
    with pytest.raises(ValueError):
        te_device.te_device()
