"""MiniMax-H3-Image の TE で、画像の説明文・プロンプトの翻訳を作る（#153）。

H3-Image の TE は Qwen3-VL-32B-Instruct そのもの（上流の ``text_encoder/`` は 64 層と ``lm_head`` を持つ）だが、
画像の生成には 50 層目の出力しか使わない。上流の vLLM-Omni の ``MiniMaxH3Qwen3VLEncoder`` は 50 層だけを作り、
#89 の TE の GGUF（``text_encoder/TE-*.gguf``）も 50 層に切ってある。そのため、文章を生成するには残りの層が要る。

- 残りの層 50〜63 は、量子化ごとの tail の GGUF（``text_encoder_tail/TE-*-tail.gguf``、#153）から読む。
  本体の GGUF と同じ量子化のものを組にする（tail のメタデータの ``atelier.te_tail.*`` で確かめる）
- 最後の norm（``output_norm``）と ``lm_head``（``output``）は、本体の GGUF に入っている（50 層に切ったときも残した）
- 残りの層・norm・lm_head は ``H3TextTail`` にまとめ、エンコーダーのモジュールとしては登録しない
  （``__dict__`` に置く）。画像生成のオフロード・重みの読み込みの確認・デバイスの移動の対象にならないので、
  画像生成の動作とメモリの配置は変わらない。CPU に置き、文章を作る間だけ GPU に載せる（空き VRAM に入る層だけ）
- 上流の TE は KV キャッシュを持たないので、``_KV`` が有効な間だけ、注意機構の forward を KV キャッシュ付きに
  差し替える。層そのもの（``layer(...)``）を呼ぶので、層単位オフロードのフックはいつもどおり働く

文章の生成（説明文・翻訳）の入口は ``describe.generate_text``。H3-Image のパイプラインのときにここへ回す。

Text generation (captions, translation) with the MiniMax-H3-Image text encoder plus the remaining layers 50-63.
"""

from __future__ import annotations

import contextlib
import functools
import logging
import os
import time
from typing import Any

logger = logging.getLogger(__name__)

ENV_TE_TAIL = "QWEN_TE_TAIL_GGUF"
TAIL_DIR = "text_encoder_tail"
TAIL_NS = "atelier.te_tail"
# 層を GPU に置いたままにするときに残す VRAM（GiB）。プロンプト（画像のトークンを含む）の作業領域・KV キャッシュ・
# 量子化した重みを BF16 に戻す一時領域の分。12 GB の GPU で、画像 1 枚（約 1,000 トークン）の説明文が収まる値にした（#153）
H3_MARGIN_GIB = float(os.environ.get("QWEN21_H3_TEXT_MARGIN_GIB", "3.0"))
# lm_head（語彙 151,936 行）を計算するときに、一度に BF16 に戻す行数。丸ごと戻すと 1.5 GB を超える
LM_HEAD_CHUNK_ROWS = 16384
# 文章の終わりを表すトークン（Qwen3-VL-Instruct の <|im_end|> と <|endoftext|>）
_STOP_TOKENS = ("<|im_end|>", "<|endoftext|>")


class TailUnavailable(RuntimeError):
    """残りの層（tail の GGUF）が無いので、文章を生成できない。"""


# ---------------------------------------------------------------------------
# tail の GGUF の場所と組み合わせの確認


def te_tail_path(te_path: str | None) -> str | None:
    """本体の TE の GGUF に対応する tail の GGUF のパス（無ければ None）。

    環境変数 ``QWEN_TE_TAIL_GGUF`` があればそれ（空なら tail を使わない）。無ければ、本体の GGUF のスナップショットの
    ``text_encoder_tail/<本体の名前>-tail.gguf``（HF キャッシュの同じリビジョン）を探す。
    """
    env = os.environ.get(ENV_TE_TAIL)
    if env is not None:
        return env.strip() or None
    if not te_path:
        return None
    stem = os.path.splitext(os.path.basename(te_path))[0]
    cand = os.path.join(os.path.dirname(os.path.dirname(te_path)), TAIL_DIR, f"{stem}-tail.gguf")
    return cand if os.path.isfile(cand) else None


