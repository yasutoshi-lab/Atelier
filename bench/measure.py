"""plan.json の組み合わせ（DiT × TE × オフロード方式）ごとにサーバーを起動し、条件ごとに生成して、時間・VRAM・RAM を記録する。

使い方: measure.py --plan <plan.json> --raw <生データの出力先> [--conditions t2i,ref] [--port 8091]

- 組み合わせごとに ``<生データ>/<DiT>_<TE>_<オフロード>.json`` を書く。すでにあれば測らずに飛ばす（途中から再開できる）
- サーバーには ``QWEN_QUANT``・``QWEN_TE_QUANT``・``QWEN_OFFLOAD`` で組を固定し、``QWEN_MODE`` は plan.json の ``serve_mode``
  （accuracy。どの組もその予算に収まる）を渡す
- 各条件の最初に、計測しない 1 枚（シード 0）を生成して CUDA グラフの取り込みを済ませる。
  サーバーの起動から、この 1 枚が返るまでを「初回レイテンシ」とする
- 生成が途中で止まったものは失敗として扱う。サーバーのログが ``--stall-sec`` 秒伸びなければ「停止」とみなし、
  サーバーを起動し直して次へ進む。VRAM 不足（HTTP 500）も失敗として記録し、サーバーは止めずに次へ進む
- 組ごとに、直前の組のメモリが解放されるのを待ってからサーバーを起動する（``--settle-sec``）。ロード中とウォームアップの
  VRAM・RAM のピークは、画像ごとの値とは分けて記録する（``load``・``warmup_peaks``。#111）
- RAM は、systemd のユニット（``scripts/run_job.sh``）の中で動いていれば cgroup の anon＋shmem（プロセスと共有メモリ）を、
  そうでなければ端末全体の使用量（MemTotal − MemAvailable）を記録する。どちらで測ったかも残す
"""

from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
import threading
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(ROOT / "bench"))

import autoconfig  # noqa: E402
from imagegen import (  # noqa: E402
    describe_error,
    load_ref_images,
    request_description,
    request_image,
    request_translation,
    resolve_size,
)
from server_manager import ServerManager  # noqa: E402

