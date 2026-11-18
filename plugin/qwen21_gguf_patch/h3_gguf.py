"""MiniMax-H3-Image の DiT と TE を、自作の GGUF（#89）から vLLM-Omni で読む（#91）。MiniMax-H3（動画＋音声、#158）も同じ処理で読む。

DiT（``MiniMaxH3DiTModel``）
  GGUF は stable-diffusion.cpp の形式（#89 の ``build_dit.py`` → ``sd -M convert``）で、上流の safetensors と次の点が違う。

  1. テンソル名の先頭に ``model.diffusion_model.`` が付く（ComfyUI 形式）。外して上流の名前にする
  2. ``attn.qkv_proj`` の行は sd.cpp の並び（q・k・v ごと: ``[3, heads, head_dim]``）。上流の ``load_weights`` は
     公式の並び（ヘッドごと: ``[heads, 3, head_dim]``）を受け取って並べ替えるので、読む前に公式の並びへ戻す。
     量子化済みの重みも行単位で並べ替えられる（行ごとに独立したブロックで量子化している）
  3. AdaLN は「厳密な表」。H3-Image は 6 ステップ専用（PDD）で、AdaLN の入力になる時刻は 6 つの ``1 - sigma`` と
     参照画像の 0.999 の 7 つだけ。各ブロックの ``adaln_proj.linear`` は、時刻ごとの出力を並べた ``[out, 8]`` の F32 の表、
     ``adaln_t_table``（``[1025, 8]``）は時刻の格子 → 担当する時刻の one-hot。時刻の埋め込み（``time_embedder.*``）は入れていない。
     上流の BF16 の AdaLN（1 ブロック 520 MB・計 26 GB）の代わりに、表（計 155 MB）から引く。
     時刻の埋め込みを「格子で補間した one-hot」に、AdaLN の射影を「表の列を取り出す」に置き換える。表の値は上流と同じ計算
     （F32 の時刻埋め込み → SiLU → BF16 の linear）の結果なので、取り出した値は上流の BF16 の出力と同じになる。
     7 つ以外の時刻（ステップ数やスケジュールを変えた要求）は、one-hot にならないのでエラーにする
  4. 出力ヘッド ``final_layer.video_out`` は、6 本の PDD ヘッドを ComfyUI 版の形（0 番 = ヘッド 0、k 番 = ヘッド k − ヘッド 0）で
     連結したもの。上流のパイプラインは、ベースモデルの ``pdd_fused_heads.safetensors`` を読んでヘッドを差し替えるので、
     GGUF からはヘッド 0 だけを ``video_out`` に入れる（読み込みの抜けを防ぐため。生成には使われない）

  q・k・v と gate・up は 1 本のテンソルのまま量子化してあるので、融合層の中で量子化の型は混ざらない（#8 の問題は起きない）。

TE（Qwen3-VL-32B の先頭 50 層）
  上流の H3 の TE（``MiniMaxH3Qwen3VLEncoder``）は HF の ``from_pretrained`` を使わない独自実装なので、#82 の差し替え方式
  （``te_gguf.py``）は使えない。環境変数 ``QWEN_TE_GGUF`` で llama.cpp 形式の GGUF が指定されたら、

  - 言語側の線形層を GGUF の量子化方式（``DiffusionGGUFConfig``）で作る（量子化済みの重みのまま持ち、dequant → GEMM で計算する）
  - パイプラインの重みの取得元から ``text_encoder/`` の safetensors（BF16・約 66 GB）を外し、GGUF から入れる。
    attn_q・attn_k・attn_v は ``qkv_proj`` の q・k・v のシャード、ffn_gate・ffn_up は ``gate_up_proj`` の 0・1 のシャードにする。
    q・k・v で型が混ざる層（attn_v だけ Q6_K など）は、シャードごとに計算して連結する（``__init__.py`` の問題 5 の修正が要る）
  - 埋め込み・norm は BF16 に戻して入れる
  - ビジョン部は mmproj（``mmproj-F16.gguf``）から BF16 に戻して入れる（#82 と同じ。ベースの safetensors は取らない）

  GGUF の TE は TP 1 だけ対応する。

説明文・翻訳（#153）のための残りの層（tail の GGUF）は、TE を GGUF で読むときに ``h3_describe.attach_tail`` で読む。

MiniMax-H3（動画＋音声、#158）
  DiT の構造は H3-Image と同じ（``MiniMaxH3DiTModel``）で、GGUF（``yasutoshi-lab/MiniMax-H3-GGUF``）も 1・2 は同じ。違いは次のとおり。

  - AdaLN は表にしていない（``adaln_t_table`` が無い）。``adaln_proj.linear`` は量子化した線形層（IQ4_NL・Q5_0 など）のままで、
    上流の線形層（GGUF の量子化方式で作る）にそのまま入れる。時刻の埋め込み（``time_embedder.*``）・音声の入出力も GGUF にある
  - 出力ヘッドは 1 本（PDD ではない）なので、そのまま入れる

  表があるかは、DiT の GGUF のテンソル名で決める。TE は H3-Image と同じファイル（SHA256 も同じ）なので、同じ処理で読む。

Qwen-Image-2.1 の経路には触れない（H3 のクラスと、H3 のパイプラインで ``QWEN_TE_GGUF`` が指定されたときだけ）。
"""