def tail_info(path: str) -> dict[str, Any]:
    """tail の GGUF のメタデータ（最初の層・全体の層数・本体のファイル名と SHA256）。"""
    import gguf

    r = gguf.GGUFReader(path)
    try:
        return {
            "first_block": int(r.fields[f"{TAIL_NS}.first_block"].contents()),
            "block_count": int(r.fields[f"{TAIL_NS}.block_count"].contents()),
            "base_file": str(r.fields[f"{TAIL_NS}.base_file"].contents()),
            "base_sha256": str(r.fields[f"{TAIL_NS}.base_sha256"].contents()),
        }
    except KeyError as e:
        raise ValueError(f"{ENV_TE_TAIL}: TE の tail の GGUF ではない（{TAIL_NS}.* が無い）: {path}") from e


def check_pair(base_path: str, tail_path: str, first_block: int) -> dict[str, Any]:
    """本体と tail が組になるかを、ファイル名と層の番号で確かめる（SHA256 は大きいので計算しない）。"""
    info = tail_info(tail_path)
    if info["first_block"] != first_block:
        raise ValueError(f"{ENV_TE_TAIL}: tail の最初の層（{info['first_block']}）が本体の層数（{first_block}）と合わない")
    base_name = os.path.basename(os.path.realpath(base_path))
    # HF キャッシュの実体は blob（名前がハッシュ）なので、シンボリックリンクの名前でも比べる
    names = {base_name, os.path.basename(base_path)}
    if info["base_file"] not in names:
        raise ValueError(f"{ENV_TE_TAIL}: tail の本体（{info['base_file']}）と、使っている本体（{os.path.basename(base_path)}）が違う")
    return info


# ---------------------------------------------------------------------------
# 残りの層・norm・lm_head


def build_tail(encoder, info: dict[str, Any]):
    """``H3TextTail``（残りの層・最後の norm・lm_head）を CPU に作る。重みは ``load_tail`` で入れる。"""
    import torch
    from torch import nn

    from vllm_omni.diffusion.models.minimax_h3 import encoder as enc_mod

    config = encoder.text_model.config
    group = encoder.encoder_group
    quant_config = encoder.quant_config
    dtype = torch.bfloat16
    first, total = info["first_block"], info["block_count"]

    class H3TextTail(nn.Module):
        def __init__(self) -> None:
            super().__init__()
            self.first_block = first
            self.layers = nn.ModuleList([
                enc_mod.MiniMaxH3Qwen3VLTextDecoderLayer(group, config, dtype, quant_config=quant_config,
                                                         prefix=f"text_encoder.tail.layers.{i}")
                for i in range(first, total)
            ])
            self.norm = enc_mod.MiniMaxH3Qwen3VLRMSNorm(config.hidden_size, eps=config.rms_norm_eps, dtype=dtype)
            self.lm_head = enc_mod.MiniMaxH3Qwen3VLRowParallelLinear(
                group, input_size=config.hidden_size, output_size=config.vocab_size, dtype=dtype,
                input_is_parallel=True, quant_config=quant_config, prefix="text_encoder.tail.lm_head",
            )

    with torch.device("cpu"):
        return H3TextTail()


