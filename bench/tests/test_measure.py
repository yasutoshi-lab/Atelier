"""bench/measure.py の Sampler（#111）。

    .venv/bin/python -m pytest bench/tests
"""

import subprocess
import sys
import threading
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "bench"))
sys.path.insert(0, str(ROOT / "scripts"))
import measure as ms  # noqa: E402

MI = {"MemTotal": 64000, "MemAvailable": 40000, "SwapTotal": 0, "SwapFree": 0}


@pytest.fixture
def fake(monkeypatch: pytest.MonkeyPatch) -> dict:
    """nvidia-smi と /proc/meminfo の代わり。RAM の値は state["ram"]、読む途中で state["gate"] を待つ。"""
    state = {"ram": 0, "gate": None, "reading": threading.Event()}
    monkeypatch.setattr(ms, "cgroup_dir", lambda: None)
    monkeypatch.setattr(ms, "meminfo", lambda: dict(MI))
    monkeypatch.setattr(ms.subprocess, "run",
                        lambda *a, **k: subprocess.CompletedProcess(a, 0, stdout="1000\n", stderr=""))
    monkeypatch.setattr(ms.time, "sleep", lambda s: None)

    def ram_mib(self: ms.Sampler, mi: dict) -> int:
        value = state["ram"]
        gate = state["gate"]
        if gate is not None and threading.current_thread() is not threading.main_thread():
            state["reading"].set()
            gate.wait(5)
        return value

    monkeypatch.setattr(ms.Sampler, "_ram_mib", ram_mib)
    return state


def test_value_read_before_take_does_not_leak(fake: dict) -> None:
    """区切り（take）の前に読み始めた値は、区切りの後の区間に入らない。"""
    fake["ram"] = 28000
    fake["gate"] = threading.Event()
    s = ms.Sampler()
    try:
        assert fake["reading"].wait(5)  # 測る側が 28000 を読んでいる途中
        s.take()                        # ここで区間を区切る（ロードが終わったところ）
        fake["ram"] = 19000             # 区切りの後の本当の値
        fake["gate"].set()
        fake["gate"] = None
        deadline = ms.time.time() + 5
        while s.ram == 0 and ms.time.time() < deadline:
            pass
        assert s.take()["ram_peak_mib"] == 19000
    finally:
        s.stop = True