from __future__ import annotations

import functools
import logging
import re
import types

import numpy as np

logger = logging.getLogger(__name__)

_COMFY_PREFIX = "model.diffusion_model."
# GGUF の AdaLN の表（#89 の build_dit.py の GRID・K）
ADALN_TABLE_NAME = "adaln_t_table"
ADALN_TABLE_GRID = 1025
ADALN_TABLE_K = 8
# one-hot と見なす許容誤差（補間の端数で 1 からずれる分）
_ONE_HOT_TOL = 1e-6

# llama.cpp（gguf-py の qwen3vl）の言語側のテンソル名 → HF の Qwen3-VL の名前（``model.language_model.`` 以下）
_TE_BLOCK_NAMES = {
    "attn_q": "self_attn.q_proj",
    "attn_k": "self_attn.k_proj",
    "attn_v": "self_attn.v_proj",
    "attn_output": "self_attn.o_proj",
    "attn_q_norm": "self_attn.q_norm",
    "attn_k_norm": "self_attn.k_norm",
    "attn_norm": "input_layernorm",
    "ffn_norm": "post_attention_layernorm",
    "ffn_gate": "mlp.gate_proj",
    "ffn_up": "mlp.up_proj",
    "ffn_down": "mlp.down_proj",
}
_TE_OTHER_NAMES = {"token_embd": "embed_tokens", "output_norm": "norm"}


def is_gguf_quant_config(quant_config) -> bool:
    return quant_config is not None and getattr(quant_config, "get_name", lambda: None)() == "gguf"


@functools.lru_cache(maxsize=8)
def gguf_has_adaln_table(path: str) -> bool:
    """DiT の GGUF に AdaLN の表（H3-Image の形式、#89）があるか。MiniMax-H3（動画）の GGUF には無い。"""
    import gguf

    return any(t.name.removeprefix(_COMFY_PREFIX) == ADALN_TABLE_NAME for t in gguf.GGUFReader(path).tensors)


def _uses_adaln_table(quant_config) -> bool:
    """DiT を GGUF から読み、その GGUF が AdaLN の表を持つときだけ True（H3-Image）。"""
    if not is_gguf_quant_config(quant_config):
        return False
    path = getattr(quant_config, "gguf_model", None)
    return bool(path) and gguf_has_adaln_table(str(path))


def qkv_rows_to_grouped(t, num_heads: int, head_dim: int):
    """sd.cpp の qkv の行の並び ``[3, heads, head_dim]`` を、公式の ``[heads, 3, head_dim]`` に戻す（2 次元目以降はそのまま）。"""
    rest = tuple(t.shape[1:])
    if t.shape[0] != 3 * num_heads * head_dim:
        raise ValueError(f"qkv の行数が合わない: {tuple(t.shape)}（heads={num_heads}, head_dim={head_dim}）")
    return t.reshape(3, num_heads, head_dim, *rest).transpose(0, 1).reshape(-1, *rest).contiguous()


