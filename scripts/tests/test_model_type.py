"""scripts/autoconfig.py のモデル種別（--model-type・ATELIER_MODEL_TYPE。#136）。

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


def _size(model: str, quant: str) -> int:
    return next(s for q, _, s in a.MODELS[model].quants if q == quant)


# --- モデル種別の解決 ----------------------------------------------------------


def test_default_is_qwen_turbo() -> None:
    assert a.get_model_type().key == "qwen"
    assert a.get_model().key == "turbo"


def test_qwen_model_env_still_selects_uc(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("QWEN_MODEL", "uc")
    assert a.get_model().key == "uc"


def test_model_type_from_env(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("ATELIER_MODEL_TYPE", "minimax")
    assert a.get_model().key == "h3"


def test_qwen_model_env_is_ignored_for_minimax(monkeypatch: pytest.MonkeyPatch) -> None:
    """QWEN_MODEL は qwen の版にしか効かない（サービスの環境に残っていても minimax を選べる）。"""
    monkeypatch.setenv("QWEN_MODEL", "uc")
    assert a.get_model(model_type="minimax").key == "h3"


def test_argument_overrides_env(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("ATELIER_MODEL_TYPE", "minimax")
    assert a.get_model(model_type="qwen").key == "turbo"


def test_model_and_type_must_agree() -> None:
    with pytest.raises(SystemExit, match="モデル種別 qwen の版"):
        a.get_model("turbo", "minimax")


def test_unknown_model_type() -> None:
    with pytest.raises(SystemExit, match="未知のモデル種別"):
        a.get_model_type("flux")


def test_every_model_belongs_to_its_type() -> None:
    for t in a.MODEL_TYPES.values():
        for key in t.models:
            assert a.MODELS[key].model_type == t.key
    assert {k for t in a.MODEL_TYPES.values() for k in t.models} == set(a.MODELS)


def test_env_hint() -> None:
    assert a.env_hint("turbo") == "QWEN_MODEL=turbo"
    assert a.env_hint("uc") == "QWEN_MODEL=uc"
    assert a.env_hint("h3") == "ATELIER_MODEL_TYPE=minimax"


# --- qwen の見積もりは変わらない ------------------------------------------------


@pytest.mark.parametrize(
    ("dit", "offload", "te", "expected"),
    [
        # #136 の前（main 61d12a8）の見積もりと同じ値
        ("Q8_0", "full-layer", "Q8_0", (7_821_870_847, 26_836_205_568)),
        ("Q8_0", "te-layer", "BF16", (21_306_038_941, 27_385_444_320)),
        ("Q4_K_M", "none", "IQ4_XS", (22_655_042_909, 6_979_321_856)),
    ],
)
def test_qwen_estimate_unchanged(dit: str, offload: str, te: str, expected: tuple[int, int]) -> None:
    t = a.te_quant_choice("turbo", te)
    assert a.estimate(_size("turbo", dit), offload, t, dit_quant=dit) == expected
    assert a.estimate(_size("turbo", dit), offload, t, dit_quant=dit, model_type="qwen") == expected


def test_qwen_quality_unchanged() -> None:
    assert a.quality("turbo", "Q6_K", "Q5_K_M") == 28.65
    assert a.quality("uc", "Q8_0") == -1.0


# --- minimax の見積もり・選択 ---------------------------------------------------


def test_minimax_uses_its_own_sizes() -> None:
    """同じ量子化でも、minimax の TE（32B の 50 層）は qwen（8B）よりずっと多く RAM を使う。"""
    h3_te = a.te_quant_choice("h3", "Q8_0")
    qw_te = a.te_quant_choice("turbo", "Q8_0")
    _, h3_ram = a.estimate(_size("h3", "Q8_0"), "full-layer", h3_te, dit_quant="Q8_0", model_type="minimax")
    _, qw_ram = a.estimate(_size("turbo", "Q8_0"), "full-layer", qw_te, dit_quant="Q8_0", model_type="qwen")
    # DiT・TE の層（ファイルの大きさ）を CPU に置くので、少なくともその合計は要る
    assert h3_ram > h3_te[2] + _size("h3", "Q8_0")
    assert h3_ram > qw_ram + 25 * GIB


def test_minimax_full_layer_vram_covers_largest_block() -> None:
    """minimax の DiT は層の大きさがばらつく（最大で平均の約 1.9 倍）ので、full-layer の 2 層分は大きい層で見積もる。"""
    t = a.MODEL_TYPES["minimax"]
    dit = _size("h3", "BF16")
    vram, _ = a.estimate(dit, "full-layer", a.te_quant_choice("h3", "Q8_0"), dit_quant="BF16", model_type="minimax")
    largest = 1_544_934_400  # BF16 でいちばん大きい層（GGUF のテンソル一覧から）
    assert vram >= t.dit_nonblock + 2 * largest + t.te_rest + t.vae


def test_minimax_quality_close_to_measured_pairs() -> None:
    """#89 の同じ量子化のペアの実測（sd.cpp）に、推定がおおむね合い（−1.8〜+2.1 dB）、順位は同じ。"""
    measured = {"Q8_0": 29.68, "Q6_K": 26.31, "Q5_K_M": 23.81, "Q4_K_M": 21.66, "IQ4_XS": 19.56,
                "IQ3_S": 16.60, "IQ3_XXS": 16.53, "IQ2_S": 14.51, "IQ2_XS": 13.97}
    est = {q: a.quality("h3", q, q) for q in measured}
    for q, psnr in measured.items():
        assert abs(est[q] - psnr) < 2.2, q
    assert sorted(measured, key=est.get, reverse=True) == list(measured)
    assert a.quality("h3", "BF16", "BF16") == a.QUALITY_REFERENCE


