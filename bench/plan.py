"""この端末で測る DiT × TE（とオフロード方式）の組み合わせを決める（#106）。

setup.sh と同じ ``--mode`` の予算（``scripts/autoconfig.py`` の ``RUN_MODES``）で、モードごとに次を決める。

- 基準の組: setup.sh がそのモードで選ぶ組（``autoconfig.choose``）。予算に収まる組のうち推定の画質が最も高いもの
  （段 A ＝ DiT が Q6_K 以上・TE が IQ4_XS 以上を優先）
- ① TE 固定・DiT 可変（``<mode>:te-fixed``）: 基準の組の TE に固定し、予算に収まる DiT をすべて
- ② DiT 固定・TE 可変（``<mode>:dit-fixed``）: 基準の組の DiT に固定し、予算に収まる TE をすべて

ほかに、モードによらず 1 回だけ
- ③ 同じ量子化の組（``same``）: DiT と TE が同じ量子化で、accuracy の予算に収まるもの

``--try DIT:TE,...`` を付けると、指定した組を集合「試し」（``try``）としても測る（#128）。予算に収まる組が無い端末で、
小さい組が実際に動くかを確かめるためのもの。オフロード方式は VRAM の予算（accuracy）に収まるうち最も速いもので、
RAM の予算は見ない。予算に収まらない組には ``force`` の印を付け、計測ではサーバーを ``QWEN_IGNORE_BUDGET=1`` で起動する。

オフロード方式は組ごとに、予算に収まるうち最も速いもの（setup.sh と同じ）。同じ組が ①〜③ に重なっても 1 回だけ測り、
入っていた集合を ``sets`` に残す。自動では選ばない量子化（IQ3・IQ2 系）も、収まれば測る。TE の BF16 は GGUF の
TE-BF16.gguf（setup.sh と同じ。ベースモデルの safetensors は使わない）。GGUF は取得しない（公開している GGUF を先に用意しておく。
bench/models.sh）。

予算の基準: 計測のジョブのメモリ上限（``--mem-high``・``--mem-max`` の小さいほう）を総容量の代わりにする
（setup.sh を scripts/run_job.sh から起動したときと同じ）。指定が無ければ、この端末の総容量（cgroup の上限があればそれ）。

使い方: plan.py [--modes accuracy,balance] [--no-same] [--try DIT:TE,...] [--mem-high 43G --mem-max 44G] [--json]
       plan.py --hw-name
"""

from __future__ import annotations

import argparse
import dataclasses
import json
import os
import re
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

import autoconfig  # noqa: E402

GIB = 1024**3
# 測るモデル。モデル種別（--model-type・ATELIER_MODEL_TYPE。#136）の既定の版（qwen は Turbo 版。TE の GGUF があるのは Turbo 版だけ）
MODEL = autoconfig.get_model_type().default_model
# 計測でサーバーに渡す QWEN_MODE。どの組も accuracy の予算に収まる（balance より RAM の割合が大きく、VRAM は同じ）
SERVE_MODE = "accuracy"
SAME_MODE = "accuracy"  # ③の「実行できる」の基準
TRY_MODE = "accuracy"  # 試し測りの予算（force の印を付けるかの判定と、VRAM の予算）
SET_ORDER = ["te-fixed", "dit-fixed"]
CPU_NOISE = re.compile(r"\(r\)|\(tm\)|@.*$|\b\d+(st|nd|rd|th) gen\b|\bintel\b|\bcore\b|\bamd\b|\bprocessor\b|\bcpu\b|"
                       r"\b\d+-cores?\b|\bwith radeon graphics\b")
GPU_DROP = {"nvidia", "geforce", "gpu", "workstation", "edition"}


def _slug(words: list[str]) -> str:
    return "-".join(w for w in words if w)


def cpu_part() -> str:
    """例: i9-14900hx、i5-11400f、ryzen-9-7950x、cortex-x925-cortex-a725（ARM はコアの種類ごとの型番）。"""
    name = autoconfig._cpu_name()
    return _slug(re.split(r"[^0-9a-z]+", CPU_NOISE.sub(" ", name.lower()))) or "cpu"