def te_hf_name(gguf_name: str) -> str | None:
    """TE の GGUF のテンソル名 → HF の Qwen3-VL の名前。使わないもの（``output`` = lm_head）は None。"""
    base, _, suffix = gguf_name.rpartition(".")
    if m := re.fullmatch(r"blk\.(\d+)\.(\w+)", base):
        hf = _TE_BLOCK_NAMES.get(m.group(2))
        return f"model.language_model.layers.{m.group(1)}.{hf}.{suffix}" if hf else None
    hf = _TE_OTHER_NAMES.get(base)
    return f"model.language_model.{hf}.{suffix}" if hf else None


# ---------------------------------------------------------------------------
# DiT


def _adapter_class():
    import gguf
    from vllm_gguf_plugin.weights_adapter.diffusion import base

    class MiniMaxH3ImageDiffusionGGUFAdapter(base.DiffusionGGUFAdapter):
        """MiniMax-H3-Image・MiniMax-H3 の DiT の GGUF（sd.cpp 形式、#89・#158）を、上流の ``MiniMaxH3DiTModel.load_weights`` の
        名前と並びにする。"""

        @staticmethod
        def is_compatible(model_class_name: str | None, model_type: str | None) -> bool:
            return bool(model_class_name and model_class_name.startswith("MiniMaxH3"))

        def _shapes(self) -> dict[str, tuple[int, ...]]:
            # GGUF の論理上の形（ggml の並び: 0 番目が入力側）。GGUFReader の data の形は、BF16 だとバイト列（uint8）の形に
            # なり、1 次元のテンソルでも要素数の 2 倍になるので使わない
            return {t.name.removeprefix(_COMFY_PREFIX): tuple(int(x) for x in t.shape)
                    for t in gguf.GGUFReader(self.gguf_file).tensors}

        def weights_iterator(self):
            shapes = self._shapes()
            # 表が無ければ MiniMax-H3（動画）の GGUF。AdaLN・時刻の埋め込み・出力ヘッドはそのまま入れる（#158）
            table = ADALN_TABLE_NAME in shapes
            head_dim = shapes["blocks.0.attn.q_norm.weight"][0]
            # 公式の video_out の出力数（latents × パッチ）は video_patch_proj の入力数と同じ
            patch_dim = shapes["video_patch_proj.weight"][0]
            for name, tensor in base.gguf_quant_weights_iterator(self.gguf_file):
                name = name.removeprefix(_COMFY_PREFIX)
                if name == ADALN_TABLE_NAME:
                    yield f"time_embedder.{ADALN_TABLE_NAME}", tensor
                elif table and name in ("final_layer.video_out.weight", "final_layer.video_out.bias"):
                    if tensor.shape[0] % patch_dim:
                        raise ValueError(f"{name} の形が想定と違う: {tuple(tensor.shape)}（ヘッド 1 本 {patch_dim} 行）")
                    yield name, tensor[:patch_dim].contiguous()
                elif name.endswith((".attn.qkv_proj.weight", ".attn.qkv_proj.qweight")):
                    num_heads = tensor.shape[0] // (3 * head_dim)
                    yield name, qkv_rows_to_grouped(tensor, num_heads, head_dim)
                else:
                    yield name, tensor

        def unquantized_weight_names(self):
            for name in super().unquantized_weight_names():
                yield name.removeprefix(_COMFY_PREFIX)

    return MiniMaxH3ImageDiffusionGGUFAdapter


def _register_adapter() -> None:
    from vllm_gguf_plugin.weights_adapter import diffusion

    if any(getattr(c, "_h3_gguf_adapter", False) for c in diffusion._ADAPTER_CLASSES):
        return
    cls = _adapter_class()
    cls._h3_gguf_adapter = True
    diffusion._ADAPTER_CLASSES.insert(0, cls)