# 計測の条件。変えると端末間で比べられなくなるので、変えたら bench/README.md と SCHEMA を更新する
SCHEMA = 2  # 2: DiT × TE を --mode の予算で選ぶ組み合わせ（#106）。1: DiT × オフロード方式の総当たり（TE は BF16）
NEG = " "
CONDITIONS = {
    "t2i": {
        "label": "text-to-image",
        "size": "1024x1024",
        "steps": 8,
        "cfg": 1.0,
        "refs": [],
        "prompts": [
            "A red apple on a wooden table, soft window light, photorealistic",
            "A cozy cafe interior with wooden chairs and a chalkboard menu that reads 'OPEN', warm evening light",
            "A watercolor painting of a mountain lake at sunrise with a small boat",
            "Portrait of an elderly fisherman with a knitted cap, detailed skin texture, overcast light",
        ],
        "seeds": [1, 2],
    },
    "ref": {
        "label": "参考画像 1 枚",
        "size": "auto",
        "steps": 8,
        "cfg": 1.0,
        "refs": ["bench/assets/ref_apple.jpg"],
        "prompts": [
            "Replace the red apple with a green pear. Keep everything else unchanged.",
            "Change the wooden table to white marble. Keep the apple and the lighting unchanged.",
        ],
        "seeds": [1, 2],
    },
}
# MiniMax-H3-Image（#95）の条件。プロンプト・シード・サイズは BF16 の基準（bench/upgrade_compare/h3_ref.py）と同じにして、
# 画像を比べられるようにする。乱数は CPU で作る（generator_device=cpu。GPU が違っても同じ初期ノイズ）。
# H3 は既定で 2048×2048 以上のキャンバスで作ってから縮めるので、1024² と 2048² の生成は計算量が同じ（はず）。
# 代わりに、要求サイズのまま作る条件（min_generation_area=1024）を足す。2048² は、同じになるかを確かめる条件（t2i_2048）
H3_EDIT = "Edit <Picture 1>. "
H3_CONDITIONS = {
    "t2i": {**CONDITIONS["t2i"], "size": "1024x1024"},
    "t2i_native": {**CONDITIONS["t2i"], "label": "text-to-image（要求サイズのまま。min_generation_area=1024）", "size": "1024x1024",
                   # モデル固有の値は extra_params の中に入れる（本文の直下に置くと黙って捨てられる）
                   "extra": {"extra_params": {"min_generation_area": 1024}}},
    "t2i_2048": {**CONDITIONS["t2i"], "label": "text-to-image（2048×2048）", "size": "2048x2048"},
    "ref": {**CONDITIONS["ref"], "size": "1024x1024", "prompts": [H3_EDIT + x for x in CONDITIONS["ref"]["prompts"]]},
    # 参考画像 2 枚。2 枚目は環境変数 H3_REF2 の画像（BF16 の基準と同じもの。リポジトリには置かない）
    "ref2": {"label": "参考画像 2 枚", "size": "1024x1024", "steps": 6, "cfg": None,
             "refs": ["bench/assets/ref_apple.jpg", os.environ.get("H3_REF2", "")],
             "prompts": ["Edit <Picture 2>. Put the red apple from <Picture 1> on the wooden table in <Picture 2>. "
                         "Keep everything else unchanged."],
             "seeds": [1, 2]},
}
# 説明文・翻訳の計測（MiniMax-H3-Image で TE の残層を読んだとき。bench/run.sh の --h3-text。#153）。各 2 回、貪欲法
TEXT_TASKS = {
    "describe": {"label": "説明文（画像 1 枚・200 トークンまで）", "image": "bench/assets/ref_apple.jpg",
                 "prompt": "この画像を詳しく説明してください。", "max_tokens": 200, "repeat": 2},
    "translate": {"label": "翻訳（日本語→英語）", "text": "夕暮れの京都の路地、石畳と提灯", "target": "en", "repeat": 2},
}
TQDM_DONE = re.compile(r"(\d+)/(\d+) \[(\d+):(\d+)<00:00,\s*([\d.]+)(s/it|it/s)\]")
OMNI_TIMING = re.compile(r"\[OmniTiming\] req=\S+ total=([\d.]+)s")


def meminfo() -> dict[str, int]:
    vals = {}
    for ln in Path("/proc/meminfo").read_text().splitlines():
        k, v = ln.split(":")
        vals[k] = int(v.split()[0]) // 1024  # MiB
    return vals


def cgroup_dir() -> Path | None:
    """計測用の systemd のユニットの中にいれば、その cgroup のディレクトリを返す。

    ``scripts/run_job.sh`` のシステム側のユニット（.service）か、``bench/run.sh`` がユーザーの systemd で作る
    一時的なサービス（``qwen-bench-*.service``）のとき。ログインセッションの cgroup はほかのプロセスも含むので使わない。
    """
    try:
        line = Path("/proc/self/cgroup").read_text().strip().splitlines()[0]
    except OSError:
        return None
    path = line.split("::", 1)[-1]
    d = Path("/sys/fs/cgroup") / path.lstrip("/")
    name = path.rsplit("/", 1)[-1]
    ours = name.startswith("qwen-bench") or (name.endswith(".service") and "user@" not in path)
    if ours and (d / "memory.stat").exists():
        return d
    return None


def smi_target() -> list[str]:
    """nvidia-smi で読む GPU。CUDA_VISIBLE_DEVICES の先頭（番号か UUID）、なければ 0 番。GPU が複数ある端末向け。"""
    first = (os.environ.get("CUDA_VISIBLE_DEVICES") or "0").split(",")[0].strip()
    return ["-i", first or "0"]


def vram_used_mib() -> int:
    """計測に使う GPU 全体の VRAM の使用量（MiB）。

    CPU と GPU でメモリを共有する GPU（GB10 など）は ``memory.used`` が ``[N/A]`` なので、その GPU で動くプロセスの
    ``used_memory`` の合計にする（#122）。
    """
    out = subprocess.run(["nvidia-smi", *smi_target(), "--query-gpu=memory.used", "--format=csv,noheader,nounits"],
                         capture_output=True, text=True, timeout=5).stdout.split()
    try:
        return int(out[0])
    except (IndexError, ValueError):
        apps = subprocess.run(["nvidia-smi", *smi_target(), "--query-compute-apps=used_memory", "--format=csv,noheader,nounits"],
                              capture_output=True, text=True, timeout=5).stdout.split()
        return sum(int(v) for v in apps if v.isdigit())