def ram_info() -> dict:
    """udev が DMI から読んだメモリの情報（root 不要）。世代・実際の速度・搭載容量。読めなければ空。"""
    try:
        out = subprocess.run(["udevadm", "info", "/sys/devices/virtual/dmi/id"], capture_output=True, text=True,
                             timeout=10).stdout
    except (OSError, subprocess.SubprocessError):
        return {}
    props = dict(ln[3:].split("=", 1) for ln in out.splitlines() if ln.startswith("E: ") and "=" in ln)
    sizes, types, speeds, rated = [], set(), set(), set()
    for k, v in props.items():
        m = re.fullmatch(r"MEMORY_DEVICE_(\d+)_SIZE", k)
        if m and v.isdigit() and int(v) > 0:
            i = m.group(1)
            sizes.append(int(v))
            types.add(props.get(f"MEMORY_DEVICE_{i}_TYPE", ""))
            rated.add(props.get(f"MEMORY_DEVICE_{i}_SPEED_MTS", ""))
            speeds.add(props.get(f"MEMORY_DEVICE_{i}_CONFIGURED_SPEED_MTS") or props.get(f"MEMORY_DEVICE_{i}_SPEED_MTS", ""))
    if not sizes:
        return {}
    pick = lambda xs: min((x for x in xs if x), default=None)  # noqa: E731  混在していれば遅い方・小さい方
    return {"type": pick(types), "speed_mts": int(pick(speeds)) if pick(speeds) else None,
            "rated_speed_mts": int(pick(rated)) if pick(rated) else None,
            "installed_bytes": sum(sizes), "modules": len(sizes)}


def ram_part(machine) -> str:
    """例: ddr5-4800-64GiB。DMI が読めなければ OS から見える容量だけ（ram-63GiB）。"""
    r = ram_info()
    if r.get("installed_bytes"):
        return _slug([(r.get("type") or "ram").lower(), str(r.get("speed_mts") or ""), f"{round(r['installed_bytes'] / GIB)}GiB"])
    return f"ram-{round(machine.ram_bytes / GIB)}GiB"


def gpu_part(machine) -> str:
    """例: rtx4090-laptop-16GiB、rtx3060-12GiB、rtx-a6000-48GiB。型番が数字で始まるときだけ rtx とつなげる。

    CPU と GPU でメモリを共有する GPU（GB10 など）は、VRAM の代わりに unified を付ける（容量は RAM の部分に出る）。例: gb10-unified
    """
    # 型番に含まれる容量（80GB など）は、末尾に付ける VRAM と重なるので落とす
    words = [w for w in re.split(r"[^0-9a-z]+", machine.gpu_name.lower())
             if w and w not in GPU_DROP and not re.fullmatch(r"\d+gb", w)]
    if len(words) >= 2 and words[0] in ("rtx", "gtx") and words[1][0].isdigit():
        words = [words[0] + words[1], *words[2:]]
    return _slug([*words, "unified" if machine.unified else f"{round(machine.vram_bytes / GIB)}GiB"])


def cuda_part() -> str:
    """setup.sh が選んだビルド（.venv/device-profile.json の variant）。例: CU130。"""
    prof = Path(__file__).resolve().parents[1] / ".venv/device-profile.json"
    try:
        v = json.loads(prof.read_text()).get("variant") or ""
    except (OSError, json.JSONDecodeError):
        v = ""
    return v.upper() or "CUDA-unknown"


def hw_name() -> str:
    """端末の呼び名: CPU_RAM（世代-速度-容量）_GPU（型番-容量）_CUDA。ホスト名・IP アドレスは使わない。

    例: i9-14900hx_ddr5-4800-64GiB_rtx4090-laptop-16GiB_CU130
    """
    machine = autoconfig.detect_or_exit()
    return "_".join([cpu_part(), ram_part(machine), gpu_part(machine), cuda_part()])


def parse_size(text: str | None) -> int | None:
    """systemd の大きさの書き方（43G・512M・infinity）をバイトにする。1024 進。空・infinity なら None。"""
    if not text or text.strip().lower() in ("infinity", "max"):
        return None
    m = re.fullmatch(r"\s*(\d+(?:\.\d+)?)\s*([KMGT]?)i?B?\s*", text, re.I)
    if not m:
        raise ValueError(f"大きさを読めません: {text}")
    return int(float(m.group(1)) * 1024 ** " KMGT".index(m.group(2).upper() or " "))


def te_tuple(name: str) -> tuple[str, str, int] | None:
    """TE の名前から（名前, ファイル名, バイト数）。ベースモデルの BF16（safetensors）は None。"""
    if name == autoconfig.TE_BASE:
        return None
    return next(t for t in autoconfig.get_model(MODEL).te_quants if t[0] == name)


def bench_tes() -> list[tuple[str, str, int] | None]:
    """ベンチで替える TE（精度の高い順）。TE の GGUF すべて。"""
    return list(autoconfig.get_model(MODEL).te_quants)