def _tail_names(gguf_name: str, first: int) -> tuple[str, Any] | None:
    """tail・本体の GGUF のテンソル名 → ``H3TextTail`` のパラメータ名とシャード。対象外は None。"""
    import re

    from .h3_gguf import _TE_BLOCK_NAMES

    base, _, suffix = gguf_name.rpartition(".")
    if base == "output":
        return f"lm_head.{suffix}", None
    if base == "output_norm":
        return f"norm.{suffix}", None
    m = re.fullmatch(r"blk\.(\d+)\.(\w+)", base)
    if not m or int(m.group(1)) < first:
        return None
    i, kind = int(m.group(1)) - first, m.group(2)
    hf = _TE_BLOCK_NAMES.get(kind)
    if hf is None:
        return None
    fused = {"self_attn.q_proj": ("self_attn.qkv_proj", "q"), "self_attn.k_proj": ("self_attn.qkv_proj", "k"),
             "self_attn.v_proj": ("self_attn.qkv_proj", "v"), "mlp.gate_proj": ("mlp.gate_up_proj", 0),
             "mlp.up_proj": ("mlp.gate_up_proj", 1)}
    if hf in fused:
        mod, shard = fused[hf]
        return f"layers.{i}.{mod}.{suffix}", shard
    return f"layers.{i}.{hf}.{suffix}", None


def load_tail(tail, tail_path: str, base_path: str) -> int:
    """``H3TextTail`` に、tail の GGUF（層）と本体の GGUF（``output``・``output_norm``）から重みを入れる。入れた数を返す。"""
    import gguf
    import numpy as np
    import torch

    from .h3_gguf import _gguf_to_bf16

    params = dict(tail.named_parameters())
    loaded: set[str] = set()
    sources = [(tail_path, lambda n: n.startswith("blk.")), (base_path, lambda n: n.startswith("output"))]
    for path, want in sources:
        for t in gguf.GGUFReader(path).tensors:
            if not want(t.name):
                continue
            mapped = _tail_names(t.name, tail.first_block)
            if mapped is None:
                continue
            name, shard = mapped
            module_name = name.removesuffix(".weight")
            qtype = gguf.GGMLQuantizationType(t.tensor_type)
            if f"{module_name}.qweight" in params:
                if qtype.name in ("F32", "F16", "BF16"):
                    # lm_head（output）は、量子化した GGUF でも Q6_K などなので、ここには来ない想定
                    raise ValueError(f"{ENV_TE_TAIL}: 量子化した線形層に量子化していない重みがある: {t.name}")
                for suffix, value in (("qweight_type", torch.tensor(int(qtype))),
                                      ("qweight", torch.from_numpy(np.array(t.data, dtype=np.uint8)))):
                    params[f"{module_name}.{suffix}"]._store(value, shard)
                    loaded.add(f"{module_name}.{suffix}")
                continue
            param = params.get(name)
            if param is None:
                raise ValueError(f"{ENV_TE_TAIL}: 対応するパラメータが無い: {t.name} → {name}")
            value = _gguf_to_bf16(t)
            loader = getattr(param, "weight_loader", None)
            if loader is not None:
                loader(param, value, shard)
            else:
                param.data.copy_(value)
            loaded.add(name)
    missing = sorted(set(params) - loaded)
    if missing:
        raise ValueError(f"{ENV_TE_TAIL}: 重みが入らなかったパラメータがある（{len(missing)} 個、例: {missing[:3]}）")
    return len(loaded)


def attach_tail(encoder, base_path: str, tail_path: str) -> None:
    """エンコーダーに ``H3TextTail`` を作って重みを入れる（モジュールとしては登録しない）。"""
    first = len(encoder.text_model.layers)
    info = check_pair(base_path, tail_path, first)
    tail = build_tail(encoder, info)
    n = load_tail(tail, tail_path, base_path)
    # 量子化方式の後処理（GGUF は、_store で溜めたシャードをここでパラメータにする）。モデルに登録していないので、
    # vLLM の読み込みの最後の後処理が届かない。同じことをここで行う
    for module in tail.modules():
        method = getattr(module, "quant_method", None)
        if method is not None and hasattr(method, "process_weights_after_loading"):
            method.process_weights_after_loading(module)
    tail.eval()
    encoder.__dict__["_h3_tail"] = tail
    encoder.__dict__["_h3_tail_path"] = tail_path
    logger.info("qwen21_gguf_patch: MiniMax-H3 text encoder tail layers %d-%d from %s (%d tensors)",
                first, info["block_count"] - 1, tail_path, n)


def get_tail(encoder):
    return encoder.__dict__.get("_h3_tail")


