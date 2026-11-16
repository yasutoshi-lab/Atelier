"""scripts/autoconfig.py の --mode による選択（#103）。

    .venv/bin/python -m pytest scripts/tests
"""

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import autoconfig as a  # noqa: E402

GIB = a.GIB


def machine(ram_gib: float, vram_gib: float) -> a.Machine:
    return a.Machine("cpu", 8, "x86_64", int(ram_gib * GIB), "gpu", int(vram_gib * GIB), "8.6")


@pytest.fixture(autouse=True)
def _clean_env(monkeypatch: pytest.MonkeyPatch) -> None:
    for key in ("ATELIER_MODEL_TYPE", "QWEN_MODE", "QWEN_MODEL", "QWEN_QUANT", "QWEN_TE_QUANT", "QWEN_OFFLOAD"):
        monkeypatch.delenv(key, raising=False)


def pick(m: a.Machine, **kw: object) -> a.Candidate:
    return a.choose(m, model=kw.pop("model", "turbo"), **kw)  # type: ignore[arg-type]


def test_default_mode_is_balance() -> None:
    assert a.run_mode() == "balance"
    b = a.budget(machine(100, 10))
    assert (b.ram_bytes, b.vram_bytes) == (int(60 * GIB), int(9.7 * GIB))


def test_mode_from_env(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("QWEN_MODE", "accuracy")
    assert a.budget(machine(100, 10)).ram_ratio == 0.92


def test_cgroup_limit_replaces_total() -> None:
    """scripts/run_job.sh などのメモリ上限の中では、上限を総容量の代わりにする。"""
    m = machine(64, 16)
    m.ram_limit_bytes = 42 * GIB
    b = a.budget(m, "accuracy")
    assert b.ram_bytes == int(42 * GIB * 0.92)
    assert "メモリ上限 42.0 GiB の 92%" in b.describe(m)


def test_unknown_mode() -> None:
    with pytest.raises(SystemExit, match="未知のモード"):
        a.run_mode("fast")


@pytest.mark.parametrize(
    ("ram", "vram", "mode", "expected"),
    [
        # RAM 48 GiB・VRAM 12 GB: balance は TE を GGUF にし、accuracy は BF16 × BF16
        (46.9, 12, "balance", ("Q8_0", "Q8_0", "full-layer")),
        (46.9, 12, "accuracy", ("BF16", "BF16", "full-layer")),
        # RAM 32 GiB: 段 A に収まらなければ、DiT は Q6_K に残して TE を削る
        (32, 8, "balance", ("Q6_K", "IQ3_S", "full-layer")),
        (32, 8, "accuracy", ("Q8_0", "Q8_0", "full-layer")),
        # VRAM が十分なら転送の無い none
        (500, 96, "balance", ("BF16", "BF16", "none")),
    ],
)
def test_choice_by_mode(ram: float, vram: float, mode: str, expected: tuple[str, str, str]) -> None:
    c = pick(machine(ram, vram), mode=mode)
    assert (c.quant, c.te_quant, c.offload) == expected
    b = a.budget(machine(ram, vram), mode)
    assert c.ram_bytes <= b.ram_bytes and c.vram_bytes <= b.vram_bytes


def test_balance_uses_less_ram_than_accuracy() -> None:
    m = machine(46.9, 12)
    assert pick(m, mode="balance").ram_bytes < pick(m, mode="accuracy").ram_bytes


def test_tier_a_before_quality() -> None:
    """段 A（DiT が Q6_K 以上）は、段 B のより画質の推定が高い組み合わせより先に選ぶ。"""
    assert a.tier("Q6_K", "IQ4_XS") == 0
    assert a.tier("Q5_K_M", "Q8_0") == 1
    assert a.tier("Q8_0", "IQ3_S") == 1


def test_quality_matches_measured_pairs() -> None:
    """推定の画質が、doc/quant-gguf.md ③の実測より高くならず、1.5 dB 以内で合う。"""
    measured = {"Q8_0": 33.25, "Q6_K": 30.84, "Q5_K_M": 27.80, "Q4_K_M": 23.36, "IQ4_XS": 22.56, "IQ3_S": 21.51}
    for q, psnr in measured.items():
        assert psnr - 1.5 < a.quality("turbo", q, q) < psnr + 0.1, q
    assert a.quality("turbo", "BF16", a.TE_BASE) == a.QUALITY_REFERENCE


def test_ram_estimate_matches_measured_pairs() -> None:
    """RAM の見積もりが、doc/quant-gguf.md ③（full-layer）の実測を大きく下回らない。"""
    m = a.get_model("turbo")
    dit = {q: size for q, _, size in m.quants}
    te = {t[0]: t for t in m.te_quants}
    measured_mib = {"Q8_0": 25593, "Q6_K": 24590, "Q5_K_M": 20823, "Q4_K_M": 16200, "IQ4_XS": 19518}
    for q, mib in measured_mib.items():
        _, ram = a.estimate(dit[q], "full-layer", te[q], dit_quant=q)
        assert ram >= mib * a.MIB - 0.5 * GIB, q


def test_te_layer_ram_covers_bench() -> None:
    """te-layer の RAM の見積もりが、#106 のベンチ（RTX 4090 Laptop）の実測を下回らない（#108）。"""
    m = a.get_model("turbo")
    dit = {q: size for q, _, size in m.quants}
    te = {t[0]: t for t in m.te_quants}
    measured_mib = {  # (DiT, TE): RAM のピーク（文字からの生成・参考画像ありの大きいほう）
        ("IQ2_S", None): 24305, ("IQ2_XS", None): 23984, ("IQ3_XXS", None): 24027,
        ("IQ2_S", "Q8_0"): 17562, ("IQ2_XS", "Q8_0"): 15418, ("IQ3_XXS", "Q8_0"): 15498,
        ("IQ3_XXS", "IQ3_XXS"): 11224, ("IQ2_S", "IQ2_S"): 9051, ("IQ2_XS", "IQ2_XS"): 9007,
    }
    for (d, t), mib in measured_mib.items():
        _, ram = a.estimate(dit[d], "te-layer", te[t] if t else None, dit_quant=d)
        assert ram >= mib * a.MIB, (d, t)


def test_te_layer_reserves_reference_images() -> None:
    """VRAM 16 GB では、参考画像ありで VRAM 不足になる te-layer を選ばない。"""
    c = pick(machine(64, 16), mode="balance", quant="Q4_K_M")
    assert c.offload == "full-layer"


def test_fixed_parts_are_respected() -> None:
    c = pick(machine(64, 16), mode="balance", quant="Q8_0", te_quant="Q6_K")
    assert (c.quant, c.te_quant) == ("Q8_0", "Q6_K")


def test_turbo_te_bf16_is_gguf() -> None:
    """Turbo 版の TE の BF16 は GGUF（ベースモデルの safetensors は使わない）。旧名の BF16-safetensors も GGUF の BF16。"""
    assert a.te_options("turbo")[0] == next(t for t in a.get_model("turbo").te_quants if t[0] == "BF16")
    assert None not in a.te_options("turbo")
    for name in (a.TE_BASE, "BF16", ""):
        assert a.te_quant_choice("turbo", name)[1] == "text_encoder/TE-BF16.gguf"
    c = pick(machine(64, 16), mode="balance", quant="Q8_0", te_quant=a.TE_BASE)
    assert (c.quant, c.te_quant, c.te_file) == ("Q8_0", "BF16", "text_encoder/TE-BF16.gguf")


def test_fixed_combo_over_budget_stops() -> None:
    with pytest.raises(SystemExit, match="収まる組み合わせがありません（固定: DiT BF16"):
        pick(machine(32, 8), mode="balance", quant="BF16", te_quant=a.TE_BASE, offload="full-layer")


def test_nothing_fits_stops_with_hint() -> None:
    with pytest.raises(SystemExit) as e:
        pick(machine(16, 8), mode="balance")
    msg = str(e.value)
    assert "--mode balance の予算" in msg
    assert "--mode accuracy を試すか" in msg


def test_auto_excludes_low_quants() -> None:
    c = pick(machine(19.4, 8), mode="accuracy", quant="IQ2_XS", te_quant="IQ2_XS")
    assert (c.quant, c.te_quant) == ("IQ2_XS", "IQ2_XS")
    for cand in a.candidates(machine(500, 96), "turbo", mode="balance", tes=a.te_options("turbo")):
        assert cand.te_quant in a.AUTO_TE


def test_uc_keeps_base_te() -> None:
    c = pick(machine(64, 16), mode="balance", model="uc")
    assert c.te_quant == a.TE_BASE
    with pytest.raises(SystemExit, match="text encoder の GGUF がありません"):
        pick(machine(64, 16), mode="balance", model="uc", te_quant="Q8_0")


def test_local_only_picks_from_cache(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    shared = {f for f, _ in a.get_model("turbo").shared_files}
    have = {"transformer/DiT-Q6_K.gguf", "text_encoder/TE-Q8_0.gguf", *shared}
    monkeypatch.setattr(a, "local_gguf", lambda f, model=None: tmp_path / f if f in have else None)
    c = pick(machine(46.9, 12), mode="balance", local_only=True)
    assert (c.quant, c.te_quant) == ("Q6_K", "Q8_0")
    # TE のビジョン部・VAE が無ければ、起動の前に止める
    have -= {a.MMPROJ_FILE}
    with pytest.raises(SystemExit, match="mmproj-F16.gguf"):
        pick(machine(46.9, 12), mode="balance", local_only=True)


def test_base_ignore_by_model() -> None:
    """Turbo 版はベースモデルから設定類だけを取る。UC 版は text encoder・VAE も取る。"""
    turbo, uc = a.base_ignore("turbo"), a.base_ignore("uc")
    assert {"text_encoder/*.safetensors", "vae/*.safetensors"} <= set(turbo)
    assert "text_encoder/*.safetensors" not in uc and "vae/*.safetensors" not in uc
    assert "transformer/*.safetensors" in turbo and "transformer/*.safetensors" in uc


def _fake_caches(tmp_path: Path) -> tuple[Path, Path]:
    base = tmp_path / "base"
    for f in ("model_index.json", "processor/tokenizer.json", "scheduler/scheduler_config.json",
              "text_encoder/config.json", "transformer/config.json", "vae/config.json"):
        (base / f).parent.mkdir(parents=True, exist_ok=True)
        (base / f).write_text("{}")
    snap = tmp_path / "gguf"
    for f, _ in a.get_model("turbo").shared_files:
        (snap / f).parent.mkdir(parents=True, exist_ok=True)
        (snap / f).write_text("x")
    return base, snap


def test_pipeline_dir_uses_gguf_vae(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    base, snap = _fake_caches(tmp_path)
    monkeypatch.setattr(a, "base_snapshot", lambda model=None: str(base))
    monkeypatch.setattr(a, "gguf_snapshot", lambda model=None: snap)
    monkeypatch.setattr(a, "local_gguf", lambda f, model=None: snap / f if (snap / f).is_file() else None)
    root = tmp_path / "pipelines"
    d = a.pipeline_dir("turbo", root=root)
    assert d == root / "turbo"
    assert (d / "vae").resolve() == (snap / "vae").resolve()
    assert (d / "processor").resolve() == (base / "processor").resolve()
    assert sorted(e.name for e in d.iterdir()) == sorted(e.name for e in base.iterdir())
    # 同じ内容ならそのまま使う（作り直さない）
    inode = d.stat().st_ino
    assert a.pipeline_dir("turbo", root=root).stat().st_ino == inode
    # DiT だけ差し替えたものは別のディレクトリ。作業用の一時ディレクトリは残さない
    t = tmp_path / "official-transformer"
    t.mkdir()
    d2 = a.pipeline_dir("turbo", str(t), root=root)
    assert (d2 / "transformer").resolve() == t.resolve() and (d2 / "vae").resolve() == (snap / "vae").resolve()
    assert sorted(e.name for e in root.iterdir()) == ["turbo", "turbo-transformer"]
    # 中身が変わったら置き換える
    monkeypatch.setattr(a, "base_snapshot", lambda model=None: str(tmp_path / "base2"))
    import shutil as _sh
    _sh.copytree(base, tmp_path / "base2")
    d3 = a.pipeline_dir("turbo", root=root)
    assert (d3 / "processor").resolve() == (tmp_path / "base2" / "processor").resolve()
    assert sorted(e.name for e in root.iterdir()) == ["turbo", "turbo-transformer"]


def test_pipeline_dir_stops_without_shared_files(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    base, snap = _fake_caches(tmp_path)
    (snap / "vae" / "config.json").unlink()
    monkeypatch.setattr(a, "base_snapshot", lambda model=None: str(base))
    monkeypatch.setattr(a, "gguf_snapshot", lambda model=None: snap)
    monkeypatch.setattr(a, "local_gguf", lambda f, model=None: snap / f if (snap / f).is_file() else None)
    with pytest.raises(SystemExit, match="vae/config.json"):
        a.pipeline_dir("turbo", root=tmp_path / "pipelines")


def test_download_plan_counts_shared_files(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    m = a.get_model("turbo")
    have = {"transformer/DiT-Q8_0.gguf", "text_encoder/TE-Q8_0.gguf"}
    monkeypatch.setattr(a, "local_gguf", lambda f, model=None: tmp_path / f if f in have else None)
    monkeypatch.setattr(a, "base_is_local", lambda model=None: True)
    monkeypatch.setattr(a, "hf_cache_dir", lambda: tmp_path)
    c = pick(machine(64, 16), mode="balance", quant="Q8_0", te_quant="Q8_0")
    plan = a.download_plan(c, m)
    assert plan["gguf_needed"] == 1
    assert plan["gguf_bytes"] == 7_687_164_960 + sum(size for _, size in m.shared_files)


def test_candidates_without_mode_use_total_capacity() -> None:
    """bench/plan.py は mode を渡さず、総容量で「収まるか」を見る（TE は BF16 だけ）。"""
    cands = a.candidates(machine(46.9, 12), "turbo")
    assert {c.te_quant for c in cands} == {a.TE_BASE}
    assert len(cands) == len(a.get_model("turbo").quants) * len(a.OFFLOADS)


def unified_machine(ram_gib: float, limit_gib: float | None = None) -> a.Machine:
    return a.Machine("cpu", 20, "aarch64", int(ram_gib * GIB), "NVIDIA GB10", int(ram_gib * GIB), "12.1",
                     int(limit_gib * GIB) if limit_gib else None, unified=True)


def test_unified_memory_detected_from_na(monkeypatch: pytest.MonkeyPatch) -> None:
    """memory.total が [N/A] の GPU（GB10）は、メモリを共有する GPU として RAM の総量を VRAM にする（#122）。"""
    import subprocess

    class R:
        returncode = 0
        stdout = "0, GPU-x, NVIDIA GB10, [N/A], 12.1\n"
        stderr = ""

    monkeypatch.setattr(a.shutil, "which", lambda _: "/usr/bin/nvidia-smi")
    monkeypatch.setattr(subprocess, "run", lambda *args, **kw: R())
    monkeypatch.setattr(a, "_ram_bytes", lambda: 121 * GIB)
    monkeypatch.delenv("CUDA_VISIBLE_DEVICES", raising=False)
    assert a._gpu() == ("NVIDIA GB10", 121 * GIB, "12.1", True)
    R.stdout = "0, GPU-x, NVIDIA GeForce RTX 4090, 16376, 8.9\n"
    assert a._gpu() == ("NVIDIA GeForce RTX 4090", 16376 * a.MIB, "8.9", False)


def test_unified_memory_budget_is_shared() -> None:
    """VRAM と RAM の見積もりの合計を、RAM の予算 1 つに収める。オフロードしても減らないので none だけ。"""
    m = unified_machine(121.7)
    b = a.budget(m, "balance")
    assert b.vram_bytes == b.ram_bytes == int(121.7 * GIB * 0.60)
    assert "共有" in b.describe(m)
    cands = a.candidates(m, "turbo", mode="balance", tes=a.te_options("turbo"))
    fits = [c for c in cands if c.fits]
    assert fits and {c.offload for c in fits} == {"none"}
    assert all(c.vram_bytes + c.ram_bytes <= b.ram_bytes for c in fits)
    # VRAM・RAM それぞれは予算に収まっても、合計が超えるなら収まらない
    assert all(not c.fits for c in cands if c.vram_bytes + c.ram_bytes > b.ram_bytes)
    c = pick(m, mode="balance")
    assert (c.quant, c.te_quant, c.offload) == ("BF16", "BF16", "none")


def test_unified_memory_limit_and_message() -> None:
    """メモリ上限が小さければ合計がそれに収まる組を選び、どれも収まらなければ合計の大きさを示して止まる。"""
    c = pick(unified_machine(121.7, limit_gib=47), mode="accuracy")
    assert c.offload == "none" and c.vram_bytes + c.ram_bytes <= int(47 * GIB * 0.92)
    assert (c.quant, c.te_quant) != ("BF16", "BF16")
    with pytest.raises(SystemExit, match="メモリ .*（VRAM .*＋RAM .*）要ります"):
        pick(unified_machine(16), mode="balance")


@pytest.mark.parametrize(
    ("dit", "offload", "measured_gib"),
    [
        # #124 の測り直し（TE BF16 の GGUF）の RAM のピーク。見積もりがこれを下回らないこと（#125）
        ("Q8_0", "full-layer", 32.77),   # RTX 4090 Laptop
        ("IQ4_XS", "full-layer", 31.13),  # RTX 4090 Laptop（safetensors の値からの見積もりを 1.53 GiB 上回った組）
        ("Q4_K_M", "full-layer", 31.71),  # RTX 3060
        ("IQ3_XXS", "te-layer", 24.76),   # RTX 4090 Laptop
    ],
)
def test_te_bf16_gguf_ram_covers_measured(dit: str, offload: str, measured_gib: float) -> None:
    m = a.get_model("turbo")
    te = next(t for t in m.te_quants if t[0] == "BF16")
    size = next(s for q, _, s in m.quants if q == dit)
    _, ram = a.estimate(size, offload, te, dit_quant=dit)
    assert ram / GIB >= measured_gib


def test_ignore_budget_only_when_fully_fixed(monkeypatch) -> None:
    """QWEN_IGNORE_BUDGET=1 は、DiT・TE・オフロード方式をすべて固定したときだけ予算外の組を選ぶ（#128）。"""
    m = a.Machine("cpu", 8, "x86_64", int(19.4 * a.GIB), "gpu", 8 * a.GIB, "8.6", 13 * a.GIB)
    with pytest.raises(SystemExit):
        a.choose(m, "IQ2_XS", "full-layer", model="turbo", mode="accuracy", te_quant="IQ2_XS")
    monkeypatch.setenv("QWEN_IGNORE_BUDGET", "1")
    c = a.choose(m, "IQ2_XS", "full-layer", model="turbo", mode="accuracy", te_quant="IQ2_XS")
    assert (c.quant, c.te_quant, c.offload, c.fits) == ("IQ2_XS", "IQ2_XS", "full-layer", False)
    with pytest.raises(SystemExit):  # オフロード方式を固定しなければ、今までどおり止まる
        a.choose(m, "IQ2_XS", None, model="turbo", mode="accuracy", te_quant="IQ2_XS")


def test_os_reserve_when_total_is_base() -> None:
    """総容量が予算の基準なら、OS の分（RAM_OS_RESERVE）を残す。cgroup の上限が基準なら引かない（#131）。"""
    b = a.budget(machine(19.4, 8), "accuracy")
    assert b.reserved and b.ram_bytes == int(19.4 * GIB) - a.RAM_OS_RESERVE
    big = a.budget(machine(64, 16), "accuracy")
    assert not big.reserved and big.ram_bytes == int(64 * GIB * 0.92)
    m = a.Machine("cpu", 8, "x86_64", int(64 * GIB), "gpu", 16 * GIB, "8.6", 20 * GIB)
    lim = a.budget(m, "accuracy")
    assert lim.limited and not lim.reserved and lim.ram_bytes == int(20 * GIB * 0.92)


def test_low_quants_only_when_nothing_else_fits() -> None:
    """IQ3・IQ2 系は、ほかに予算に収まる組が無いときだけ自動で選ぶ（#131）。"""
    c = pick(machine(19.4, 8), mode="accuracy")
    assert c.quant in a.AUTO_EXCLUDE and c.fits
    assert (c.quant, c.te_quant) == ("IQ3_S", "IQ3_S")
    assert pick(machine(46.9, 12), mode="balance").quant not in a.AUTO_EXCLUDE


def test_fallback_is_next_smaller() -> None:
    """1 段下の組は、選ぶ順で次の組のうち、見積もりの RAM・VRAM が失敗した組以下で、片方は少ないもの（#104）。"""
    m = machine(62.5, 16)
    c = pick(m, mode="accuracy")
    fb = a.fallback(m, (c.quant, c.te_quant, c.offload), model="turbo", mode="accuracy", te_quant="")
    assert fb is not None and fb.fits
    assert a.rank_key(fb) > a.rank_key(c) or fb.quant != c.quant
    assert fb.ram_bytes <= c.ram_bytes and fb.vram_bytes <= c.vram_bytes
    assert (fb.ram_bytes, fb.vram_bytes) != (c.ram_bytes, c.vram_bytes)
    # 利用者が DiT を固定していれば、その中から選ぶ
    fb2 = a.fallback(m, (c.quant, c.te_quant, c.offload), c.quant, model="turbo", mode="accuracy", te_quant="")
    assert fb2 is not None and fb2.quant == c.quant
    # すべて固定していれば、1 段下は無い
    assert a.fallback(m, (c.quant, c.te_quant, c.offload), c.quant, c.offload, model="turbo", mode="accuracy",
                      te_quant=c.te_quant) is None


def test_fallback_on_small_machine() -> None:
    """RAM 20 GB の端末でも 1 段下が選べる（IQ3・IQ2 系の中で）。"""
    m = machine(19.4, 8)
    c = pick(m, mode="accuracy")
    fb = a.fallback(m, (c.quant, c.te_quant, c.offload), model="turbo", mode="accuracy", te_quant="")
    assert fb is not None and fb.quant in a.AUTO_EXCLUDE and fb.ram_bytes < c.ram_bytes