def test_minimax_choice_on_64gib_16gb() -> None:
    c = a.choose(machine(62.5, 16), model="h3", mode="accuracy")
    assert (c.model, c.quant, c.te_quant, c.offload) == ("h3", "Q8_0", "Q6_K", "full-layer")


def test_minimax_choice_on_48gb_12gb() -> None:
    """#95 の計測端末（RTX 3060 12GB・RAM 48GB）。accuracy は full-layer で収まり、balance（RAM の 60%）では収まらない。"""
    m = machine(46.9, 12)
    c = a.choose(m, model="h3", mode="accuracy")
    assert (c.quant, c.te_quant, c.offload) == ("Q6_K", "IQ3_S", "full-layer")
    with pytest.raises(SystemExit, match="収まる組み合わせがありません"):
        a.choose(m, model="h3", mode="balance")


def test_minimax_full_layer_ram_covers_measured() -> None:
    """#95 の full-layer の RAM の実測（ロード時のピーク、GiB）を、見積もりが下回らない。"""
    m = a.get_model("h3")
    dit = {q[0]: q[2] for q in m.quants}
    te = {q[0]: q for q in m.te_quants}
    for d, t, gib in (("Q4_K_M", "Q4_K_M", 40.1), ("Q4_K_M", "IQ3_S", 36.1), ("IQ3_S", "IQ3_S", 34.7)):
        _, ram = a.estimate(dit[d], "full-layer", te[t], dit_quant=d, model_type="minimax")
        assert gib * a.GIB <= ram <= (gib + 3) * a.GIB, (d, t)