def is_h3_pipeline(pipe) -> bool:
    return type(getattr(pipe, "text_encoder", None)).__name__ == "MiniMaxH3Qwen3VLEncoder"


# ---------------------------------------------------------------------------
# KV キャッシュ付きの注意機構


class _KV:
    """有効な間、注意機構の forward が使う KV キャッシュ（層ごと）。"""

    active: dict[int, list] | None = None


def _patch_attention() -> None:
    """``MiniMaxH3Qwen3VLTextAttention.forward`` を、``_KV.active`` があるときだけ KV キャッシュ付きにする（冪等）。"""
    import torch
    import torch.nn.functional as F

    from vllm_omni.diffusion.models.minimax_h3 import encoder as enc_mod

    cls = enc_mod.MiniMaxH3Qwen3VLTextAttention
    if getattr(cls, "_h3_kv_patched", False):
        return
    orig = cls.forward

    @functools.wraps(orig)
    def forward(self, hidden_states, position_embeddings):
        cache = _KV.active
        if cache is None:
            return orig(self, hidden_states, position_embeddings)
        input_shape = hidden_states.shape[:-1]
        hidden_shape = (*input_shape, -1, self.head_dim)
        q_local = self.qkv_proj.local_num_heads * self.head_dim
        kv_local = self.qkv_proj.local_num_kv_heads * self.head_dim
        if enc_mod._is_quantized_linear(self.qkv_proj):
            query, key, value = self.qkv_proj(hidden_states).split((q_local, kv_local, kv_local), dim=-1)
        else:
            w = self.qkv_proj.weight
            query = F.linear(hidden_states, w[0:q_local])
            key = F.linear(hidden_states, w[q_local:q_local + kv_local])
            value = F.linear(hidden_states, w[q_local + kv_local:q_local + 2 * kv_local])
        q = self.q_norm(query.view(hidden_shape)).transpose(1, 2)
        k = self.k_norm(key.view(hidden_shape)).transpose(1, 2)
        v = value.view(hidden_shape).transpose(1, 2)
        cos, sin = position_embeddings
        q, k = enc_mod._apply_rotary_pos_emb(q, k, cos, sin)
        entry = cache.setdefault(id(self), [None, None])
        if entry[0] is not None:
            k = torch.cat((entry[0], k), dim=2)
            v = torch.cat((entry[1], v), dim=2)
        entry[0], entry[1] = k, v
        groups = q.shape[1] // k.shape[1]
        if groups != 1:
            k = k.repeat_interleave(groups, dim=1)
            v = v.repeat_interleave(groups, dim=1)
        # 最初（プロンプト全体）は因果マスク、2 回目以降（1 トークン）はキャッシュ全体を見る
        out = F.scaled_dot_product_attention(q, k, v, dropout_p=0.0, is_causal=q.shape[2] > 1)
        out = out.transpose(1, 2).reshape(*input_shape, -1).contiguous()
        return self.o_proj(out)

    cls.forward = forward
    cls._h3_kv_patched = True


@contextlib.contextmanager
def _kv_cache():
    if _KV.active is not None:
        raise RuntimeError("H3 の文章の生成が同時に 2 つ走った")
    _KV.active = {}
    try:
        yield
    finally:
        _KV.active = None


# ---------------------------------------------------------------------------
# 残りの層の置き場所


def _module_bytes(module) -> int:
    return sum(t.numel() * t.element_size() for t in [*module.parameters(), *module.buffers()])


def _free_vram(device) -> int:
    import torch

    free, _ = torch.cuda.mem_get_info(device)
    return free + torch.cuda.memory_reserved(device) - torch.cuda.memory_allocated(device)


