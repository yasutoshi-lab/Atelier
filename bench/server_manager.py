"""ベンチマーク（``bench/``）から vLLM-Omni サーバー（``scripts/serve.sh``）を起動・停止する。

以前は Web UI の「サーバー」タブが使っていたが、Web UI はサーバーを管理しなくなった（#32）ので、bench/ に移した。

サーバーは独立したプロセスグループ（セッション）で起動し、ログを ``logs/serve-<日時>.log`` に書く。
起動したプロセスの PID とポートを ``logs/serve-managed.json`` に残すので、
呼び出し側を立ち上げ直しても、自分が起動したサーバーを引き継いで止められる。ほかの方法で起動したサーバー（端末で ``serve.sh`` を叩いたもの）は
「外部」として扱い、止めない。

Start/stop the vLLM-Omni server as a managed child process for the benchmarks.
"""

from __future__ import annotations

import json
import os
import re
import signal
import socket
import subprocess
import threading
import time
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from urllib.parse import urlparse

from imagegen import PROJECT_ROOT, server_problem

SERVE_SH = PROJECT_ROOT / "scripts" / "serve.sh"
LOG_DIR = PROJECT_ROOT / "logs"
STATE_FILE = LOG_DIR / "serve-managed.json"
LOCAL_HOSTS = {"127.0.0.1", "localhost", "::1"}
STOP_TIMEOUT = 30


@dataclass
class Status:
    """サーバーの状態。

    Attributes:
        state: ``busy``（起動・停止の処理中）/ ``stopped``（停止）/ ``loading``（起動中）/ ``ready``（受付可能）/
            ``external``（外部で稼働中）/
            ``exited``（起動したプロセスが終了した）/ ``unmanaged``（URL がこの端末ではないので管理できない）。
        message: 利用者向けの説明。
        managed: この UI が起動したプロセスを抱えているか。
    """

    state: str
    message: str
    managed: bool = False