def best(machine: autoconfig.Machine, dit: str, te: tuple[str, str, int] | None, mode: str) -> autoconfig.Candidate | None:
    """DiT と TE を決めたときに、予算に収まるうち最も速いオフロード方式の組。収まらなければ None。"""
    fits = [c for c in autoconfig.candidates(machine, MODEL, mode=mode, tes=[te]) if c.quant == dit and c.fits]
    return min(fits, key=autoconfig.rank_key) if fits else None


def best_vram(machine: autoconfig.Machine, dit: str, te: tuple[str, str, int] | None, mode: str) -> autoconfig.Candidate | None:
    """試し測り用: RAM の予算は見ずに、VRAM の予算に収まるうち最も速いオフロード方式の組。収まらなければ None。"""
    vram = autoconfig.budget(machine, mode).vram_bytes
    cs = [c for c in autoconfig.candidates(machine, MODEL, mode=mode, tes=[te])
          if c.quant == dit and (c.offload == "none" if machine.unified else c.vram_bytes <= vram)]
    return min(cs, key=lambda c: (not c.fits, autoconfig.rank_key(c))) if cs else None


def parse_tries(text: str | None) -> list[tuple[str, str, str | None]]:
    """``--try`` の値（``DIT:TE[:OFFLOAD],...``）を [(DiT, TE, オフロード方式か None)] にする。名前が不正なら ValueError。

    オフロード方式を書くと、見積もりによらずその方式で測る（見積もりの係数がまだ仮の値のモデルで、方式ごとに測るため。#95）。
    """
    m = autoconfig.get_model(MODEL)
    dits, tes = {q[0] for q in m.quants}, {t[0] for t in m.te_quants}
    out = []
    for item in (x.strip() for x in (text or "").split(",")):
        if not item:
            continue
        parts = item.split(":")
        offload = parts[2] if len(parts) == 3 else None
        if len(parts) not in (2, 3) or parts[0] not in dits or parts[1] not in tes or (
                offload is not None and offload not in autoconfig.OFFLOADS):
            raise ValueError(f"--try の組が不正です: {item}（DIT:TE か DIT:TE:OFFLOAD の形。DiT: {' / '.join(sorted(dits))}、"
                             f"TE: {' / '.join(sorted(tes))}、オフロード方式: {' / '.join(autoconfig.OFFLOADS)}）")
        out.append((parts[0], parts[1], offload))
    return out


# MiniMax-H3-Image で、すべての組に TE の残層を足して測るか（bench/run.sh の --h3-text。#153）。
# 足さないときは、残層を見積もりにも入れない（残層を入れる前の記録と同じ条件）
H3_TEXT = os.environ.get("BENCH_H3_TEXT") == "1"


def tail_of(c: autoconfig.Candidate) -> tuple[str, str, int] | None:
    """その組に足す TE の残層（--h3-text のときだけ）。"""
    return autoconfig.te_tail(autoconfig.get_model(MODEL), c.te_quant) if H3_TEXT else None


def missing_files(c: autoconfig.Candidate) -> list[str]:
    """その組で、キャッシュに無い GGUF のリポジトリのファイル名（TE のビジョン部・VAE と、--h3-text なら TE の残層を含む）。"""
    tail = tail_of(c)
    files = [c.gguf_file] + ([c.te_file] if c.te_file else []) + ([tail[1]] if tail else [])
    return [f for f in files if autoconfig.local_gguf(f, MODEL) is None] + autoconfig.missing_shared(MODEL)


def te_rank(name: str) -> int:
    return -1 if name == autoconfig.TE_BASE else autoconfig.QUANT_NAMES.index(name)


