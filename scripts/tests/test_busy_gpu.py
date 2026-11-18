"""GPU をほかのプロセスが使っているときに止まること・使う GPU を選べること（#147）。

nvidia-smi を偽物に差し替える（PATH の先頭に置いたシェルスクリプト）。GPU は 2 枚で、使っているプロセスは環境変数 FAKE_APPS で渡す。
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts"))

import autoconfig as a  # noqa: E402

FAKE_SMI = """#!/bin/sh
case "$*" in
  *--query-gpu=index,uuid*) printf '0, GPU-aaa\\n1, GPU-bbb\\n' ;;
  *--query-compute-apps*) printf '%b' "${FAKE_APPS:-}" ;;
  *) exit 1 ;;
esac
"""


@pytest.fixture
def fake_smi(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    smi = bin_dir / "nvidia-smi"
    smi.write_text(FAKE_SMI)
    smi.chmod(0o755)
    monkeypatch.setenv("PATH", f"{bin_dir}{os.pathsep}{os.environ['PATH']}")
    monkeypatch.delenv("CUDA_VISIBLE_DEVICES", raising=False)
    monkeypatch.delenv(a.ENV_ALLOW_BUSY_GPU, raising=False)
    return tmp_path / "server.json"  # 無いファイル（前回のサーバーなし）


OTHER = "GPU-aaa, 6775, VLLM::EngineCore, 54784\\nGPU-aaa, 5167, /usr/bin/python3, 4403\\n"


def test_free_gpu_passes(fake_smi: Path) -> None:
    assert a.gpu_processes(fake_smi) == []
    assert a.check_gpu(fake_smi, wait=0) == 0


def test_busy_gpu_stops_with_pids(fake_smi: Path, monkeypatch: pytest.MonkeyPatch,
                                  capsys: pytest.CaptureFixture[str]) -> None:
    monkeypatch.setenv("FAKE_APPS", OTHER)
    procs = a.gpu_processes(fake_smi)
    assert [(p.gpu, p.pid, p.name, p.own) for p in procs] == [
        ("0", 6775, "VLLM::EngineCore", False), ("0", 5167, "python3", False)]
    assert a.check_gpu(fake_smi, wait=0) == 1
    err = capsys.readouterr().err
    assert "GPU 0 をほかのプロセスが使っています" in err
    assert "PID 6775 VLLM::EngineCore 53.5 GiB" in err
    assert "--gpu" in err and "--allow-busy-gpu" in err


def test_allow_busy_gpu_warns_and_passes(fake_smi: Path, monkeypatch: pytest.MonkeyPatch,
                                         capsys: pytest.CaptureFixture[str]) -> None:
    monkeypatch.setenv("FAKE_APPS", OTHER)
    monkeypatch.setenv(a.ENV_ALLOW_BUSY_GPU, "1")
    assert a.check_gpu(fake_smi, wait=0) == 0
    err = capsys.readouterr().err
    assert err.startswith("警告: GPU 0 をほかのプロセスが使っています")
    assert "このまま進みます" in err


def test_other_gpu_is_ignored(fake_smi: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    # 0 番が使われていても、1 番を選べば止まらない（setup.sh --gpu 1 → CUDA_VISIBLE_DEVICES=1）
    monkeypatch.setenv("FAKE_APPS", OTHER)
    monkeypatch.setenv("CUDA_VISIBLE_DEVICES", "1")
    assert a.visible_gpus() == [("1", "GPU-bbb")]
    assert a.check_gpu(fake_smi, wait=0) == 0
    # UUID でも選べる
    monkeypatch.setenv("CUDA_VISIBLE_DEVICES", "GPU-aaa")
    assert a.check_gpu(fake_smi, wait=0) == 1


def test_own_server_is_reported_separately(fake_smi: Path, monkeypatch: pytest.MonkeyPatch,
                                           capsys: pytest.CaptureFixture[str]) -> None:
    # 前回のサーバー（server.json の pid）の子プロセスは、ほかのプロセスと分けて案内する。
    # 子プロセスの代わりに、このテストのプロセス（親 = pytest を起動したシェルなど）を使う
    me = os.getpid()
    fake_smi.write_text(json.dumps({"pid": os.getppid(), "port": 8091}))
    monkeypatch.setenv("FAKE_APPS", f"GPU-aaa, {me}, VLLM::EngineCore, 1024\\nGPU-aaa, 5167, python3, 100\\n")
    procs = a.gpu_processes(fake_smi)
    assert [(p.pid, p.own) for p in procs] == [(me, True), (5167, False)]
    assert a.check_gpu(fake_smi, wait=0) == 1
    err = capsys.readouterr().err
    assert f"前回起動したこのリポジトリの vLLM（PID {os.getppid()}、ポート 8091）" in err
    assert "scripts/service.sh stop vllm" in err
    assert "ほかのプロセスが使っています（PID 5167 python3" in err


def test_dead_server_json_is_not_own(fake_smi: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    fake_smi.write_text(json.dumps({"pid": 2**22 + 12345, "port": 8091}))  # 生きていない PID
    monkeypatch.setenv("FAKE_APPS", "GPU-aaa, 6775, vllm, 1024\\n")
    assert a.own_server(fake_smi) is None
    assert [p.own for p in a.gpu_processes(fake_smi)] == [False]


def test_no_nvidia_smi_skips_check(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.setenv("PATH", str(tmp_path))
    assert a.gpu_processes(tmp_path / "server.json") == []
    assert a.check_gpu(tmp_path / "server.json", wait=0) == 0


def test_check_gpu_cli_exit_code(fake_smi: Path) -> None:
    env = {**os.environ, "FAKE_APPS": OTHER}
    cmd = [sys.executable, str(ROOT / "scripts" / "autoconfig.py"), "--check-gpu"]
    res = subprocess.run(cmd, env=env, capture_output=True, text=True, timeout=60)
    assert res.returncode == 1, res.stderr
    assert "PID 6775" in res.stderr
    res = subprocess.run(cmd, env={**env, "CUDA_VISIBLE_DEVICES": "1"}, capture_output=True, text=True, timeout=60)
    assert res.returncode == 0, res.stderr


@pytest.mark.parametrize("script", ["setup.sh", "scripts/service.sh"])
def test_gpu_arg_is_validated(script: str) -> None:
    args = ["--gpu", "x"] if script == "setup.sh" else ["print", "vllm", "--gpu", "x"]
    res = subprocess.run([str(ROOT / script), *args], capture_output=True, text=True, timeout=60)
    assert res.returncode != 0
    assert "--gpu は nvidia-smi の番号" in res.stderr


def test_service_unit_gets_gpu() -> None:
    res = subprocess.run([str(ROOT / "scripts" / "service.sh"), "print", "vllm", "--gpu", "1"],
                         capture_output=True, text=True, timeout=60, env={**os.environ, "ATELIER_SERVICE_PREFIX": "t"})
    assert res.returncode == 0, res.stderr
    assert 'Environment="CUDA_VISIBLE_DEVICES=1"' in res.stdout
    assert 'Environment="CUDA_DEVICE_ORDER=PCI_BUS_ID"' in res.stdout