@contextlib.contextmanager
def _tail_on_device(tail, device, n: int):
    """文章を作る間だけ、残りの層の先頭 ``n`` 層を GPU に載せる。残りは使うたびに載せて下ろす。

    Yields:
        int: GPU に載せたままにした層の数。
    """
    import torch

    def load(module, *_):
        module.to(device)  # 戻り値を返すと forward の引数が置き換わるので、何も返さない

    def unload(module, *_):
        module.to("cpu")

    n = int(max(0, min(len(tail.layers), n)))
    handles = []
    try:
        for i, layer in enumerate(tail.layers):
            if i < n:
                layer.to(device)
            else:
                handles.append(layer.register_forward_pre_hook(load))
                handles.append(layer.register_forward_hook(unload))
        yield n
    finally:
        for h in handles:
            h.remove()
        tail.to("cpu")
        torch.cuda.empty_cache()


def _lm_head(tail, x):
    """lm_head の出力（ロジット）。量子化した重みは、行を区切って BF16 に戻しながら計算する（一時領域を抑える）。"""
    import torch

    head = tail.lm_head
    qweight = getattr(head, "qweight", None)
    if qweight is None:
        return head(x)
    from vllm_gguf_plugin.quantization import fused_mul_mat_gguf

    qtype = head.qweight_type.weight_type
    return torch.cat([fused_mul_mat_gguf(x, qweight[r:r + LM_HEAD_CHUNK_ROWS].contiguous(), qtype)
                      for r in range(0, qweight.shape[0], LM_HEAD_CHUNK_ROWS)], dim=-1)


@contextlib.contextmanager
def _encoder_on_device(pipe):
    """画像生成で TE を使うときと同じやり方で、エンコーダーを GPU で使える状態にする。"""
    enc = pipe.text_encoder
    if getattr(pipe, "_uses_manual_component_offload", None) and pipe._uses_manual_component_offload(enc):
        with pipe._component_on_device(enc):
            yield
        return
    enc.load_to_device()
    try:
        yield
    finally:
        if getattr(pipe, "_model_cpu_offload_modules", None):
            enc.offload_to_cpu()


# ---------------------------------------------------------------------------
# 文章の生成


def _sample(logits, temperature: float, top_p: float, generator) -> int:
    import torch

    if temperature <= 0:
        return int(logits.argmax())
    probs = torch.softmax(logits.float() / temperature, dim=-1)
    if top_p < 1.0:
        sorted_p, idx = probs.sort(descending=True)
        keep = sorted_p.cumsum(-1) - sorted_p < top_p
        sorted_p = sorted_p * keep
        probs = torch.zeros_like(probs).scatter(0, idx, sorted_p)
    return int(torch.multinomial(probs / probs.sum(), 1, generator=generator))


