"""GGUF を差し替えてサーバーを起動し、条件ごとに画像を生成して、時間・VRAM・メモリを記録する。

使い方: gen.py <出力ディレクトリ> <ラベル> <GGUF のパス> <条件>...
条件は "steps:cfg"（例: 8:1.0 50:4.0）。プロンプト × シードの全組み合わせを生成する。

速度を測るため、生成が途中で止まったものは失敗として扱う。サーバーのログ（tqdm の進捗）が
STALL_SEC 秒伸びなければ「停止」とみなし、サーバーを再起動して次へ進む。
各条件の最初に、計測しない 1 枚（シード 0）を生成して CUDA グラフの取り込みを済ませる。
"""

import json
import os
import re
import subprocess
import sys
import threading
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts"))
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "bench"))  # server_manager

from imagegen import describe_error, request_image  # noqa: E402
from server_manager import ServerManager  # noqa: E402

URL = "http://127.0.0.1:8091"
SIZE = os.environ.get("SIZE", "1024x1024")
STALL_SEC = float(os.environ.get("STALL_SEC", "90"))
HARD_TIMEOUT = float(os.environ.get("HARD_TIMEOUT", "1200"))
PROMPTS = [
    "A red apple on a wooden table, soft window light, photorealistic",
    "A cozy cafe interior with wooden chairs and a chalkboard menu that reads 'OPEN', warm evening light",
    "A watercolor painting of a mountain lake at sunrise with a small boat",
    "Portrait of an elderly fisherman with a knitted cap, detailed skin texture, overcast light",
]
SEEDS = [int(s) for s in os.environ.get("SEEDS", "1,2").split(",")]
NEG = " "
TQDM_DONE = re.compile(r"(\d+)/(\d+) \[(\d+):(\d+)<00:00,\s*([\d.]+)s/it\]")

out_dir, label, gguf = Path(sys.argv[1]), sys.argv[2], sys.argv[3]
conds = [(int(c.split(":")[0]), float(c.split(":")[1])) for c in sys.argv[4:]]
out_dir.mkdir(parents=True, exist_ok=True)


def meminfo() -> dict[str, int]:
    vals = {}
    for ln in Path("/proc/meminfo").read_text().splitlines():
        k, v = ln.split(":")
        vals[k] = int(v.split()[0]) // 1024  # MiB
    return vals


class Sampler:
    """0.5 秒ごとに VRAM 使用量・空きメモリ・スワップ使用量を測り、区間ごとの最悪値を取る。"""

    def __init__(self) -> None:
        self.reset()
        self.stop = False
        threading.Thread(target=self._run, daemon=True).start()

    def reset(self) -> None:
        self.vram, self.avail_min, self.swap_max = 0, 10**9, 0

    def _run(self) -> None:
        while not self.stop:
            try:
                v = int(subprocess.run(["nvidia-smi", "--query-gpu=memory.used", "--format=csv,noheader,nounits"],
                                       capture_output=True, text=True, timeout=5).stdout.split()[0])
                self.vram = max(self.vram, v)
                mi = meminfo()
                self.avail_min = min(self.avail_min, mi["MemAvailable"])
                self.swap_max = max(self.swap_max, mi["SwapTotal"] - mi["SwapFree"])
            except Exception:  # noqa: BLE001
                pass
            time.sleep(0.5)

    def take(self) -> dict:
        r = {"vram_peak_mib": self.vram, "mem_available_min_mib": self.avail_min, "swap_used_max_mib": self.swap_max}
        self.reset()
        return r


def start_server(m: ServerManager) -> tuple[str, float]:
    print(f"[{label}] {m.start('Q8_0', os.environ.get('OFFLOAD', 'te-layer'), extra_env={'GGUF': gguf})}", flush=True)
    t0 = time.time()
    while True:
        st = m.status()
        if st.state in ("ready", "exited") or time.time() - t0 > 900:
            break
        time.sleep(3)
    print(f"  {st.state} {time.time() - t0:.0f}s {st.message}", flush=True)
    return st.state, time.time() - t0


def generate(m: ServerManager, prompt: str, seed: int, steps: int, cfg: float) -> dict:
    """1 枚生成する。ログが STALL_SEC 秒伸びなければ停止とみなし、例外ではなく失敗の記録を返す。"""
    log = m.log_path
    start_size = log.stat().st_size
    box: dict = {}

    def run() -> None:
        try:
            box["png"], box["sec"] = request_image(URL, prompt, size=SIZE, seed=seed, steps=steps, cfg_scale=cfg,
                                                   negative_prompt=NEG, timeout=HARD_TIMEOUT)
        except Exception as e:  # noqa: BLE001
            box["error"] = describe_error(e)

    th = threading.Thread(target=run, daemon=True)
    t0 = last_change = time.time()
    last_size = start_size
    th.start()
    while th.is_alive():
        th.join(1)
        size = log.stat().st_size
        if size != last_size:
            last_size, last_change = size, time.time()
        if time.time() - last_change > STALL_SEC:
            box["error"] = f"停止: サーバーのログが {STALL_SEC:.0f} 秒進まなかった（開始から {time.time() - t0:.0f} 秒）"
            box["stalled"] = True
            break
    chunk = re.sub(r"\x1b\[[0-9;]*m", "", log.read_bytes()[start_size:].decode(errors="replace"))
    done = [x for x in TQDM_DONE.findall(chunk) if x[0] == x[1] == str(steps)]
    if done:
        _, _, mm, ss, _ = done[-1]
        box["denoise_sec"] = int(mm) * 60 + int(ss)
    return box


m = ServerManager(URL)
sampler = Sampler()
records, restarts = [], 0
state, load_sec = start_server(m)
if state == "ready":
    for steps, cfg in conds:
        warm = generate(m, PROMPTS[0], 0, steps, cfg)
        print(f"  warmup s{steps} cfg{cfg:g}: {warm.get('sec', warm.get('error'))}", flush=True)
        sampler.take()
        for pi, prompt in enumerate(PROMPTS):
            for seed in SEEDS:
                if m.status().state != "ready":
                    m.stop()
                    restarts += 1
                    if start_server(m)[0] != "ready":
                        break
                    sampler.take()
                name = f"{label}_s{steps}_cfg{cfg:g}_p{pi}_seed{seed}.png"
                r = generate(m, prompt, seed, steps, cfg)
                rec = {"label": label, "steps": steps, "cfg": cfg, "prompt": pi, "seed": seed, **sampler.take()}
                if "png" in r and "error" not in r:
                    (out_dir / name).write_bytes(r["png"])
                    rec.update(ok=True, sec=round(r["sec"], 2), denoise_sec=r.get("denoise_sec"), file=name)
                else:
                    rec.update(ok=False, error=r.get("error"), stalled=r.get("stalled", False))
                    if r.get("stalled"):
                        print(f"  {m.stop()}", flush=True)  # 止まったサーバーは捨てて、次の 1 枚の前に起動し直す
                records.append(rec)
                print(f"  {rec}", flush=True)
summary = {"label": label, "gguf": gguf, "state": state, "load_sec": round(load_sec, 1), "restarts": restarts,
           "stall_sec": STALL_SEC, "log": str(m.log_path), "records": records}
(out_dir / f"{label}.json").write_text(json.dumps(summary, ensure_ascii=False, indent=1))
print(f"  {m.stop()}", flush=True)
sampler.stop = True