def plan(machine: autoconfig.Machine, modes: list[str], same: bool = True,
         tries: list[tuple[str, str, str | None]] | None = None) -> dict:
    """測る組み合わせ（runs）、集合ごとの基準の組と予算（sets）、外した組（skipped）を返す。"""
    m = autoconfig.get_model(MODEL)
    sets: dict[str, dict] = {}
    runs: dict[tuple[str, str, str], dict] = {}
    skipped: list[dict] = []

    def add(c: autoconfig.Candidate, key: str) -> None:
        k = (c.quant, c.te_quant, c.offload)
        if k not in runs:
            tail = tail_of(c)
            # 残層は CPU に置くので、その分を RAM の見積もりに足す（autoconfig.py が選んだ組では足してある）
            ram = c.ram_bytes + (autoconfig.tail_ram(tail) if tail and not c.tail_file else 0)
            runs[k] = {"dit": c.quant, "te": c.te_quant, "offload": c.offload, "gguf_file": c.gguf_file, "te_file": c.te_file,
                       "tail_file": tail[1] if tail else "",
                       "est_vram_gib": round(c.vram_bytes / GIB, 1), "est_ram_gib": round(ram / GIB, 1),
                       "est_quality": c.quality, "missing": missing_files(c), "sets": []}
        if key == "try" and not c.fits:
            runs[k]["force"] = True
        runs[k]["sets"].append(key)
        sets[key]["members"].append({"dit": c.quant, "te": c.te_quant, "offload": c.offload})

    def budget_info(mode: str) -> dict:
        b = autoconfig.budget(machine, mode)
        return {"ram_gib": round(b.ram_bytes / GIB, 1), "vram_gib": round(b.vram_bytes / GIB, 1), "ram_ratio": b.ram_ratio,
                "vram_ratio": b.vram_ratio, "limited": b.limited, "describe": b.describe(machine)}

    for mode in modes:
        try:
            anchor = autoconfig.choose(machine, model=MODEL, mode=mode, te_quant="auto")
        except SystemExit as e:
            for kind in SET_ORDER:
                sets[f"{mode}:{kind}"] = {"mode": mode, "kind": kind, "budget": budget_info(mode), "anchor": None,
                                          "error": str(e), "members": []}
            continue
        anchor_info = {"dit": anchor.quant, "te": anchor.te_quant, "offload": anchor.offload, "est_quality": anchor.quality}
        for kind in SET_ORDER:
            sets[f"{mode}:{kind}"] = {"mode": mode, "kind": kind, "budget": budget_info(mode), "anchor": anchor_info,
                                      "members": []}
        # ① TE を基準の組に固定し、DiT を替える
        for dit, _, _ in m.quants:
            c = best(machine, dit, te_tuple(anchor.te_quant), mode)
            if c:
                add(c, f"{mode}:te-fixed")
            else:
                skipped.append({"set": f"{mode}:te-fixed", "dit": dit, "te": anchor.te_quant, "reason": "予算に収まらない"})
        # ② DiT を基準の組に固定し、TE を替える
        for te in bench_tes():
            name = te[0] if te else autoconfig.TE_BASE
            c = best(machine, anchor.quant, te, mode)
            if c:
                add(c, f"{mode}:dit-fixed")
            else:
                skipped.append({"set": f"{mode}:dit-fixed", "dit": anchor.quant, "te": name, "reason": "予算に収まらない"})
    if same:
        # ③ 同じ量子化の組
        sets["same"] = {"mode": SAME_MODE, "kind": "same", "budget": budget_info(SAME_MODE), "anchor": None, "members": []}
        te_names = {t[0] for t in m.te_quants}
        for dit, _, _ in m.quants:
            if dit not in te_names:
                continue
            te_name = dit
            c = best(machine, dit, te_tuple(te_name), SAME_MODE)
            if c:
                add(c, "same")
            else:
                skipped.append({"set": "same", "dit": dit, "te": te_name, "reason": "予算に収まらない"})
    if tries:
        # 試し測り（#128）: 指定した組を、予算に収まるかによらず測る
        sets["try"] = {"mode": TRY_MODE, "kind": "try", "budget": budget_info(TRY_MODE), "anchor": None, "members": []}
        for dit, te_name, offload in tries:
            if offload:
                c = next((x for x in autoconfig.candidates(machine, MODEL, mode=TRY_MODE, tes=[te_tuple(te_name)])
                          if x.quant == dit and x.offload == offload), None)
            else:
                c = best_vram(machine, dit, te_tuple(te_name), TRY_MODE)
            if c:
                add(c, "try")
            else:
                skipped.append({"set": "try", "dit": dit, "te": te_name, "reason": "VRAM の予算に収まらない"})
    ordered = sorted(runs.values(), key=lambda r: (autoconfig.QUANT_NAMES.index(r["dit"]), te_rank(r["te"]),
                                                    autoconfig.OFFLOADS.index(r["offload"])))
    for r in ordered:
        r["downloaded"] = not r["missing"]
    return {"schema": 2, "model_type": m.model_type, "model": m.key, "repo": m.repo, "revision": m.revision, "serve_mode": SERVE_MODE,
            "h3_text": H3_TEXT and bool(m.te_tails),
            "machine": {"ram_gib": round(machine.ram_bytes / GIB, 1), "vram_gib": round(machine.vram_bytes / GIB, 1),
                        "unified": machine.unified,
                        "ram_limit_gib": round(machine.ram_limit_bytes / GIB, 1) if machine.ram_limit_bytes else None},
            "base_downloaded": autoconfig.base_is_local(MODEL), "sets": sets, "runs": ordered, "skipped": skipped}