class Sampler:
    """0.5 秒ごとに VRAM・RAM・スワップを測り、区間ごとの最悪値を取る。VRAM は計測に使う GPU 1 枚の値。

    区間の区切り（``take``）と測る側のスレッドは、ロックと世代の番号で分ける。区切りの前に読んだ値は、
    区切りの後の区間に入れない（#111。ロード中のピークが、次の区間の 1 枚目に入ることがあった）。
    """

    def __init__(self) -> None:
        self.cg = cgroup_dir()
        self.ram_source = "cgroup" if self.cg else "system"
        self._lock = threading.Lock()
        self._gen = 0
        self.reset()
        self.stop = False
        threading.Thread(target=self._run, daemon=True).start()

    def reset(self) -> None:
        self.vram, self.ram, self.avail_min, self.swap_max = 0, 0, 10**9, 0

    def _ram_mib(self, mi: dict[str, int]) -> int:
        if self.cg:
            st = dict(ln.split() for ln in (self.cg / "memory.stat").read_text().splitlines())
            return (int(st["anon"]) + int(st["shmem"])) // 1024**2
        return mi["MemTotal"] - mi["MemAvailable"]

    def ram_now(self) -> int:
        """いまの RAM（MiB）。測り方は ``ram_source`` と同じ。"""
        return self._ram_mib(meminfo())

    def _run(self) -> None:
        while not self.stop:
            try:
                with self._lock:
                    gen = self._gen
                v = vram_used_mib()
                mi = meminfo()
                ram = self._ram_mib(mi)
                with self._lock:
                    if gen == self._gen:  # 読んでいる間に区切られたら、この値は捨てる
                        self.vram = max(self.vram, v)
                        self.ram = max(self.ram, ram)
                        self.avail_min = min(self.avail_min, mi["MemAvailable"])
                        self.swap_max = max(self.swap_max, mi["SwapTotal"] - mi["SwapFree"])
            except Exception:  # noqa: BLE001
                pass
            time.sleep(0.5)

    def take(self) -> dict:
        with self._lock:
            r = {"vram_peak_smi_mib": self.vram, "ram_peak_mib": self.ram,
                 "mem_available_min_mib": self.avail_min, "swap_used_max_mib": self.swap_max}
            self._gen += 1
            self.reset()
        return r


def raw_name(dit: str, te: str, offload: str) -> str:
    """組み合わせごとの生データの名前（拡張子なし）。例: Q8_0_BF16_full-layer。"""
    return f"{dit}_{te}_{offload}"