class ServerManager:
    """``serve.sh`` を子プロセスとして起動・停止し、状態を返す。

    スレッドセーフ。複数のスレッドから同時に呼ばれてよい。
    """

    def __init__(self, url: str, state_file: Path = STATE_FILE, log_dir: Path = LOG_DIR) -> None:
        """
        Args:
            url: 画像生成サーバーの URL。ホストが ``127.0.0.1`` / ``localhost`` のときだけ起動・停止できる。
            state_file: 起動したプロセスの記録先。
            log_dir: サーバーのログの置き場所。
        """
        self.url = url.rstrip("/")
        parsed = urlparse(self.url)
        self.host = parsed.hostname or ""
        self.port = parsed.port or 80
        self.local = self.host in LOCAL_HOSTS
        self.state_file = state_file
        self.log_dir = log_dir
        self._lock = threading.Lock()
        self._proc: subprocess.Popen | None = None
        self._pid: int | None = None
        self._log: Path | None = None
        self._started_at: float | None = None
        self._config = ""
        self._exit_code: int | None = None
        self._adopt()

    # ---- 記録の読み書き ----

    def _adopt(self) -> None:
        """前回の UI が起動したサーバーが生きていれば引き継ぐ。死んでいれば記録を消す。

        起動した UI（記録の ``owner``）がまだ動いているときは引き継がない。引き継ぐと、こちらを終了したときに
        相手の UI のサーバーまで止めてしまう（2026-11-06、2 つ目の UI を止めたら 1 つ目のサーバーが止まった）。
        """
        if not self.state_file.exists():
            return
        try:
            rec = json.loads(self.state_file.read_text(encoding="utf-8"))
            pid, port = int(rec["pid"]), int(rec["port"])
        except (OSError, ValueError, KeyError, TypeError):
            self.state_file.unlink(missing_ok=True)
            return
        if port != self.port or not _is_our_server(pid):
            self.state_file.unlink(missing_ok=True)
            return
        owner = rec.get("owner")
        if owner and owner != _process_id(os.getpid()) and owner == _process_id(owner[0]):
            return  # 起動した UI がまだ動いている。記録はそのままにして、ほかのサーバーと同じ扱いにする
        self._pid = pid
        self._log = Path(rec["log"]) if rec.get("log") else None
        self._started_at = rec.get("started_at")
        self._config = rec.get("config", "")

    def _save(self) -> None:
        self.state_file.parent.mkdir(parents=True, exist_ok=True)
        rec = {
            "pid": self._pid,
            "port": self.port,
            "log": str(self._log) if self._log else None,
            "started_at": self._started_at,
            "config": self._config,
            "owner": _process_id(os.getpid()),
        }
        self.state_file.write_text(json.dumps(rec, ensure_ascii=False), encoding="utf-8")

    def _forget(self) -> None:
        self._proc = None
        self._pid = None
        self.state_file.unlink(missing_ok=True)

    # ---- 状態 ----

    def _alive(self) -> bool:
        """抱えているプロセスが生きているか。死んでいれば終了コードを記録して手放す。"""
        if self._pid is None:
            return False
        if self._proc is not None:
            code = self._proc.poll()
            if code is None:
                return True
            self._exit_code = code
            self._forget()
            return False
        if _is_our_server(self._pid):
            return True
        self._exit_code = None  # 引き継いだプロセスは終了コードを取れない
        self._forget()
        return False

    def status(self) -> Status:
        """いまの状態を返す。

        Returns:
            Status: 状態。
        """
        if not self.local:
            problem = server_problem(self.url, timeout=2)
            msg = "接続できます" if problem is None else problem.splitlines()[0]
            return Status("unmanaged", f"{self.url} はこの端末ではないので、起動・停止はできません（{msg}）")
        # 停止処理（最大 STOP_TIMEOUT 秒）の間も状態表示が止まらないよう、ロックは待たない
        if not self._lock.acquire(blocking=False):
            return Status("busy", "処理中です（起動または停止）…", managed=True)
        try:
            alive = self._alive()
            exit_code = self._exit_code
        finally:
            self._lock.release()
        healthy = server_problem(self.url, timeout=2) is None
        if alive:
            self._config = self._resolved_config() or self._config
            elapsed = int(time.time() - self._started_at) if self._started_at else 0
            if healthy:
                return Status("ready", f"稼働中（{self._config}、起動から {elapsed} 秒）", managed=True)
            msg = f"起動中… モデルをロードしています（{self._config}、経過 {elapsed} 秒）"
            return Status("loading", msg, managed=True)
        if healthy:
            return Status("external", "この UI の外で起動されたサーバーが稼働中です（UI からは止められません）")
        others = _foreign_servers(self._pid)
        if others:
            pids = ", ".join(str(x) for x in others)
            return Status(
                "external",
                f"この UI の外で vLLM が動いています（PID {pids}。ロード中か、別のポート）。"
                "GPU とメモリが足りなくなるので、それが終わるか止まるまで起動できません",
            )
        if exit_code is not None:
            return Status("exited", f"サーバーが終了しました（終了コード {exit_code}）。ログを確認してください")
        if _port_in_use(self.host, self.port):
            return Status("external", f"ポート {self.port} はほかのプロセスが使っています（{self.url} は応答しません）")
        return Status("stopped", "停止中")

    def _resolved_config(self) -> str | None:
        """``serve.sh`` がログの先頭に書く ``[serve] model=... quant=... offload=...`` から、実際に選ばれた設定を読む。"""
        if self._log is None or not self._log.exists():
            return None
        with self._log.open("rb") as f:
            head = f.read(16 * 1024).decode(errors="replace")
        m = re.search(r"\[serve\] ((?:model=\S+ )?quant=\S+ offload=\S+)", head)
        return m.group(1) if m else None

    def log_tail(self, lines: int = 40) -> str:
        """最新のログの末尾を返す。

        Args:
            lines: 行数。

        Returns:
            str: ログの末尾。ログが無ければ空文字列。
        """
        log = self._log
        if log is None or not log.exists():
            return ""
        with log.open("rb") as f:
            f.seek(0, os.SEEK_END)
            size = f.tell()
            f.seek(max(0, size - 64 * 1024))
            text = f.read().decode(errors="replace")
        # vLLM のログは ANSI の色付けを含むので落とす。UI が 2 秒ごとに叩く /health のアクセスログも除く
        text = _strip_ansi(text.replace("\r", "\n"))
        kept = [ln for ln in text.splitlines() if '"GET /health ' not in ln]
        return "\n".join(kept[-lines:])

    @property
    def log_path(self) -> Path | None:
        """いまのログファイルのパス。"""
        return self._log

    # ---- 起動・停止 ----

    def start(
        self,
        quant: str = "auto",
        offload: str = "auto",
        extra_env: dict[str, str] | None = None,
        model: str | None = None,
    ) -> str:
        """サーバーを起動する（ロードの完了は待たない）。

        Args:
            quant: 量子化（``auto`` で自動）。``QWEN_QUANT`` として渡す。
            offload: オフロード方式（``auto`` で自動）。``QWEN_OFFLOAD`` として渡す。
            extra_env: 追加で渡す環境変数。
            model: モデル（``turbo`` / ``uc``）。``QWEN_MODEL`` として渡す。None なら UI の環境変数のまま。

        Returns:
            str: 結果の説明（利用者向け）。
        """
        if not self.local:
            return f"{self.url} はこの端末ではないので起動できません"
        with self._lock:
            if self._alive():
                return "すでに起動しています"
            if server_problem(self.url, timeout=2) is None or _port_in_use(self.host, self.port):
                return f"ポート {self.port} はほかのプロセスが使っています。先にそちらを止めてください"
            others = _foreign_servers(None)
            if others:
                # 2 つ同時にロードすると、GPU メモリ不足と OOM killer で両方落ちる（2026-11-04 に確認）
                pids = ", ".join(map(str, others))
                return f"この UI の外で vLLM が動いています（PID {pids}）。先にそちらを止めてください"
            env = os.environ.copy()
            env.pop("QWEN_QUANT", None)
            env.pop("QWEN_OFFLOAD", None)
            if quant and quant != "auto":
                env["QWEN_QUANT"] = quant
            if offload and offload != "auto":
                env["QWEN_OFFLOAD"] = offload
            if model:
                env["QWEN_MODEL"] = model
                # 版に合うモデル種別も渡す（QWEN_MODEL は qwen の版にしか効かない。#136）
                import autoconfig  # scripts/ は imagegen と同じく sys.path にある

                env["ATELIER_MODEL_TYPE"] = autoconfig.get_model(model).model_type
            env.update(extra_env or {})
            self.log_dir.mkdir(parents=True, exist_ok=True)
            self._log = self.log_dir / f"serve-{datetime.now():%Y%m%d-%H%M%S}.log"
            with self._log.open("wb") as log:
                # 別セッションで起動し、UI の Ctrl-C がサーバーへ直接届かないようにする。止めるときはグループごと送る
                self._proc = subprocess.Popen(
                    [str(SERVE_SH), str(self.port)],
                    cwd=PROJECT_ROOT,
                    env=env,
                    stdin=subprocess.DEVNULL,
                    stdout=log,
                    stderr=subprocess.STDOUT,
                    start_new_session=True,
                )
            self._pid = self._proc.pid
            self._started_at = time.time()
            self._exit_code = None
            self._config = f"model={model or env.get('QWEN_MODEL', 'auto')} quant={quant} offload={offload}"
            self._save()
            return f"起動しました（PID {self._pid}、ログ: {self._log}）。ロードに 1 分ほどかかります"

    def stop(self, timeout: float = STOP_TIMEOUT) -> str:
        """この UI が起動したサーバーを止める。

        SIGTERM をプロセスグループへ送り、``timeout`` 秒待っても残っていれば SIGKILL を送る。

        Args:
            timeout: SIGKILL までの待ち秒数。

        Returns:
            str: 結果の説明（利用者向け）。
        """
        with self._lock:
            if not self._alive():
                return "この UI が起動したサーバーはありません"
            pid = self._pid
            _killpg(pid, signal.SIGTERM)
            deadline = time.time() + timeout
            while time.time() < deadline and _group_alive(pid):
                if self._proc is not None:
                    self._proc.poll()
                time.sleep(0.5)
            forced = _group_alive(pid)
            if forced:
                _killpg(pid, signal.SIGKILL)
                time.sleep(1)
            if self._proc is not None:
                try:
                    self._proc.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    pass
            self._exit_code = None
            self._forget()
            return "停止しました" + ("（応答が無かったので強制終了）" if forced else "")