def test_minimax_choice_follows_env(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("ATELIER_MODEL_TYPE", "minimax")
    assert a.choose(machine(62.5, 16), mode="accuracy").model == "h3"


def test_minimax_does_not_fit_small_ram() -> None:
    with pytest.raises(SystemExit, match="収まる組み合わせがありません"):
        a.choose(machine(20, 8), model="h3", mode="accuracy")


def test_minimax_base_model_and_capabilities() -> None:
    t = a.MODEL_TYPES["minimax"]
    assert a.base_repo("h3") == ("MiniMaxAI/MiniMax-H3-Image", "5f90473023975e6271b0ed1dd84c4e88e4bbc6d3")
    # TE・VAE は GGUF のリポジトリから読むので、ベースモデルの重みは取らない
    ignore = a.base_ignore("h3")
    for pat in ("transformer/*.safetensors", "text_encoder/*.safetensors", "vae/*.safetensors"):
        assert pat in ignore
    assert t.describe is False
    # プラグインの対応（#91）と起動スクリプトの対応（#92）で、どちらも起動できる
    assert t.serve_note == ""
    assert a.MODEL_TYPES["qwen"].serve_note == ""
    assert (a.MODELS["h3"].steps, a.MODELS["h3"].cfg_scale) == (6, 1.0)


def test_qwen_base_model_unchanged() -> None:
    assert a.base_repo("turbo") == ("Qwen/Qwen-Image-2.1", None)
    assert a.base_ignore("turbo") == a.BASE_IGNORE_WEIGHTS
    assert a.base_ignore("uc") == a.BASE_IGNORE


# --- 案内にモデル種別を付ける（#144） -------------------------------------------


def test_minimax_hints_name_the_model_type() -> None:
    assert a.te_download_hint("IQ3_S", "h3").startswith("ATELIER_MODEL_TYPE=minimax QWEN_TE_QUANT=IQ3_S ")
    assert a.autoconfig_hint("h3", "accuracy") == "python3 scripts/autoconfig.py --model-type minimax --mode accuracy"
    assert a.autoconfig_hint("turbo", "balance") == "python3 scripts/autoconfig.py --mode balance"
    assert a.autoconfig_hint("uc", None) == "python3 scripts/autoconfig.py --model uc"
    reason = a.exclude_reason("IQ3_S", "h3")
    assert "ATELIER_MODEL_TYPE=minimax QWEN_QUANT=IQ3_S で指定できます" in reason
    assert "#89" in reason and "17.3 dB" in reason
    assert "doc/quant-gguf.md" in a.exclude_reason("IQ3_S", "turbo")


def test_minimax_no_fit_message_names_the_model_type() -> None:
    with pytest.raises(SystemExit) as e:
        a.choose(machine(48, 12), model="h3", mode="balance")
    assert "python3 scripts/autoconfig.py --model-type minimax --mode balance" in str(e.value)


def test_minimax_autoconfig_output(monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]) -> None:
    monkeypatch.setattr(a, "detect_or_exit", lambda: machine(503, 96))
    monkeypatch.setattr(a, "gpu_count", lambda: 1)
    monkeypatch.setattr(a, "gpu_processes", lambda *_: [])
    monkeypatch.setattr(sys, "argv", ["autoconfig.py", "--model-type", "minimax", "--mode", "accuracy"])
    a.main()
    out = capsys.readouterr().out
    excluded = [ln for ln in out.splitlines() if ln.startswith("△")]
    assert excluded and all("ATELIER_MODEL_TYPE=minimax QWEN_QUANT=" in ln for ln in excluded)
    assert "#95 で実測に合わせました" in out
    assert "#95 で実測して直します" not in out


def test_oom_hint_by_model_type() -> None:
    import io
    import urllib.error

    import imagegen

    def err() -> urllib.error.HTTPError:
        return urllib.error.HTTPError("http://x", 500, "x", {}, io.BytesIO(b"CUDA out of memory"))  # type: ignore[arg-type]

    assert "QWEN_PREFIX_KV" in imagegen.describe_error(err())
    minimax = imagegen.describe_error(err(), "minimax")
    assert "QWEN_PREFIX_KV" not in minimax and "CFG" not in minimax
    assert "ATELIER_MODEL_TYPE=minimax" in minimax


# --- TE の残層（#153） -----------------------------------------------------------


def test_minimax_tail_read_when_it_fits(monkeypatch: pytest.MonkeyPatch) -> None:
    pick = a.choose(machine(503, 96), model="h3", mode="balance")
    tail = a.te_tail(a.MODELS["h3"], pick.te_quant)
    assert tail is not None and pick.tail_file == tail[1] and pick.tail_bytes == tail[2]
    _, ram = a.estimate(_size("h3", pick.quant), pick.offload, a.te_quant_choice("h3", pick.te_quant),
                        dit_quant=pick.quant, model_type="minimax")
    assert pick.ram_bytes == ram + tail[2] + a.TAIL_RAM_EXTRA  # 残層の分を RAM の見積もりに足す
    assert a.text_generation(pick, a.MODELS["h3"])