class Runner:
    """1 組の DiT・TE・オフロード方式を測る。"""

    def __init__(self, args: argparse.Namespace, model: str, quant: str, te: str, offload: str, sampler: Sampler,
                 extra_env: dict[str, str] | None = None, tail: str = "") -> None:
        self.args, self.model, self.quant, self.te, self.offload, self.sampler = args, model, quant, te, offload, sampler
        # QWEN_TE_GGUF は空にして、serve.sh が QWEN_TE_QUANT から選んだ GGUF を使うようにする。
        # MiniMax-H3-Image の TE の残層は、測る組で決めて渡す（空なら読まない。autoconfig.py の自動の判断は使わない。#153）
        self.tail = tail
        self.extra_env = {"QWEN_TE_QUANT": te, "QWEN_TE_GGUF": "", **(extra_env or {})}
        if model == "h3":
            self.extra_env["QWEN_TE_TAIL_GGUF"] = tail
        self.url = f"http://127.0.0.1:{args.port}"
        # Web UI の状態ファイル（logs/serve-managed.json）とは分け、利用者のサーバーを引き継がないようにする
        self.m = ServerManager(self.url, state_file=args.raw / "serve-state.json", log_dir=args.raw / "logs")
        self.label = raw_name(quant, te, offload)

    def wait_settled(self) -> dict:
        """直前の組のメモリが解放されるのを待つ（#111）。RAM が計測を始めたときの値＋``--settle-mib`` 以下になるまで、
        最大 ``--settle-sec`` 秒。待った結果（起動前の RAM と待った秒数）を返す。"""
        t0 = time.time()
        limit = self.args.idle_ram_mib + self.args.settle_mib
        ram = self.sampler.ram_now()
        while ram > limit and time.time() - t0 < self.args.settle_sec:
            time.sleep(1)
            ram = self.sampler.ram_now()
        waited = round(time.time() - t0, 1)
        if ram > limit:
            print(f"  起動前の RAM が {ram:,} MiB のまま下がらない（計測を始めたときは {self.args.idle_ram_mib:,} MiB）。このまま測る",
                  flush=True)
        elif waited >= 1:
            print(f"  直前の組のメモリの解放を {waited:.0f} 秒待った（{ram:,} MiB）", flush=True)
        return {"ram_mib": ram, "settle_sec": waited, "settled": ram <= limit}

    def start_server(self) -> tuple[str, float]:
        print(f"[{self.label}] {self.m.start(self.quant, self.offload, extra_env=self.extra_env, model=self.model)}", flush=True)
        t0 = time.time()
        while True:
            st = self.m.status()
            if st.state in ("ready", "exited") or time.time() - t0 > self.args.load_timeout:
                break
            time.sleep(1)
        print(f"  {st.state} {time.time() - t0:.0f}s {st.message}", flush=True)
        return st.state, time.time() - t0

    def generate(self, cond: dict, refs: list, size: str, prompt: str, seed: int) -> dict:
        """1 枚生成する。ログが stall_sec 秒伸びなければ停止とみなし、例外ではなく失敗の記録を返す。"""
        log = self.m.log_path
        start_size = log.stat().st_size
        box: dict = {"metrics": {}}

        def run() -> None:
            try:
                box["png"], box["sec"] = request_image(
                    self.url, prompt, size=size, seed=seed, steps=cond["steps"], cfg_scale=cond["cfg"],
                    negative_prompt=self.args.negative, timeout=self.args.hard_timeout, images=refs, metrics=box["metrics"],
                    model=self.args.served_model, extra={**self.args.request_extra, **cond.get("extra", {})})
            except Exception as e:  # noqa: BLE001
                box["error"] = describe_error(e)

        th = threading.Thread(target=run, daemon=True)
        t0 = last_change = time.time()
        last_size = start_size
        th.start()
        while th.is_alive():
            th.join(1)
            sz = log.stat().st_size
            if sz != last_size:
                last_size, last_change = sz, time.time()
            if time.time() - last_change > self.args.stall_sec:
                box["error"] = f"停止: サーバーのログが {self.args.stall_sec:.0f} 秒進まなかった（開始から {time.time() - t0:.0f} 秒）"
                box["stalled"] = True
                break
        chunk = re.sub(r"\x1b\[[0-9;]*m", "", log.read_bytes()[start_size:].decode(errors="replace"))
        done = [x for x in TQDM_DONE.findall(chunk) if x[0] == x[1] == str(cond["steps"])]
        if done:
            _, _, mm, ss, rate, unit = done[-1]
            box["denoise_sec"] = int(mm) * 60 + int(ss)
            box["step_sec"] = float(rate) if unit == "s/it" else round(1 / float(rate), 3)
        timing = OMNI_TIMING.findall(chunk)
        if timing:
            box["engine_sec"] = float(timing[-1])
        return box

    def run(self) -> dict:
        args, raw = self.args, self.args.raw
        img_dir = raw / "images"
        img_dir.mkdir(parents=True, exist_ok=True)
        restarts = 0
        before = self.wait_settled()
        self.sampler.take()
        t_launch = time.time()
        state, load_sec = self.start_server()
        out = {"quant": self.quant, "te_quant": self.te, "offload": self.offload, "state": state, "load_sec": round(load_sec, 1),
               "ram_source": self.sampler.ram_source, "before": before, "load": self.sampler.take(), "conditions": {}}
        if state != "ready":
            out["error"] = self.m.status().message
        first_latency = None
        for key in args.conditions if state == "ready" else []:
            cond = CONDITIONS[key]
            refs = load_ref_images([ROOT / p for p in cond["refs"]]) if cond["refs"] else []
            size = resolve_size(cond["size"], refs)
            warm = self.generate(cond, refs, size, cond["prompts"][0], 0)
            if first_latency is None and "png" in warm and "error" not in warm:
                first_latency = round(time.time() - t_launch, 1)
            print(f"  warmup {key}: {warm.get('sec', warm.get('error'))}", flush=True)
            if warm.get("stalled"):
                print(f"  {self.m.stop()}", flush=True)
            warm_peaks = self.sampler.take()
            records = []
            for pi, prompt in enumerate(cond["prompts"]):
                for seed in cond["seeds"]:
                    if self.m.status().state != "ready":
                        self.m.stop()
                        restarts += 1
                        if self.start_server()[0] != "ready":
                            break
                        self.sampler.take()
                    name = f"{self.label}_{key}_p{pi}_seed{seed}.png"
                    r = self.generate(cond, refs, size, prompt, seed)
                    rec = {"prompt": pi, "seed": seed, **self.sampler.take()}
                    if "png" in r and "error" not in r:
                        (img_dir / name).write_bytes(r["png"])
                        rec.update(ok=True, sec=round(r["sec"], 2), engine_sec=r.get("engine_sec"),
                                   denoise_sec=r.get("denoise_sec"), step_sec=r.get("step_sec"),
                                   vram_peak_server_mib=r["metrics"].get("peak_memory_mb"), file=f"images/{name}")
                    else:
                        err = r.get("error") or ""
                        rec.update(ok=False, error=err, stalled=r.get("stalled", False),
                                   oom="out of memory" in err.lower())
                        if r.get("stalled"):
                            print(f"  {self.m.stop()}", flush=True)  # 止まったサーバーは捨てて、次の 1 枚の前に起動し直す
                    records.append(rec)
                    print(f"  {key} {rec}", flush=True)
            out["conditions"][key] = {"size": size, "warmup_sec": round(warm["sec"], 2) if "sec" in warm else None,
                                      "warmup_error": warm.get("error"), "warmup_peaks": warm_peaks, "records": records}
        if self.tail and state == "ready" and self.m.status().state == "ready":
            out["text"] = self.measure_text()
        out.update(first_latency_sec=first_latency, restarts=restarts, log=str(self.m.log_path.relative_to(raw)))
        print(f"  {self.m.stop()}", flush=True)
        return out