# ---- プロセスの補助 ----


def _strip_ansi(text: str) -> str:
    return re.sub(r"\x1b\[[0-9;]*[A-Za-z]", "", text)


def _process_id(pid: int) -> list[int] | None:
    """PID と起動時刻（/proc/<pid>/stat の starttime）の組を返す。PID の使い回しと区別するため。無ければ None。"""
    try:
        stat = Path(f"/proc/{pid}/stat").read_text()
    except OSError:
        return None
    fields = stat.rsplit(")", 1)[-1].split()
    if fields[0] == "Z":
        return None
    return [pid, int(fields[19])]


def _is_our_server(pid: int) -> bool:
    """PID が生きていて、serve.sh か vllm のプロセスなら True（PID の使い回しで別プロセスを止めないため）。"""
    try:
        cmd = Path(f"/proc/{pid}/cmdline").read_bytes().replace(b"\0", b" ").decode(errors="replace")
        stat = Path(f"/proc/{pid}/stat").read_text()
    except OSError:
        return False
    # ゾンビは生きていない扱い
    if stat.rsplit(")", 1)[-1].split()[0] == "Z":
        return False
    return "vllm" in cmd or "serve.sh" in cmd


def _foreign_servers(own_pgid: int | None) -> list[int]:
    """この UI が起動したもの以外で動いている ``vllm serve`` / ``serve.sh`` の PID を返す。

    Args:
        own_pgid: この UI が起動したサーバーのプロセスグループ。None なら除外しない。

    Returns:
        list[int]: PID の一覧。
    """
    found = []
    for d in Path("/proc").iterdir():
        if not d.name.isdigit():
            continue
        try:
            args = (d / "cmdline").read_bytes().decode(errors="replace").split("\0")
            fields = (d / "stat").read_text().rsplit(")", 1)[-1].split()
        except OSError:
            continue
        if fields[0] == "Z" or (own_pgid is not None and int(fields[2]) == own_pgid):
            continue
        names = [Path(a).name for a in args]
        is_vllm = any(n == "vllm" and i + 1 < len(names) and names[i + 1] == "serve" for i, n in enumerate(names))
        if is_vllm or "serve.sh" in names:
            found.append(int(d.name))
    return sorted(found)


def _group_alive(pgid: int) -> bool:
    """プロセスグループにゾンビ以外のプロセスが残っているか。"""
    for d in Path("/proc").iterdir():
        if not d.name.isdigit():
            continue
        try:
            fields = (d / "stat").read_text().rsplit(")", 1)[-1].split()
        except OSError:
            continue
        # fields: state ppid pgrp ...
        if int(fields[2]) == pgid and fields[0] != "Z":
            return True
    return False


def _killpg(pgid: int, sig: int) -> None:
    try:
        os.killpg(pgid, sig)
    except ProcessLookupError:
        pass


def _port_in_use(host: str, port: int) -> bool:
    """ポートに接続できる（誰かが待ち受けている）なら True。"""
    try:
        with socket.create_connection((host, port), timeout=1):
            return True
    except OSError:
        return False