def set_label(key: str) -> str:
    """集合の表示名（例: accuracy ①、balance ②、③）。"""
    if key == "same":
        return "③"
    if key == "try":
        return "試し"
    mode, kind = key.split(":")
    return f"{mode} {'①' if kind == 'te-fixed' else '②'}"


def te_label(name: str) -> str:
    return "BF16（safetensors）" if name == autoconfig.TE_BASE else name


def main() -> None:
    # 残層は H3_TEXT（--h3-text）で全部の組に足すか足さないかを決めるので、autoconfig.py の「予算に収まる組だけ足す」は使わない
    os.environ[autoconfig.ENV_H3_TEXT] = "0"
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--modes", default="accuracy,balance", help="①②を測るモード（カンマ区切り）")
    p.add_argument("--no-same", action="store_true", help="③（同じ量子化の組）を測らない")
    p.add_argument("--try", dest="tries", default=None,
                   help="予算によらず測る組（DIT:TE か DIT:TE:OFFLOAD のカンマ区切り。例: IQ2_XS:IQ2_XS,Q4_K_M:Q4_K_M:te-layer）。"
                   "集合「試し」になる（#128・#95）")
    p.add_argument("--mem-high", default=None, help="計測のジョブの MemoryHigh（例: 43G）。予算の基準になる")
    p.add_argument("--mem-max", default=None, help="計測のジョブの MemoryMax（例: 44G）。予算の基準になる")
    p.add_argument("--json", action="store_true", help="JSON で出力する")
    p.add_argument("--model-type", default=None, choices=list(autoconfig.MODEL_TYPES),
                   help="モデル種別（既定は環境変数 ATELIER_MODEL_TYPE、無ければ qwen。その既定の版を測る。#136）")
    p.add_argument("--hw-name", action="store_true", help="ハードウェアから作った端末の呼び名だけを出す（CPU_RAM_GPU_CUDA）")
    a = p.parse_args()
    global MODEL
    MODEL = autoconfig.get_model_type(a.model_type).default_model
    if a.hw_name:
        print(hw_name())
        return
    modes = [x.strip() for x in a.modes.split(",") if x.strip()]
    for mode in modes:
        if mode not in autoconfig.RUN_MODES:
            p.error(f"未知のモード: {mode}（{' / '.join(autoconfig.RUN_MODES)}）")
    try:
        tries = parse_tries(a.tries)
    except ValueError as e:
        p.error(str(e))
    machine = autoconfig.detect_or_exit()
    limits = [x for x in (parse_size(a.mem_high), parse_size(a.mem_max)) if x]
    if limits:
        machine = dataclasses.replace(machine, ram_limit_bytes=min(limits))
    res = plan(machine, modes, same=not a.no_same, tries=tries)
    if a.json:
        print(json.dumps(res, ensure_ascii=False, indent=1))
        return
    print(f"モデル: {res['model']}（{res['repo']}@{res['revision'][:7]}）")
    for key, s in res["sets"].items():
        head = f"{set_label(key)}（--mode {s['mode']}、予算 {s['budget']['describe']}）"
        if s.get("error"):
            print(f"  {head}: 測らない（{s['error']}）")
            continue
        if s["anchor"]:
            an = s["anchor"]
            fixed = f"TE {te_label(an['te'])} に固定" if s["kind"] == "te-fixed" else f"DiT {an['dit']} に固定"
            print(f"  {head}: 基準の組 DiT {an['dit']} × TE {te_label(an['te'])}・{an['offload']} → {fixed}、{len(s['members'])} 組")
        elif s["kind"] == "try":
            print(f"  {head}: 指定した組（予算外の試し測り。RAM の予算は見ない）、{len(s['members'])} 組")
        else:
            print(f"  {head}: 同じ量子化の組、{len(s['members'])} 組")
    print(f"測る組み合わせ（重なりを除いて {len(res['runs'])} 組）:")
    for r in res["runs"]:
        mark = "取得済" if r["downloaded"] else "未取得: " + ", ".join(r["missing"])
        if r.get("force"):
            mark += "・予算外"
        sets = "・".join(set_label(k) for k in r["sets"])
        print(f"  DiT {r['dit']:<7} TE {te_label(r['te']):<19} {r['offload']:<11} VRAM {r['est_vram_gib']:>5} GiB  "
              f"RAM {r['est_ram_gib']:>5} GiB  画質 {r['est_quality']:>5}  [{sets}]  {mark}")
    if not res["base_downloaded"]:
        print(f"  ベースモデル（{autoconfig.base_repo(MODEL)[0]}。設定類）が未取得です")


if __name__ == "__main__":
    main()
