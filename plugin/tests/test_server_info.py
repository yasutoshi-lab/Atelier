"""起動の構成を返す API（#141）の、ファイルの読み方のテスト。"""

import json

from qwen21_gguf_patch import server_info


def test_read_server_info(tmp_path, monkeypatch):
    p = tmp_path / "server.json"
    p.write_text(json.dumps({"pid": 1, "port": 8091, "model_type": "minimax", "model": "h3", "quant": "Q4_K_M",
                             "weights": "/home/x/.cache/DiT.gguf", "started": "2026-11-17 10:00:00"}))
    monkeypatch.setenv(server_info.ENV_INFO, str(p))
    info = server_info.read_server_info()
    assert info == {"pid": 1, "port": 8091, "model_type": "minimax", "model": "h3", "quant": "Q4_K_M",
                    "started": "2026-11-17 10:00:00"}
    # 端末の中のパス（weights）は返さない
    assert "weights" not in info


def test_read_server_info_missing(tmp_path, monkeypatch):
    monkeypatch.delenv(server_info.ENV_INFO, raising=False)
    assert server_info.read_server_info() is None
    assert server_info.read_server_info(str(tmp_path / "none.json")) is None
    (tmp_path / "bad.json").write_text("[1, 2]")
    assert server_info.read_server_info(str(tmp_path / "bad.json")) is None