def _measure_text(self) -> dict:
    """説明文・翻訳の時間とメモリ（``TEXT_TASKS``）。サーバーが返す生成の秒数とトークン数を残す。"""
    out: dict = {}
    for key, t in TEXT_TASKS.items():
        recs = []
        for i in range(t["repeat"]):
            self.sampler.take()
            t0 = time.time()
            try:
                if key == "describe":
                    r = request_description(self.url, load_ref_images([ROOT / t["image"]]), t["prompt"],
                                            max_tokens=t["max_tokens"], temperature=0.0, timeout=self.args.hard_timeout * 2)
                else:
                    r = request_translation(self.url, t["text"], t["target"], timeout=self.args.hard_timeout)
                usage = r.get("usage") or {}
                n = usage.get("completion_tokens") or 0
                rec = {"ok": True, "sec": round(time.time() - t0, 2), "server_sec": r.get("seconds"),
                       "prompt_tokens": usage.get("prompt_tokens"), "completion_tokens": n,
                       "sec_per_token": round(r["seconds"] / n, 3) if n and r.get("seconds") else None,
                       "resident_layers": r.get("resident_layers"), "text": (r.get("text") or "")[:300]}
            except Exception as e:  # noqa: BLE001
                rec = {"ok": False, "sec": round(time.time() - t0, 2), "error": describe_error(e)[:500]}
            rec.update(self.sampler.take())
            recs.append(rec)
            print(f"  {key}#{i} {({k: v for k, v in rec.items() if k != 'text'})}", flush=True)
        out[key] = {"label": t["label"], "records": recs}
    return out