def _table_modules():
    import torch
    from torch import nn

    class AdalnTimeTable(nn.Module):
        """時刻 → 格子で補間した one-hot（``[M, K]`` F32）。上流の ``MiniMaxH3TimeEmbedder`` の代わり。"""

        def __init__(self) -> None:
            super().__init__()
            self.register_buffer(ADALN_TABLE_NAME, torch.zeros(ADALN_TABLE_GRID, ADALN_TABLE_K, dtype=torch.float32))

        def forward(self, t: torch.Tensor) -> torch.Tensor:
            table = getattr(self, ADALN_TABLE_NAME)
            grid = table.shape[0]
            pos = t.to(torch.float32).clamp(0.0, 1.0) * (grid - 1)
            lo = pos.floor().to(torch.long).clamp(max=grid - 1)
            hi = (lo + 1).clamp(max=grid - 1)
            frac = (pos - lo.to(torch.float32)).unsqueeze(-1)
            w = table[lo] * (1.0 - frac) + table[hi] * frac
            peak = w.max(dim=-1).values
            if bool(((peak - 1.0).abs() > _ONE_HOT_TOL).any()):
                bad = [round(float(x), 6) for x, p in zip(t.reshape(-1), peak) if abs(float(p) - 1.0) > _ONE_HOT_TOL]
                raise ValueError(
                    f"MiniMax-H3-Image の GGUF の AdaLN の表に無い時刻: {bad}。表は 6 ステップの PDD のスケジュール"
                    "（pdd_config.json の sigma）と参照画像の 0.999 だけを持つ。ステップ数やスケジュールは変えられない"
                )
            return w

    class AdalnTable(nn.Module):
        """時刻ごとの AdaLN の出力の表（``weight`` は ``[out, K]`` F32、``bias`` は 0）。one-hot の列を取り出す。"""

        def __init__(self, out_features: int) -> None:
            super().__init__()
            self.out_features = out_features
            self.weight = nn.Parameter(torch.zeros(out_features, ADALN_TABLE_K, dtype=torch.float32), requires_grad=False)
            self.bias = nn.Parameter(torch.zeros(out_features, dtype=torch.float32), requires_grad=False)

        def lookup(self, one_hot: torch.Tensor) -> torch.Tensor:
            # 行列積にすると TF32 などで値が丸まるので、列を取り出す（表の値は上流の BF16 の出力そのもの）
            idx = one_hot.argmax(dim=-1)
            # 上流は結果を view で分けるので、連続した [M, out] にする
            return (self.weight.index_select(1, idx).t().contiguous() + self.bias).to(torch.bfloat16)

        def extra_repr(self) -> str:
            return f"out_features={self.out_features}, k={ADALN_TABLE_K}"

    return AdalnTimeTable, AdalnTable


