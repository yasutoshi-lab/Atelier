"""bench/plan.py の組み合わせの決め方（#106）。

    .venv/bin/python -m pytest bench/tests
"""

import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "bench"))
sys.path.insert(0, str(ROOT / "scripts"))
import autoconfig as a  # noqa: E402
import plan as p  # noqa: E402

GIB = a.GIB


def machine(ram_gib: float, vram_gib: float, limit_gib: float | None = None) -> a.Machine:
    return a.Machine("cpu", 8, "x86_64", int(ram_gib * GIB), "gpu", int(vram_gib * GIB), "8.6",
                     int(limit_gib * GIB) if limit_gib else None)


@pytest.fixture(autouse=True)
def _offline(monkeypatch: pytest.MonkeyPatch) -> None:
    for key in ("ATELIER_MODEL_TYPE", "QWEN_MODE", "QWEN_MODEL", "QWEN_QUANT", "QWEN_TE_QUANT", "QWEN_OFFLOAD"):
        monkeypatch.delenv(key, raising=False)
    # キャッシュの有無に左右されないように、どれも取得済みとみなす
    monkeypatch.setattr(a, "local_gguf", lambda f, model=None: Path("/x") / f)
    monkeypatch.setattr(a, "base_is_local", lambda model=None: True)


def members(res: dict, key: str) -> list[tuple[str, str, str]]:
    return [(m["dit"], m["te"], m["offload"]) for m in res["sets"][key]["members"]]


def test_anchor_is_setup_choice() -> None:
    """基準の組は setup.sh（choose）がそのモードで選ぶ組と同じ。"""
    m = machine(64, 16, limit_gib=43)
    res = p.plan(m, ["accuracy", "balance"])
    for mode in ("accuracy", "balance"):
        c = a.choose(m, model="turbo", mode=mode, te_quant="auto")
        for kind in ("te-fixed", "dit-fixed"):
            an = res["sets"][f"{mode}:{kind}"]["anchor"]
            assert (an["dit"], an["te"], an["offload"]) == (c.quant, c.te_quant, c.offload)


def test_te_fixed_and_dit_fixed() -> None:
    """① は TE が基準の組のまま DiT が替わり、② は DiT が基準の組のまま TE が替わる。"""
    res = p.plan(machine(64, 16, limit_gib=43), ["balance"], same=False)
    an = res["sets"]["balance:te-fixed"]["anchor"]
    one = members(res, "balance:te-fixed")
    two = members(res, "balance:dit-fixed")
    assert {te for _, te, _ in one} == {an["te"]}
    assert len({dit for dit, _, _ in one}) == len(one) > 1
    assert {dit for dit, _, _ in two} == {an["dit"]}
    assert len({te for _, te, _ in two}) == len(two) > 1
    # 自動では選ばない IQ2 系も、収まれば測る。TE の GGUF の BF16 は測らない
    assert "IQ2_XS" in {dit for dit, _, _ in one}
    assert "BF16" not in {te for _, te, _ in two}


def test_members_fit_budget_and_fastest_offload() -> None:
    """どの組もその集合の予算に収まり、オフロード方式は収まるうち最も速いもの。"""
    m = machine(64, 16, limit_gib=43)
    res = p.plan(m, ["accuracy", "balance"])
    for key, s in res["sets"].items():
        b = a.budget(m, s["mode"])
        for dit, te, off in members(res, key):
            cs = [c for c in a.candidates(m, "turbo", mode=s["mode"], tes=[p.te_tuple(te)]) if c.quant == dit and c.fits]
            assert cs, (key, dit, te)
            assert off == min(cs, key=a.rank_key).offload
            c = next(c for c in cs if c.offload == off)
            assert c.ram_bytes <= b.ram_bytes and c.vram_bytes <= b.vram_bytes


def test_same_quant_pairs() -> None:
    """③ は DiT と TE が同じ量子化（BF16 は TE の safetensors）。"""
    res = p.plan(machine(64, 16, limit_gib=43), ["balance"])
    pairs = members(res, "same")
    assert pairs
    for dit, te, _ in pairs:
        assert te == dit
    assert res["sets"]["same"]["mode"] == "accuracy"


def test_runs_are_deduplicated() -> None:
    """同じ組が複数の集合に入っても、runs には 1 回だけ。入っていた集合はすべて残す。"""
    res = p.plan(machine(64, 16, limit_gib=43), ["accuracy", "balance"])
    keys = [(r["dit"], r["te"], r["offload"]) for r in res["runs"]]
    assert len(keys) == len(set(keys))
    total = sum(len(s["members"]) for s in res["sets"].values())
    assert sum(len(r["sets"]) for r in res["runs"]) == total
    assert any(len(r["sets"]) > 1 for r in res["runs"])


def test_balance_anchor_not_extreme() -> None:
    """片方を BF16 に固定して、もう片方が IQ2 系しか収まらない、ということにはならない（段 A を優先する）。"""
    res = p.plan(machine(48, 12, limit_gib=38), ["balance"], same=False)
    an = res["sets"]["balance:te-fixed"]["anchor"]
    assert an["dit"] in a.TIER_A_DIT and an["te"] in a.TIER_A_TE


def test_limit_is_budget_base() -> None:
    """予算の基準はメモリ上限（--mem-high・--mem-max の小さいほう）。"""
    assert p.parse_size("43G") == 43 * GIB
    assert p.parse_size("512M") == 512 * 1024**2
    assert p.parse_size("infinity") is None
    res = p.plan(machine(64, 16, limit_gib=40), ["balance"], same=False)
    assert res["sets"]["balance:te-fixed"]["budget"]["ram_gib"] == round(40 * 0.6, 1)