Runner.measure_text = _measure_text


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--plan", type=Path, required=True)
    p.add_argument("--raw", type=Path, required=True, help="生データ（画像・ログ・組み合わせごとの JSON）の出力先")
    p.add_argument("--conditions", default="t2i,ref",
                   help="測る条件（カンマ区切り）: " + ", ".join(CONDITIONS) + "。MiniMax-H3-Image は " + ", ".join(H3_CONDITIONS))
    p.add_argument("--port", type=int, default=8091)
    p.add_argument("--stall-sec", type=float, default=90)
    p.add_argument("--hard-timeout", type=float, default=1200)
    p.add_argument("--load-timeout", type=float, default=900)
    p.add_argument("--settle-sec", type=float, default=120, help="組の間で、直前の組のメモリの解放を待つ最大の秒数")
    p.add_argument("--settle-mib", type=int, default=1024, help="計測を始めたときの RAM からの、解放されたとみなす差")
    args = p.parse_args()
    plan = json.loads(args.plan.read_text())
    # ステップ数と CFG は、測るモデルの既定（Turbo 版は 8・1.0。#136）
    model = autoconfig.get_model(plan["model"])
    mt = autoconfig.MODEL_TYPES[model.model_type]
    args.served_model = mt.base_repo
    if mt.key == "minimax":
        # H3 は CFG を蒸留済みで、CFG とネガティブプロンプトを受け付けない。乱数は CPU で作る（#95）
        CONDITIONS.clear()
        CONDITIONS.update(H3_CONDITIONS)
        args.negative, args.request_extra, cfg = None, {"generator_device": "cpu"}, None
    else:
        args.negative, args.request_extra, cfg = NEG, {}, model.cfg_scale
    for cond in CONDITIONS.values():
        cond["steps"], cond["cfg"] = model.steps, cfg
    args.conditions = [c.strip() for c in args.conditions.split(",") if c.strip()]
    unknown = [c for c in args.conditions if c not in CONDITIONS]
    if unknown:
        p.error(f"未知の条件: {', '.join(unknown)}（{mt.key} は {', '.join(CONDITIONS)}）")
    if "ref2" in args.conditions and not Path(os.environ.get("H3_REF2", "")).is_file():
        p.error("ref2 には、2 枚目の参考画像を環境変数 H3_REF2 で渡してください")
    args.raw = args.raw.resolve()
    args.raw.mkdir(parents=True, exist_ok=True)
    sampler = Sampler()
    args.idle_ram_mib = sampler.ram_now()
    print(f"RAM の測り方: {sampler.ram_source}（計測を始めたとき {args.idle_ram_mib:,} MiB）", flush=True)
    for item in plan["runs"]:
        name = raw_name(item["dit"], item["te"], item["offload"])
        dest = args.raw / f"{name}.json"
        if dest.exists():
            print(f"skip {dest.name}（測定済み）", flush=True)
            continue
        if item.get("missing"):
            print(f"skip {name}（GGUF が無い: {', '.join(item['missing'])}）", flush=True)
            continue
        env = {"QWEN_MODE": plan["serve_mode"]}
        if item.get("force"):
            env["QWEN_IGNORE_BUDGET"] = "1"  # 予算外の試し測り（plan.py の --try。#128）
        tail = ""
        if plan.get("h3_text") and item.get("tail_file"):
            path = autoconfig.local_gguf(item["tail_file"], plan["model"])
            tail = str(path) if path else ""
        res = Runner(args, plan["model"], item["dit"], item["te"], item["offload"], sampler, env, tail=tail).run()
        res["h3_text"] = bool(tail)
        res["sets"] = item["sets"]
        res["estimate"] = {"vram_gib": item["est_vram_gib"], "ram_gib": item["est_ram_gib"], "quality": item["est_quality"]}
        dest.write_text(json.dumps(res, ensure_ascii=False, indent=1))
    sampler.stop = True
    print("MEASURE_DONE", flush=True)


if __name__ == "__main__":
    main()