def _patch_dit() -> None:
    """DiT の AdaLN を表引きに置き換え、時刻の埋め込みを格子の one-hot にする（GGUF のときだけ）。"""
    from vllm_omni.diffusion.models.minimax_h3 import minimax_h3_blocks as blocks
    from vllm_omni.diffusion.models.minimax_h3 import minimax_h3_transformer as tf

    proj_cls = blocks.MiniMaxH3AdalnProj
    if getattr(proj_cls, "_h3_gguf_patched", False):
        return
    AdalnTimeTable, AdalnTable = _table_modules()
    import torch
    from torch import nn

    orig_proj_init = proj_cls.__init__
    orig_project = proj_cls._project

    @functools.wraps(orig_proj_init)
    def proj_init(self, arch, out_features, quant_config, *, expand_ratio, modality_num, prefix, adaln_cache=None):
        if not _uses_adaln_table(quant_config):
            return orig_proj_init(self, arch, out_features, quant_config, expand_ratio=expand_ratio,
                                  modality_num=modality_num, prefix=prefix, adaln_cache=adaln_cache)
        # 上流の __init__ は BF16 の linear（[out, time_embed_dim]）を作るので呼ばない。forward が使う属性だけ用意する
        nn.Module.__init__(self)
        if out_features != expand_ratio * arch.hidden_size * modality_num:
            raise ValueError(
                f"adaln out_features mismatch: {out_features} != {expand_ratio}*{arch.hidden_size}*{modality_num}"
            )
        self._adaln_cache = None  # 表から引くので、上流の射影のキャッシュは使わない
        self._offload_weights = False
        self._weight_stager = None
        self._host_signature = None
        self._cache_name = prefix + ".linear"
        self.expand_ratio = expand_ratio
        self.modality_num = modality_num
        self.hidden_size = arch.hidden_size
        self.linear = AdalnTable(out_features)

    @functools.wraps(orig_project)
    def _project(self, t_emb):
        if isinstance(self.linear, AdalnTable):
            return self.linear.lookup(t_emb)
        return orig_project(self, t_emb)

    proj_cls.__init__ = proj_init
    proj_cls._project = _project

    dit_cls = tf.MiniMaxH3DiTModel
    orig_dit_init = dit_cls.__init__
    orig_load = dit_cls.load_weights
    orig_post_load = dit_cls.post_load_weights

    @functools.wraps(orig_dit_init)
    def dit_init(self, od_config, quant_config=None, **kwargs):
        orig_dit_init(self, od_config, quant_config, **kwargs)
        self._h3_gguf_table = _uses_adaln_table(quant_config)
        if self._h3_gguf_table:
            self.time_embedder = AdalnTimeTable()
            logger.info("qwen21_gguf_patch: MiniMax-H3 DiT from GGUF; AdaLN reads the per-timestep table")

    @functools.wraps(orig_load)
    def load_weights(self, weights):
        loaded = orig_load(self, weights)
        if getattr(self, "_h3_gguf_table", False):
            name = f"time_embedder.{ADALN_TABLE_NAME}"
            if name not in loaded:
                raise ValueError(f"MiniMax-H3 の GGUF に AdaLN の表（{ADALN_TABLE_NAME}）が無かった")
            table = getattr(self.time_embedder, ADALN_TABLE_NAME)
            if not (bool(((table == 0) | (table == 1)).all()) and bool((table.sum(dim=1) == 1).all())):
                raise ValueError(f"{ADALN_TABLE_NAME} の各行が one-hot ではない")
        return loaded

    @functools.wraps(orig_post_load)
    def post_load_weights(self):
        orig_post_load(self)
        if getattr(self, "_h3_gguf_table", False):
            for name, param in self.named_parameters():
                if name.endswith(".adaln_proj.linear.weight") and param.dtype != torch.float32:
                    raise ValueError(f"{name} must stay fp32 after load, got {param.dtype}.")

    dit_cls.__init__ = dit_init
    dit_cls.load_weights = load_weights
    dit_cls.post_load_weights = post_load_weights
    proj_cls._h3_gguf_patched = True


# ---------------------------------------------------------------------------
# TE


def _te_is_quantized(path: str) -> bool:
    """TE の GGUF の言語側の線形層が量子化されているか（BF16 の GGUF なら False）。"""
    import gguf

    unquantized = {"F32", "F16", "BF16"}
    linear = [t for t in gguf.GGUFReader(path).tensors
              if (hf := te_hf_name(t.name)) and hf.endswith("_proj.weight") and "_norm" not in hf]
    kinds = {t.tensor_type.name in unquantized for t in linear}
    if len(kinds) != 1:
        raise ValueError(f"QWEN_TE_GGUF: 量子化した線形層と BF16 の線形層が混ざった GGUF は未対応: {path}")
    return not kinds.pop()


def _gguf_to_bf16(t):
    import gguf
    import torch

    qtype = gguf.GGMLQuantizationType(t.tensor_type)
    arr = np.array(t.data)
    if qtype == gguf.GGMLQuantizationType.BF16:
        return torch.from_numpy(arr.view(np.int16).copy()).view(torch.bfloat16)
    if qtype in (gguf.GGMLQuantizationType.F32, gguf.GGMLQuantizationType.F16):
        return torch.from_numpy(arr.astype(np.float32)).to(torch.bfloat16)
    return torch.from_numpy(gguf.quants.dequantize(arr, qtype)).to(torch.bfloat16)