def test_no_fit_is_recorded() -> None:
    """予算に収まる組が無いモードは、理由を残して測らない。"""
    res = p.plan(machine(8, 4), ["balance"], same=False)
    assert res["sets"]["balance:te-fixed"]["error"]
    assert res["runs"] == []


def test_gpu_part_unified() -> None:
    """メモリを共有する GPU は、VRAM の容量の代わりに unified を付ける（#122）。"""
    m = a.Machine("cpu", 20, "aarch64", int(121.7 * GIB), "NVIDIA GB10", int(121.7 * GIB), "12.1", unified=True)
    assert p.gpu_part(m) == "gb10-unified"
    assert p.gpu_part(machine(64, 16)).endswith("16GiB")


SMALL = machine(19.4, 8, limit_gib=13)  # 予算に収まる組が無い端末（VRAM 8 GB・RAM 20 GB・上限 13G）


def test_try_measures_out_of_budget() -> None:
    """--try の組は、予算に収まらなくても集合「試し」で測り、force の印を付ける（#128）。"""
    res = p.plan(SMALL, ["accuracy", "balance"], tries=[("IQ2_XS", "IQ2_XS", None), ("IQ2_S", "IQ2_S", None)])
    assert all(res["sets"][f"{m}:{k}"].get("error") for m in ("accuracy", "balance") for k in p.SET_ORDER)
    assert members(res, "try") == [("IQ2_XS", "IQ2_XS", "full-layer"), ("IQ2_S", "IQ2_S", "full-layer")]
    assert all(r["force"] for r in res["runs"])
    vram = a.budget(SMALL, p.TRY_MODE).vram_bytes / GIB
    assert all(r["est_vram_gib"] <= vram for r in res["runs"])
    assert p.set_label("try") == "試し"


def test_try_in_budget_has_no_force() -> None:
    """予算に収まる組を --try で指定しても force は付けない。ほかの集合と重なれば 1 回だけ測る。"""
    m = machine(64, 16, limit_gib=43)
    an = a.choose(m, model="turbo", mode="accuracy", te_quant="auto")
    res = p.plan(m, ["accuracy"], same=False, tries=[(an.quant, an.te_quant, None)])
    run = next(r for r in res["runs"] if (r["dit"], r["te"]) == (an.quant, an.te_quant))
    assert "try" in run["sets"] and len(run["sets"]) > 1
    assert not run.get("force")


def test_parse_tries() -> None:
    assert p.parse_tries("IQ2_XS:IQ2_XS, Q8_0:BF16") == [("IQ2_XS", "IQ2_XS", None), ("Q8_0", "BF16", None)]
    # オフロード方式も指定できる（#95）
    assert p.parse_tries("Q4_K_M:Q4_K_M:te-layer") == [("Q4_K_M", "Q4_K_M", "te-layer")]
    assert p.parse_tries(None) == []
    for bad in ("IQ2_XS", "XX:Q8_0", "Q8_0:XX", "Q8_0:Q8_0:nope"):
        with pytest.raises(ValueError):
            p.parse_tries(bad)


def test_plan_for_minimax(monkeypatch: pytest.MonkeyPatch) -> None:
    """モデル種別を minimax にすると、MiniMax-H3-Image の GGUF と見積もりで組み合わせを決める（#136）。"""
    monkeypatch.setattr(p, "MODEL", "h3")
    res = p.plan(machine(64, 16), ["accuracy"])
    assert (res["model_type"], res["model"], res["repo"]) == ("minimax", "h3", "yasutoshi-lab/MiniMax-H3-Image-GGUF")
    c = a.choose(machine(64, 16), model="h3", mode="accuracy", te_quant="auto")
    an = res["sets"]["accuracy:te-fixed"]["anchor"]
    assert (an["dit"], an["te"], an["offload"]) == (c.quant, c.te_quant, c.offload)
    assert res["runs"]


def test_minimax_tail(monkeypatch: pytest.MonkeyPatch) -> None:
    """--h3-text（BENCH_H3_TEXT=1）なら、すべての組に TE の残層を足して見積もり、取得済みかも確かめる。付けなければ足さない（#153）。"""
    monkeypatch.setattr(p, "MODEL", "h3")
    monkeypatch.setenv(a.ENV_H3_TEXT, "0")  # main() と同じく、autoconfig.py の「収まれば足す」は使わない
    off = p.plan(machine(64, 16), ["accuracy"])
    assert off["h3_text"] is False and all(r["tail_file"] == "" for r in off["runs"])
    monkeypatch.setattr(p, "H3_TEXT", True)
    on = p.plan(machine(64, 16), ["accuracy"])
    assert on["h3_text"] is True
    by_key = {(r["dit"], r["te"], r["offload"]): r for r in off["runs"]}
    for r in on["runs"]:
        tail = a.te_tail(a.MODELS["h3"], r["te"])
        assert r["tail_file"] == tail[1]
        base = by_key.get((r["dit"], r["te"], r["offload"]))
        if base:
            assert r["est_ram_gib"] == pytest.approx(base["est_ram_gib"] + a.tail_ram(tail) / GIB, abs=0.1)
    monkeypatch.setattr(a, "local_gguf", lambda f, model=None: None if "tail" in f else Path("/x") / f)
    missing = p.plan(machine(64, 16), ["accuracy"])
    assert all(r["tail_file"] in r["missing"] for r in missing["runs"])