def test_minimax_tail_skipped_when_over_budget() -> None:
    # 48 GB・12 GB の accuracy では、残層を足すと予算を超えるので読まない（画像の生成の組は変わらない）
    pick = a.choose(machine(46.9, 12), model="h3", mode="accuracy")
    assert (pick.quant, pick.te_quant, pick.offload) == ("Q6_K", "IQ3_S", "full-layer")
    assert pick.tail_file == "" and not a.text_generation(pick, a.MODELS["h3"])


def test_minimax_tail_disabled_by_env(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv(a.ENV_H3_TEXT, "0")
    pick = a.choose(machine(503, 96), model="h3", mode="balance")
    assert pick.tail_file == "" and not a.text_generation(pick, a.MODELS["h3"])


def test_qwen_has_no_tail() -> None:
    pick = a.choose(machine(64, 16), model="turbo", mode="balance")
    assert pick.tail_file == "" and a.text_generation(pick, a.MODELS["turbo"])


def test_every_h3_te_quant_has_a_tail() -> None:
    m = a.MODELS["h3"]
    assert [t[0] for t in m.te_tails] == [t[0] for t in m.te_quants]
    assert all(f.startswith("text_encoder_tail/") and f.endswith("-tail.gguf") for _, f, _ in m.te_tails)


def test_download_plan_counts_tail(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.setenv("HF_HUB_CACHE", str(tmp_path))
    pick = a.choose(machine(503, 96), model="h3", mode="balance")
    plan = a.download_plan(pick, a.MODELS["h3"])
    dit = _size("h3", pick.quant)
    te = a.te_quant_choice("h3", pick.te_quant)[2]
    shared = sum(s for _, s in a.MODELS["h3"].shared_files)
    assert plan["gguf_bytes"] == dit + te + pick.tail_bytes + shared


def test_minimax_tail_ram_covers_measured() -> None:
    """残層ありの RAM の見積もりが、RTX 3060 12GB・RAM 48GB の実測（ロード時のピーク）を下回らず、
    48GB の accuracy の予算での判定が実測（起動できたか）と合う（#153）。"""
    m = machine(46.9, 12)
    budget = a.budget(m, "accuracy").ram_bytes
    tail = a.te_tail(a.MODELS["h3"], "IQ3_S")
    for dit, te, measured_gib, started in (("Q4_K_M", "IQ3_S", 39.8, True), ("IQ3_S", "IQ3_S", 37.8, True),
                                           ("Q6_K", "IQ3_S", None, False), ("Q4_K_M", "Q4_K_M", None, False)):
        t = a.te_quant_choice("h3", te)
        _, ram = a.estimate(_size("h3", dit), "full-layer", t, dit_quant=dit, model_type="minimax")
        ram += a.tail_ram(a.te_tail(a.MODELS["h3"], te))
        if measured_gib is not None:
            assert ram >= measured_gib * GIB
        assert (ram <= budget) == started, (dit, te, ram / GIB)
    assert tail is not None


def test_minimax_none_ram_covers_measured() -> None:
    """none の RAM の見積もりが、RTX PRO 6000 96GB で測ったロード時のピークを下回らない（#95）。
    残層なしの最大は DiT BF16 × TE Q6_K の 9.45 GiB、残層ありの最大は DiT IQ2_XS × TE Q8_0 の 13.02 GiB（生成中）。"""
    for dit, te, measured_gib, tail in (("BF16", "Q6_K", 9.45, False), ("IQ4_XS", "Q8_0", 9.43, False),
                                        ("IQ2_S", "IQ2_S", 6.81, False), ("IQ2_XS", "Q8_0", 13.02, True)):
        t = a.te_quant_choice("h3", te)
        _, ram = a.estimate(_size("h3", dit), "none", t, dit_quant=dit, model_type="minimax")
        if tail:
            ram += a.tail_ram(a.te_tail(a.MODELS["h3"], te))
        assert ram >= measured_gib * GIB, (dit, te, ram / GIB)


def test_minimax_te_layer_ram_covers_measured() -> None:
    """te-layer の RAM の見積もりが、RTX PRO 6000 96GB で測ったロード時のピークを下回らない（#95）。
    TE Q8_0 の 2 組は、上限 48G では止まり、上限 80G で測った。"""
    for dit, te, measured_gib in (("IQ2_XS", "IQ2_XS", 22.86), ("IQ3_S", "IQ3_S", 31.44), ("Q4_K_M", "Q4_K_M", 37.21),
                                  ("Q6_K", "Q6_K", 45.77), ("Q8_0", "Q8_0", 51.3), ("BF16", "Q8_0", 68.8)):
        t = a.te_quant_choice("h3", te)
        _, ram = a.estimate(_size("h3", dit), "te-layer", t, dit_quant=dit, model_type="minimax")
        assert ram >= measured_gib * GIB, (dit, te, ram / GIB)


# --- minimax-video（MiniMax-H3。動画＋音声。#160） --------------------------------


def _h3v(d: str, t: str, offload: str = "full-layer") -> tuple[int, int]:
    m = a.get_model("h3v")
    te = next(x for x in m.te_quants if x[0] == t)
    return a.estimate(_size("h3v", d), offload, te, dit_quant=d, model_type="minimax-video")


def test_minimax_video_full_layer_covers_measured() -> None:
    """#158 の RTX 4090 Laptop（full-layer、864×480・107 フレーム）の実測を、見積もりが下回らない（上回りすぎない）。"""
    for q, ram_gib, vram_mib in (("IQ3_S", 41.0, 15_306), ("IQ2_XS", 33.7, 15_102)):
        vram, ram = _h3v(q, q)
        assert ram_gib * GIB <= ram <= (ram_gib + 3) * GIB, q
        assert vram_mib * a.MIB <= vram <= (vram_mib + 512) * a.MIB, q


def test_minimax_video_q4_q5_covers_measured() -> None:
    """#160 の DiT Q4_K_M × TE Q5_K_M は、ロード中の RAM（anon）が 53.0 GiB に達した（上限 59G で起動）。"""
    _, ram = _h3v("Q4_K_M", "Q5_K_M")
    assert 53.0 * GIB <= ram <= 57 * GIB


def test_minimax_video_q4_does_not_fit_48g() -> None:
    """DiT Q4_K_M × TE Q4_K_M は、メモリ上限 48G（MemoryHigh 47G）で起動しなかった（#158）。"""
    _, ram = _h3v("Q4_K_M", "Q4_K_M")
    assert ram > 47 * GIB


def test_minimax_video_choice_on_laptop() -> None:
    """RAM 64GB・VRAM 16GB は full-layer。balance（RAM の 60%）には、自動で選ぶ TE で収まる組が無い。"""
    m = machine(62.5, 16)
    c = a.choose(m, model="h3v", mode="accuracy")
    # accuracy は、収まる最良の組（DiT Q4_K_M × TE Q6_K）から DiT・TE とも 2 段下げる（#160）
    assert (c.model, c.quant, c.te_quant, c.offload) == ("h3v", "IQ3_S", "Q4_K_M", "full-layer")
    assert c.stepped_from == "DiT Q4_K_M × TE Q6_K・full-layer"
    with pytest.raises(SystemExit, match="収まる組み合わせがありません"):
        a.choose(m, model="h3v", mode="balance")
    # 量子化を固定すれば、#158 で動かした組を選べる
    c = a.choose(m, "IQ3_S", model="h3v", mode="accuracy", te_quant="IQ3_S")
    assert (c.quant, c.te_quant, c.offload) == ("IQ3_S", "IQ3_S", "full-layer")


def test_minimax_video_base_model() -> None:
    t = a.MODEL_TYPES["minimax-video"]
    assert a.get_model(model_type="minimax-video").key == "h3v"
    assert a.base_repo("h3v") == ("MiniMaxAI/MiniMax-H3", "0919fb684102ef115126612f3fbb84d1027e7317")
    assert (t.base_subdir, t.output, t.describe) == ("FL2VA", "video", False)
    assert "--trust-remote-code" in t.serve_args
    import fnmatch

    ignore = a.base_ignore("h3v")

    def kept(f: str) -> bool:
        return not any(fnmatch.fnmatch(f, p) for p in ignore)

    # FL2VA の設定類・同梱のコード・音声の VAE は取り、DiT・TE・動画の VAE の重み、Ref2VA、直下の重みは取らない
    for f in ("FL2VA/model_index.json", "FL2VA/video_vae/klvae.py", "FL2VA/video_vae/source/config.json",
              "FL2VA/audio_vae/model.safetensors", "FL2VA/text_encoder/config.json", "FL2VA/processor/tokenizer.json"):
        assert kept(f), f
    for f in ("FL2VA/transformer/model-00001-of-00013.safetensors", "FL2VA/text_encoder/model-00001-of-00014.safetensors",
              "FL2VA/video_vae/source/model.safetensors", "Ref2VA/model_index.json", "transformer/x.safetensors",
              "vae/source/model.safetensors", "audio_vae/model.safetensors"):
        assert not kept(f), f
    assert (a.MODELS["h3v"].steps, a.MODELS["h3v"].cfg_scale) == (20, 1.0)
    # TE と mmproj は画像版と同じファイル
    assert a.MODELS["h3v"].te_quants == a.MODELS["h3"].te_quants


def test_minimax_video_pipeline_dir(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    """FL2VA の形に並べ、動画の VAE の重みだけ GGUF のリポジトリにリンクする。名前は FL2VA（vLLM-Omni が名前で決める）。"""
    base = tmp_path / "base" / "FL2VA"
    for f in ("model_index.json", "transformer/config.json", "text_encoder/config.json", "audio_vae/model.safetensors",
              "video_vae/config.json", "video_vae/klvae.py", "video_vae/source/config.json"):
        (base / f).parent.mkdir(parents=True, exist_ok=True)
        (base / f).write_text("x")
    snap = tmp_path / "gguf"
    for f, _ in a.get_model("h3v").shared_files:
        (snap / f).parent.mkdir(parents=True, exist_ok=True)
        (snap / f).write_text("x")
    monkeypatch.setattr(a, "base_snapshot", lambda model=None: str(base))
    monkeypatch.setattr(a, "gguf_snapshot", lambda model=None: snap)
    monkeypatch.setattr(a, "local_gguf", lambda f, model=None: snap / f if (snap / f).is_file() else None)
    root = tmp_path / "pipelines"
    d = a.pipeline_dir("h3v", root=root)
    assert d == root / "h3v" / "FL2VA"
    assert (d / "transformer").resolve() == (base / "transformer").resolve()
    assert not (d / "video_vae").is_symlink()
    assert (d / "video_vae" / "klvae.py").resolve() == (base / "video_vae" / "klvae.py").resolve()
    assert (d / "video_vae" / "source" / "config.json").resolve() == (base / "video_vae" / "source" / "config.json").resolve()
    assert (d / "video_vae" / "source" / "model.safetensors").resolve() == (snap / a.VIDEO_VAE_FILE).resolve()
    # 同じ内容ならそのまま使う
    inode = d.stat().st_ino
    assert a.pipeline_dir("h3v", root=root).stat().st_ino == inode
    assert sorted(e.name for e in (root / "h3v").iterdir()) == ["FL2VA"]


def test_minimax_video_step_down_keeps_fixed_side() -> None:
    """QWEN_QUANT・QWEN_TE_QUANT で指定した側は下げない。画像のモデルと balance は下げない。"""
    m = machine(62.5, 16)
    c = a.choose(m, "Q4_K_M", model="h3v", mode="accuracy")
    assert (c.quant, c.te_quant) == ("Q4_K_M", "Q4_K_M")  # TE だけ Q6_K → Q4_K_M
    c = a.choose(m, model="h3v", mode="accuracy", te_quant="Q5_K_M")
    assert (c.quant, c.te_quant) == ("IQ3_S", "Q5_K_M")
    c = a.choose(m, "IQ3_S", model="h3v", mode="accuracy", te_quant="IQ3_S")
    assert (c.quant, c.te_quant, c.stepped_from) == ("IQ3_S", "IQ3_S", "")
    # 96GB の GPU・RAM 512GB でも 2 段下げる（BF16 × BF16・none → Q6_K × Q6_K）
    big = a.choose(machine(500, 96), model="h3v", mode="accuracy")
    assert big.stepped_from and big.offload == a.choose(machine(500, 96), model="h3v", mode="accuracy").offload
    # 画像のモデルは下げない
    assert a.choose(m, model="h3", mode="accuracy").stepped_from == ""