def load_text_encoder(encoder, path: str) -> set[str]:
    """``MiniMaxH3Qwen3VLEncoder`` に、TE の GGUF（言語側）と mmproj（ビジョン部）から重みを入れる。入れた名前を返す。"""
    import gguf
    import torch

    from . import te_gguf

    reader = gguf.GGUFReader(path)
    arch = reader.fields["general.architecture"].contents()
    if arch != "qwen3vl":
        raise ValueError(f"QWEN_TE_GGUF: qwen3vl の GGUF ではない（general.architecture={arch}）: {path}")
    params = dict(encoder.named_parameters())
    loaded: set[str] = set()
    n_quant = 0
    for t in reader.tensors:
        hf = te_hf_name(t.name)
        mapped = encoder._map_weight_name(hf) if hf else None
        if mapped is None:
            continue  # lm_head・最後の norm・50 層目以降（上流も読まない）
        name, shard = mapped
        module_name = name.removesuffix(".weight")
        qtype = gguf.GGMLQuantizationType(t.tensor_type)
        if f"{module_name}.qweight" in params:
            if qtype.name in ("F32", "F16", "BF16"):
                raise ValueError(f"QWEN_TE_GGUF: 量子化した線形層の GGUF に、量子化していない線形層がある: {t.name}")
            for suffix, value in (("qweight_type", torch.tensor(int(qtype))),
                                  ("qweight", torch.from_numpy(np.array(t.data, dtype=np.uint8)))):
                params[f"{module_name}.{suffix}"]._store(value, shard)
                loaded.add(f"{module_name}.{suffix}")
            n_quant += 1
            continue
        param = params.get(name)
        if param is None:
            raise ValueError(f"QWEN_TE_GGUF: 対応する TE のパラメータが無い: {t.name} → {name}")
        value = _gguf_to_bf16(t)
        loader = getattr(param, "weight_loader", None)
        if loader is not None:
            loader(param, value, shard)
        else:
            if tuple(value.shape) != tuple(param.shape):
                raise ValueError(f"QWEN_TE_GGUF: 形が合わない {name}: {tuple(value.shape)} vs {tuple(param.shape)}")
            param.data.copy_(value)
        loaded.add(name)

    mmproj = te_gguf.mmproj_path(path)
    if mmproj is None:
        raise ValueError(
            f"MiniMax-H3-Image の TE を GGUF で読むときは、ビジョン部の {te_gguf.MMPROJ_NAME} が要る"
            f"（TE の GGUF と同じディレクトリに置くか、{te_gguf.ENV_TE_MMPROJ} で指定する）"
        )
    shapes = {f"model.visual.{n}": tuple(p.shape) for n, p in encoder.vision.named_parameters()}
    config = types.SimpleNamespace(vision_config=encoder.vision.config)
    n_visual = 0
    for hf, value in te_gguf.visual_tensors_from_mmproj(mmproj, config, shapes):
        name = "vision." + hf.removeprefix("model.visual.")
        params[name].data.copy_(value)
        loaded.add(name)
        n_visual += 1
    missing = sorted(set(params) - loaded)
    if missing:
        raise ValueError(f"QWEN_TE_GGUF: 重みが入らなかった TE のパラメータがある（{len(missing)} 個、例: {missing[:3]}）")
    logger.info("qwen21_gguf_patch: MiniMax-H3 text encoder from GGUF %s (quantized linear tensors %d, visual %d from %s)",
                path, n_quant, n_visual, mmproj)
    return loaded


