"""層単位オフロードの詰め直し先が、切り上げずに pin されることを確かめる（#95）。"""

from __future__ import annotations

import pytest

torch = pytest.importorskip("torch")
if not torch.cuda.is_available():
    pytest.skip("CUDA が要る", allow_module_level=True)
lb = pytest.importorskip("vllm_omni.diffusion.offloader.layerwise_backend")

from qwen21_gguf_patch import _patch_layerwise_alignment  # noqa: E402


def _shmem_mib() -> int:
    with open("/proc/self/status") as f:
        for line in f:
            if line.startswith("RssShmem"):
                return int(line.split()[1]) // 1024
    return 0


def test_to_cpu_pins_without_rounding_up():
    _patch_layerwise_alignment()
    layer = torch.nn.Linear(4096, 8448, bias=False, dtype=torch.bfloat16)  # 66MiB → 切り上げなら 128MiB
    layer.weight.data = layer.weight.data.fill_(1.5)
    before = _shmem_mib()
    params = dict(layer.named_parameters())
    flat, _ = lb.LayerwiseOffloadHook._to_cpu(params, {}, True)
    t = flat[torch.bfloat16]
    assert t.is_pinned()
    assert t.numel() >= 4096 * 8448
    assert float(t[: 4096 * 8448].detach().float().mean()) == 1.5
    assert _shmem_mib() - before < 100  # PyTorch の pinned 割り当てなら 128MiB 増える
    g = t.to("cuda", non_blocking=True)
    torch.cuda.synchronize()
    assert float(g[:16].float().sum()) == 24.0