def generate(pipe, content: list[dict[str, Any]], *, max_tokens: int, temperature: float = 0.0, top_p: float = 1.0,
             seed: int | None = None, streamer=None, resident_layers: int | None = None,
             resident_ctx=None) -> dict[str, Any]:
    """H3-Image の TE（50 層＋残りの層）で文章を生成する。``describe.generate_text`` から呼ぶ。

    Args:
        pipe: ``MiniMaxH3ImagePipeline``。
        content: チャットの user メッセージの中身。
        max_tokens: 生成する最大トークン数。
        temperature: 0 なら貪欲法、正ならサンプリング。
        top_p: サンプリング時の top-p。
        seed: サンプリングのシード。
        streamer: ``put``・``end`` を持つもの（``describe._FileStreamer``）。
        resident_layers: 先頭の 50 層のうち GPU に置いたままにする層数（``describe._resident_text_layers`` に渡す）。
        resident_ctx: ``describe._resident_text_layers``。

    Returns:
        dict: ``ids``（生成したトークン）・``prompt_tokens``・``resident_layers``・``tail_resident``・``setup``。

    Raises:
        TailUnavailable: 残りの層が読み込まれていない場合。
    """
    import torch

    from vllm_omni.diffusion.models.minimax_h3 import encoder as enc_mod

    enc = pipe.text_encoder
    tail = get_tail(enc)
    if tail is None:
        raise TailUnavailable(
            "MiniMax-H3-Image で説明文・翻訳を作るには、TE の残層（text_encoder_tail/ の GGUF）が要ります"
        )
    _patch_attention()
    processor, tokenizer = pipe.processor, pipe.tokenizer
    inputs = processor.apply_chat_template([{"role": "user", "content": content}], tokenize=True,
                                           add_generation_prompt=True, return_dict=True, return_tensors="pt")
    ids = inputs["input_ids"][0]
    stop = {int(tokenizer.convert_tokens_to_ids(t)) for t in _STOP_TOKENS}
    device = enc.device_target
    generator = None
    if temperature > 0:
        generator = torch.Generator(device=device)
        if seed is not None:
            generator.manual_seed(seed)
    t0 = time.monotonic()
    out: list[int] = []
    base_layers = list(enc.text_model.layers)
    with _encoder_on_device(pipe):
        # 空き VRAM を 1 回だけ測り、先頭の 50 層 → 残りの層の順に、GPU に置いたままにする層を割り振る
        tail.norm.to(device)
        tail.lm_head.to(device)
        per_layer = _module_bytes(tail.layers[0])
        budget = max(0, _free_vram(device) - int(H3_MARGIN_GIB * 2**30))
        n_base = min(len(base_layers), budget // per_layer) if resident_layers is None or resident_layers < 0 \
            else min(len(base_layers), resident_layers)
        n_tail_want = max(0, budget - n_base * per_layer) // per_layer
    with _encoder_on_device(pipe), resident_ctx(enc, int(n_base), layers=base_layers) as n_res, \
            _tail_on_device(tail, device, n_tail_want) as n_tail, _kv_cache(), torch.inference_mode():
        setup = time.monotonic() - t0
        tm = enc.text_model
        x = ids.to(device, torch.long)[None]
        embeds = tm.embed_tokens(x)
        image_mask = None
        deepstack = None
        grid = inputs.get("image_grid_thw")
        if inputs.get("pixel_values") is not None:
            img, deepstack = enc.vision(inputs["pixel_values"].to(device, torch.bfloat16), grid.to(device, torch.long))
            img = img.to(embeds.device, embeds.dtype)
            image_mask, _ = enc._get_placeholder_mask(x, inputs_embeds=embeds, image_features=img)
            embeds = embeds.masked_scatter(image_mask, img)
        vis_mask, deepstack = enc._aggregate_deepstack(image_mask, None, deepstack, None)
        mm_types = torch.zeros_like(x, dtype=torch.int32)
        mm_types[x == enc.image_token_id] = 1
        positions, _ = enc_mod._get_rope_index(
            x, mm_token_type_ids=mm_types, image_grid_thw=grid.to(device, torch.long) if grid is not None else None,
            video_grid_thw=None, attention_mask=torch.ones_like(x),
            spatial_merge_size=int(enc.vision.config.spatial_merge_size),
        )
        next_pos = int(positions.max()) + 1

        def run(h, pos, **kw):
            h = tm(h, pos, **kw)
            pe = tm.rotary_emb(h, pos)
            for layer in tail.layers:
                h = layer(h, position_embeddings=pe)
            return _lm_head(tail, tail.norm(h[:, -1]))[0]

        if streamer is not None:
            streamer.put(ids)
        logits = run(embeds, positions, visual_pos_masks=vis_mask, deepstack_visual_embeds=deepstack)
        for _ in range(max_tokens):
            tok = _sample(logits, temperature, top_p, generator)
            if tok in stop:
                break
            out.append(tok)
            if streamer is not None:
                streamer.put(torch.tensor([tok]))
            if len(out) >= max_tokens:
                break
            pos = torch.full((3, 1, 1), next_pos, dtype=torch.long, device=device)
            next_pos += 1
            logits = run(tm.embed_tokens(torch.tensor([[tok]], device=device)), pos)
    if streamer is not None:
        streamer.end()
    return {"ids": out, "prompt_tokens": int(ids.numel()), "resident_layers": n_res, "tail_resident": n_tail,
            "setup": setup}