def _patch_pipeline(mod, cls_name: str) -> None:
    """``QWEN_TE_GGUF`` が指定されていれば、TE を GGUF の量子化方式で作り、GGUF から読む（H3-Image・H3 の両方のパイプライン）。"""
    from .te_gguf import te_gguf_path

    cls = getattr(mod, cls_name)
    if cls.__dict__.get("_h3_gguf_patched", False):
        return
    orig_init = cls.__init__
    orig_load = cls.load_weights

    @functools.wraps(orig_init)
    def __init__(self, *, od_config, prefix: str = "", **kwargs):
        path = te_gguf_path()
        self._h3_te_gguf = None
        if path is None:
            return orig_init(self, od_config=od_config, prefix=prefix, **kwargs)
        from vllm_gguf_plugin.quantization.diffusion_config import DiffusionGGUFConfig

        quant_config = DiffusionGGUFConfig(gguf_model=path) if _te_is_quantized(path) else None
        real = mod.MiniMaxH3Qwen3VLEncoder

        def encoder(*args, **kw):
            # H3（動画）のパイプラインは quant_config を自分で渡す（DiT の設定から引いたもの）ので、上書きして TE の GGUF の設定にする
            kw["quant_config"] = quant_config
            return real(*args, **kw)

        mod.MiniMaxH3Qwen3VLEncoder = encoder
        try:
            orig_init(self, od_config=od_config, prefix=prefix, **kwargs)
        finally:
            mod.MiniMaxH3Qwen3VLEncoder = real
        if self.text_encoder_tp_size != 1:
            raise ValueError("MiniMax-H3 の TE を GGUF で読むときは text_encoder_tp_size=1 だけ対応する")
        # TE の重みは GGUF から入れるので、ベースモデルの text_encoder/*.safetensors は読まない
        self.weights_sources = [s for s in self.weights_sources if s.prefix != "text_encoder."]
        self._h3_te_gguf = path
        logger.info("qwen21_gguf_patch: MiniMax-H3 text encoder will load from GGUF %s (%s)", path,
                    "quantized" if quant_config is not None else "BF16")

    @functools.wraps(orig_load)
    def load_weights(self, weights):
        loaded: set[str] = set()
        path = getattr(self, "_h3_te_gguf", None)
        if path and self.text_encoder.is_loaded:
            loaded |= {f"text_encoder.{n}" for n in load_text_encoder(self.text_encoder, path)}
            # 説明文・翻訳に使う残りの層（tail の GGUF）があれば読む（#153。画像・動画の生成には使わない）
            from . import h3_describe

            tail = h3_describe.te_tail_path(path)
            if tail:
                h3_describe.attach_tail(self.text_encoder, path, tail)
            else:
                logger.info("qwen21_gguf_patch: MiniMax-H3 text encoder tail not found; captions/translation disabled")
        return loaded | orig_load(self, weights)

    cls.__init__ = __init__
    cls.load_weights = load_weights
    cls._h3_gguf_patched = True


def _patch_hf_filter() -> None:
    """DiT を GGUF、TE を BF16（ベースモデルの safetensors）で読むとき、TE の重みが捨てられないようにする。

    vllm-gguf-plugin は、GGUF 以外の取得元の重みを「モデルのパラメータ名にあるもの」だけに絞って渡す。上流の H3 の TE は
    HF の名前（``model.language_model.*``・``model.visual.*``）を受け取って自分で ``text_model.*``・``vision.*`` に読み替えるので、
    全部が捨てられ、起動時に「読み込まれていない重み」で止まる。モデルに H3 の TE（``text_encoder.text_model.*``）があるときだけ、
    ``text_encoder.`` の重みを絞らずに渡す（読み替えと過不足の確認は上流の ``load_weights`` が行う）。
    """
    from vllm_gguf_plugin.weights_adapter.diffusion import loader

    orig = loader._hf_weights_for_loadable_names
    if getattr(orig, "_h3_gguf_patched", False):
        return

    @functools.wraps(orig)
    def _hf_weights_for_loadable_names(weights, loadable_names):
        if not any(n.startswith(_H3_TE_PARAM_PREFIX) for n in loadable_names):
            yield from orig(weights, loadable_names)
            return
        for name, tensor in weights:
            if name in loadable_names or name.startswith("text_encoder."):
                yield name, tensor

    _hf_weights_for_loadable_names._h3_gguf_patched = True
    loader._hf_weights_for_loadable_names = _hf_weights_for_loadable_names


# 上流の H3 の TE（MiniMaxH3Qwen3VLEncoder）の言語側のパラメータ名の接頭辞（パイプラインから見た名前）
_H3_TE_PARAM_PREFIX = "text_encoder.text_model."


def register() -> None:
    """H3-Image のパッチを当てる（冪等）。vLLM-Omni に H3-Image が無い版では何もしない。"""
    try:
        from vllm_omni.diffusion.models.minimax_h3 import pipeline_minimax_h3_image  # noqa: F401
    except ImportError:
        return
    from vllm_omni.diffusion.models.minimax_h3 import pipeline_minimax_h3, pipeline_minimax_h3_image

    _register_adapter()
    _patch_hf_filter()
    _patch_dit()
    _patch_pipeline(pipeline_minimax_h3_image, "MiniMaxH3ImagePipeline")
    _patch_pipeline(pipeline_minimax_h3, "MiniMaxH3Pipeline")
