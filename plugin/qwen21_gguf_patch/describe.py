"""画像の説明文を作る API（``POST /v1/images/describe``）を、画像生成と同じサーバーに足す。

Qwen-Image-2.1 の text encoder は ``Qwen3VLForConditionalGeneration`` そのもので、言語モデルの出力層
（``lm_head``）まで含んでいる。画像生成ではプロンプトの隠れ状態を取り出すだけだが、``generate`` を呼べば
通常の Qwen3-VL として画像の説明文を作れる。そこで、読み込み済みの text encoder を使い回す。
別のモデルを読み込まないので、追加の VRAM・RAM もサーバーの再起動も要らない。

- ワーカー側: ``DiffusionWorker`` に ``qwen21_describe`` を足す。エンジンの ``collective_rpc`` から呼ばれ、
  リクエストの合間に（画像生成とは直列に）実行される
- API 側: OpenAI 互換サーバーのルーターに ``POST /v1/images/describe`` を足す。JSON（base64・data URL）と
  multipart/form-data（``/v1/images/edits`` と同じ ``image`` 欄）のどちらでも受け付ける
- ``stream`` を真にすると、応答を SSE（``text/event-stream``）にして、できた分から順に返す
  （``partial`` に途中の全文、最後に ``done`` に通常の応答と同じ JSON、失敗は ``error``）。
  ワーカーは別のプロセスなので、途中の文は一時ディレクトリのファイル（``STREAM_DIR``）に書いて受け渡す。
  ``stream`` を付けなければ、今までどおり終わってから 1 回で返す

text encoder を層単位でオフロードしている構成（te-layer・full-layer）では、1 トークンごとに全層を CPU から
GPU へ送るので遅い。そこで説明文を作る間だけ、空いている VRAM に収まる数の層を GPU に置いたままにし
（``_resident_text_layers``）、転送を減らす。終わったら、始める前に GPU に無かった層を解放してフックを元に戻すので、
画像の生成から見たオフロードの状態は変わらない。

Adds an image-to-text endpoint that reuses the already-loaded Qwen3-VL text encoder.
"""

from __future__ import annotations

import base64
import binascii
import contextlib
import io
import json
import logging
import os
import sys
import tempfile
import time
import uuid
from collections.abc import Iterator
from typing import Any

logger = logging.getLogger(__name__)


def _log(msg: str, *args) -> None:
    """ログを標準エラーに出す。vLLM がログの設定を読み込み直すと、先に作ったこのモジュールのロガーは無効になるため。"""
    print(f"[qwen21_describe] {msg % args if args else msg}", file=sys.stderr, flush=True)

ROUTE = "/v1/images/describe"
WORKER_METHOD = "qwen21_describe"
DEFAULT_PROMPT = "この画像を詳しく説明してください。"
DEFAULT_MAX_TOKENS = 512
MAX_TOKENS_LIMIT = 4096
MAX_IMAGES = 4
# 説明用に縮める上限の画素数。Qwen3-VL は画素数に比例して視覚トークンが増え、層単位オフロードでは
# 入力の長さがそのまま時間と VRAM に効くので、1024×1024 相当に抑える
MAX_PIXELS = 1024 * 1024
RPC_TIMEOUT_S = 1800.0
# 常駐させる層数を決めるときに残す VRAM（GiB）。KV キャッシュ・視覚トークンの作業領域・ほかの割り当ての分
RESIDENT_MARGIN_GIB = float(os.environ.get("QWEN21_DESCRIBE_MARGIN_GIB", "2.5"))
# 常駐させる層数の既定。-1 は空き VRAM から自動、0 は常駐させない（毎トークン全層を転送する）
DEFAULT_RESIDENT_LAYERS = int(os.environ.get("QWEN21_DESCRIBE_RESIDENT_LAYERS", "-1"))
# stream のときに途中の文を受け渡すファイルの置き場所（ワーカーと API のプロセスで共有する）
STREAM_DIR = os.path.join(tempfile.gettempdir(), "qwen21-describe-stream")
# 途中の文をファイルに書く間隔（秒）と、API が読みに行く間隔（秒）
STREAM_WRITE_S = 0.2
STREAM_POLL_S = 0.25


def _block_tensors(hook) -> list:
    """フックが受け持つブロック（自分が登録されたブロック）の重みとバッファ。"""
    return [*hook.block_parameters.values(), *hook.block_buffers.values()]


def _layer_bytes(owner) -> int:
    """層単位オフロードで 1 層を GPU に置くのに要るバイト数（CPU 側の詰めた領域の大きさ）。"""
    return sum(t.numel() * t.element_size() for t in owner.dtype_cpu_flattened_weights.values())


@contextlib.contextmanager
def _resident_text_layers(te, requested: int, layers: list | None = None) -> Iterator[int]:
    """説明文を作る間だけ、Qwen3-VL の言語モデルの先頭の層を GPU に置いたままにする。

    vLLM-Omni の層単位オフロードは、層 ``i`` に付いたフックが、次の層 ``i+1`` の CPU 側の重み（持ち主）を持つ環になっている。
    層 ``i`` の forward の前に ``i+1`` の転送を始め（``prefetch_layer``）、後で ``i`` の GPU 側を捨てる（``offload_layer``）。
    ``offload_layer`` は、捨てる前に ``i+1`` の転送の完了を計算ストリームに待たせる役目も兼ねている。

    常駐させる層では、(1) 自分の ``offload_layer`` を「転送の完了を待つだけ」にし、(2) 持ち主のフックの
    ``prefetch_layer`` を「もう GPU にあれば何もしない」にする。インスタンスの属性で上書きするので、
    抜けるときに属性を消せばクラスのメソッドに戻る。始める前に GPU に無かった層は、抜けるときに解放する。

    Args:
        te: text encoder（``Qwen3VLForConditionalGeneration``）。
        requested: 常駐させる層数。負なら空き VRAM から自動で決め、0 なら何もしない。
        layers: 対象の層の並び。None なら ``te.model.language_model.layers``（Qwen-Image-2.1 の TE）。
            MiniMax-H3-Image の TE は ``te.text_model.layers``（#153）。

    Yields:
        int: 実際に常駐させた層数。オフロードしていない構成では 0。
    """
    import torch
    from vllm_omni.diffusion.offloader.tensor_utils import clear_tensor_storage
    from vllm_omni.platforms import current_omni_platform

    hooks = list(getattr(te, "_omni_layerwise_hooks", []) or [])
    layers = list(te.model.language_model.layers) if layers is None else list(layers)
    if requested == 0 or not hooks:
        yield 0
        return
    # 持ち主（次の層の CPU 側の重みを持つフック）を層ごとに引く。層 b に付いたフックは、層 b+1 の持ち主
    owner_of = {id(h.next_block): h for h in hooks}
    owners = [owner_of.get(id(b)) for b in layers]
    if any(o is None for o in owners):
        _log("layerwise hooks of the language model not found; residency disabled")
        yield 0
        return
    hook_on = [owners[(i + 1) % len(layers)] for i in range(len(layers))]

    per_layer = _layer_bytes(owners[0])
    if requested < 0:
        free, _ = torch.cuda.mem_get_info()
        free += torch.cuda.memory_reserved() - torch.cuda.memory_allocated()
        budget = free - int(RESIDENT_MARGIN_GIB * 2**30)
        requested = max(0, budget // per_layer)
    n = int(min(requested, len(layers)))
    if n == 0:
        yield 0
        return

    resident = range(n)
    was_materialized = [hook_on[i].is_materialized for i in resident]
    resident_ids = {id(layers[i]) for i in resident}
    patched = []

    def keep_offload(hook):
        def offload_layer() -> None:
            if hook._prefetch_done is not None:
                current_omni_platform.current_stream().wait_event(hook._prefetch_done)
            hook._prefetch_done = None

        return offload_layer

    def skip_if_present(hook, orig):
        def prefetch_layer(non_blocking: bool = True) -> None:
            if id(hook.next_block) in resident_ids and hook_on[layers.index(hook.next_block)].is_materialized:
                hook._prefetch_done = None
                return
            orig(non_blocking=non_blocking)

        return prefetch_layer

    try:
        for i in resident:
            if not hook_on[i].is_materialized:
                owners[i].prefetch_layer(non_blocking=False)
        torch.cuda.synchronize()
        for i in resident:
            owners[i]._prefetch_done = None
            h = hook_on[i]
            h.offload_layer = keep_offload(h)
            patched.append(h)
            # 層 i の持ち主は層 i-1 のフックで、常駐させる層なら上の offload_layer も差し替え済み。
            # 差し替えの有無は属性ごとに見る（フック単位で見ると、ここを飛ばしてしまう）
            o = owners[i]
            if "prefetch_layer" not in o.__dict__:
                o.prefetch_layer = skip_if_present(o, type(o).prefetch_layer.__get__(o))
                patched.append(o)
        yield n
    finally:
        torch.cuda.synchronize()
        for h in patched:
            for attr in ("offload_layer", "prefetch_layer"):
                h.__dict__.pop(attr, None)
        for i, was in zip(resident, was_materialized, strict=True):
            if not was and hook_on[i].is_materialized:
                clear_tensor_storage(_block_tensors(hook_on[i]))
                owners[i]._prefetch_done = None
        torch.cuda.empty_cache()


def _load_image(data: bytes):
    """バイト列を説明用の RGB 画像にする。

    EXIF の回転を反映し、透過は白地に合成し（画像生成側と同じ扱い）、``MAX_PIXELS`` を超えれば縮める。

    Args:
        data: 画像ファイルの中身。

    Returns:
        PIL.Image.Image: RGB 画像。

    Raises:
        ValueError: 画像として読めない場合。
    """
    from PIL import Image, ImageOps, UnidentifiedImageError

    try:
        import pillow_heif  # noqa: PLC0415

        pillow_heif.register_heif_opener()
    except ImportError:
        pass
    try:
        img = Image.open(io.BytesIO(data))
        img = ImageOps.exif_transpose(img)
    except (UnidentifiedImageError, OSError) as e:
        raise ValueError(f"画像として読めません: {e}") from e
    if img.mode in ("RGBA", "LA", "P"):
        img = img.convert("RGBA")
        white = Image.new("RGB", img.size, (255, 255, 255))
        white.paste(img, mask=img.getchannel("A"))
        img = white
    else:
        img = img.convert("RGB")
    w, h = img.size
    if w * h > MAX_PIXELS:
        scale = (MAX_PIXELS / (w * h)) ** 0.5
        img = img.resize((max(1, round(w * scale)), max(1, round(h * scale))), Image.LANCZOS)
    return img


class _FileStreamer:
    """``generate`` の ``streamer``。できたトークンを溜め、途中の全文を ``path`` に書く（``stream`` のとき）。

    transformers の streamer と同じく、最初の ``put`` はプロンプトの全トークンなので読み飛ばす。
    書くときは別名に書いてから置き換えるので、読む側が書きかけを読むことはない。
    """

    def __init__(self, processor, path: str) -> None:
        self.processor = processor
        self.path = path
        self.ids: list[int] = []
        self.prompt_seen = False
        self.written = 0.0

    def put(self, value) -> None:
        if not self.prompt_seen:
            self.prompt_seen = True
            return
        self.ids.extend(int(t) for t in value.reshape(-1).tolist())
        if time.monotonic() - self.written >= STREAM_WRITE_S:
            self._write()

    def end(self) -> None:
        self._write()

    def _write(self) -> None:
        self.written = time.monotonic()
        text = self.processor.decode(self.ids, skip_special_tokens=True).strip().rstrip("\ufffd")
        tmp = f"{self.path}.tmp"
        try:
            with open(tmp, "w", encoding="utf-8") as f:
                f.write(text)
            os.replace(tmp, self.path)
        except OSError as e:  # 途中の文が出ないだけで、説明文そのものは作り続ける
            _log("stream: %s に書けません: %s", self.path, e)


def _stream_path_ok(path: str) -> bool:
    """ワーカーが書いてよい場所か（``STREAM_DIR`` の直下だけ）。"""
    return os.path.dirname(os.path.abspath(path)) == os.path.abspath(STREAM_DIR)


def generate_text(
    worker,
    content: list[dict[str, Any]],
    *,
    max_tokens: int,
    temperature: float = 0.0,
    top_p: float = 1.0,
    seed: int | None = None,
    resident_layers: int | None = None,
    label: str = "",
    stream_path: str | None = None,
) -> dict[str, Any]:
    """ワーカー上で text encoder の ``generate`` を呼び、文章を返す（説明文・翻訳で共用）。

    Args:
        worker: ``DiffusionWorker``。
        content: チャットの user メッセージの中身（``{"type": "image"|"text", ...}`` の並び）。
        max_tokens: 生成する最大トークン数。
        temperature: 0 なら貪欲法、正ならサンプリング。
        top_p: サンプリング時の top-p。
        seed: サンプリングのシード。
        resident_layers: GPU に置いたままにする層数（-1 で自動、0 で無効）。None なら ``DEFAULT_RESIDENT_LAYERS``。
        label: ログに出す処理の名前。
        stream_path: 途中の全文を書くファイル（``STREAM_DIR`` の直下）。None なら書かない。

    Returns:
        dict: ``text``・``prompt_tokens``・``completion_tokens``・``seconds``・``resident_layers``。失敗時は ``error`` と ``status``。
    """
    import torch

    try:
        pipe = worker.model_runner.pipeline
        from . import h3_describe

        if h3_describe.is_h3_pipeline(pipe):
            return _generate_text_h3(pipe, content, max_tokens=max_tokens, temperature=temperature, top_p=top_p,
                                     seed=seed, resident_layers=resident_layers, label=label, stream_path=stream_path)
        te, processor = pipe.text_encoder, pipe.processor
        inputs = processor.apply_chat_template(
            [{"role": "user", "content": content}],
            tokenize=True,
            add_generation_prompt=True,
            return_dict=True,
            return_tensors="pt",
        )
        device = getattr(pipe, "device", None) or te.device
        inputs = inputs.to(device)
        gen_kwargs: dict[str, Any] = {"max_new_tokens": max_tokens}
        if temperature > 0:
            gen_kwargs.update(do_sample=True, temperature=temperature, top_p=top_p, top_k=0)
        else:
            gen_kwargs.update(do_sample=False, temperature=None, top_p=None, top_k=None)
        if seed is not None:
            torch.manual_seed(seed)
        if stream_path is not None:
            if not _stream_path_ok(stream_path):
                return {"error": "stream_path が不正です", "status": 400}
            gen_kwargs["streamer"] = _FileStreamer(processor, stream_path)
        n_in = inputs["input_ids"].shape[1]
        want = DEFAULT_RESIDENT_LAYERS if resident_layers is None else resident_layers
        t0 = time.monotonic()
        with _resident_text_layers(te, want) as n_resident, torch.inference_mode():
            t1 = time.monotonic()
            if os.environ.get("QWEN21_DESCRIBE_PROFILE"):
                _log_devices(te)
                from torch.profiler import ProfilerActivity, profile

                with profile(activities=[ProfilerActivity.CPU, ProfilerActivity.CUDA]) as prof:
                    out = te.generate(**inputs, **gen_kwargs)
                _log("profile:\n%s", prof.key_averages().table(sort_by="cpu_time_total", row_limit=25))
            else:
                out = te.generate(**inputs, **gen_kwargs)
        seconds = time.monotonic() - t0
        setup = t1 - t0
        new = out[0, n_in:]
        # max_tokens で切れると、複数バイトの文字の途中で終わって置換文字が残るので落とす
        text = processor.decode(new, skip_special_tokens=True).strip().rstrip("\ufffd")
        _log("%s: %d -> %d tokens, %.1fs (resident %d layers, setup %.1fs)",
            label or "generate", n_in, new.numel(), seconds, n_resident, setup,
        )
        return {
            "text": text,
            "prompt_tokens": int(n_in),
            "completion_tokens": int(new.numel()),
            "seconds": seconds,
            "resident_layers": n_resident,
        }
    except ValueError as e:
        return {"error": str(e), "status": 400}
    except torch.OutOfMemoryError as e:
        torch.cuda.empty_cache()
        return {"error": f"VRAM が足りません: {e}", "status": 507}
    except Exception as e:  # noqa: BLE001 - ワーカーを落とさず API に理由を返す
        import traceback

        _log("failed:\n%s", traceback.format_exc())
        return {"error": f"{type(e).__name__}: {e}", "status": 500}
    finally:
        torch.cuda.empty_cache()


def _generate_text_h3(pipe, content, *, max_tokens, temperature, top_p, seed, resident_layers, label,
                      stream_path) -> dict[str, Any]:
    """MiniMax-H3-Image の TE（50 層＋残層）で文章を生成する（#153。``h3_describe.generate``）。"""
    from . import h3_describe

    if stream_path is not None and not _stream_path_ok(stream_path):
        return {"error": "stream_path が不正です", "status": 400}
    streamer = _FileStreamer(pipe.processor, stream_path) if stream_path is not None else None
    t0 = time.monotonic()
    try:
        r = h3_describe.generate(
            pipe, content, max_tokens=max_tokens, temperature=temperature, top_p=top_p, seed=seed,
            streamer=streamer, resident_layers=DEFAULT_RESIDENT_LAYERS if resident_layers is None else resident_layers,
            resident_ctx=_resident_text_layers,
        )
    except h3_describe.TailUnavailable as e:
        return {"error": str(e), "status": 501}
    seconds = time.monotonic() - t0
    text = pipe.processor.decode(r["ids"], skip_special_tokens=True).strip().rstrip("\ufffd")
    _log("%s (H3): %d -> %d tokens, %.1fs (resident %d layers, tail resident %d, setup %.1fs)",
         label or "generate", r["prompt_tokens"], len(r["ids"]), seconds, r["resident_layers"], r["tail_resident"],
         r["setup"])
    return {"text": text, "prompt_tokens": r["prompt_tokens"], "completion_tokens": len(r["ids"]),
            "seconds": seconds, "resident_layers": r["resident_layers"]}


def _worker_describe(
    self,
    images: list[bytes],
    prompt: str,
    max_tokens: int = DEFAULT_MAX_TOKENS,
    temperature: float = 0.0,
    top_p: float = 1.0,
    seed: int | None = None,
    resident_layers: int | None = None,
    stream_path: str | None = None,
) -> dict[str, Any]:
    """ワーカー上で画像の説明文を作る。``collective_rpc("qwen21_describe", ...)`` で呼ばれる。

    Args:
        self: ``DiffusionWorker``。
        images: 画像ファイルの中身（1 枚以上）。
        prompt: 指示文。
        max_tokens: 生成する最大トークン数。
        temperature: 0 なら貪欲法、正ならサンプリング。
        top_p: サンプリング時の top-p。
        seed: サンプリングのシード。
        resident_layers: GPU に置いたままにする層数（-1 で自動、0 で無効）。
        stream_path: 途中の全文を書くファイル（``stream`` のとき。``generate_text`` を参照）。

    Returns:
        dict: ``generate_text`` の結果。画像が読めなければ ``error``（400）。
    """
    try:
        pil = [_load_image(b) for b in images]
    except ValueError as e:
        return {"error": str(e), "status": 400}
    content = [{"type": "image", "image": im} for im in pil] + [{"type": "text", "text": prompt}]
    return generate_text(
        self,
        content,
        max_tokens=max_tokens,
        temperature=temperature,
        top_p=top_p,
        seed=seed,
        resident_layers=resident_layers,
        label=f"describe ({len(pil)} images)",
        stream_path=stream_path,
    )


def _log_devices(te) -> None:
    """（調査用）text encoder の層以外の部品がどのデバイスにあるかをログに出す。"""
    lm = te.model.language_model
    for name, mod in (("lm_head", te.lm_head), ("embed_tokens", lm.embed_tokens), ("norm", lm.norm),
                      ("rotary", getattr(lm, "rotary_emb", None)), ("layer0", lm.layers[0]), ("layer35", lm.layers[-1])):
        if mod is None:
            continue
        ps = list(mod.parameters()) + list(mod.buffers())
        _log("device %s: %s", name, sorted({f"{t.device}:{t.numel() > 0}" for t in ps}))
    hooks = getattr(lm.layers[0], "_hook_registry", None)
    _log("hooks on layer0: %s", getattr(hooks, "hooks", hooks))


def _patch_worker() -> None:
    """``DiffusionWorker`` に ``qwen21_describe`` を足す（冪等）。"""
    from vllm_omni.diffusion.worker import diffusion_worker as dw

    if not hasattr(dw.DiffusionWorker, WORKER_METHOD):
        setattr(dw.DiffusionWorker, WORKER_METHOD, _worker_describe)


def _decode_image_field(value: str) -> bytes:
    """JSON の画像欄（data URL か base64）をバイト列にする。

    Raises:
        ValueError: 形式が不正な場合。
    """
    if value.startswith("data:"):
        _, _, value = value.partition(",")
    try:
        return base64.b64decode(value, validate=True)
    except (binascii.Error, ValueError) as e:
        raise ValueError("image は base64 か data URL で渡してください") from e


def _unwrap_rpc_result(result: Any) -> Any:
    """``collective_rpc`` の入れ子のリスト（ステージ・ランクごと）から最初の結果を取り出す。"""
    while isinstance(result, (list, tuple)) and result:
        result = result[0]
    return result


_FIELDS = ("prompt", "max_tokens", "temperature", "top_p", "seed", "resident_layers", "stream")
_TRUE = ("1", "true", "yes", "on")


async def _parse_request(raw_request) -> dict[str, Any]:
    """JSON か multipart/form-data の本文を、ワーカーに渡す引数にする。

    Raises:
        ValueError: 必須項目が無い、値が不正な場合。
    """
    ctype = raw_request.headers.get("content-type", "")
    if ctype.startswith("multipart/form-data"):
        form = await raw_request.form()
        images = [await f.read() for f in form.getlist("image") + form.getlist("image[]") if hasattr(f, "read")]
        fields = {k: form.get(k) for k in _FIELDS}
    else:
        body = await raw_request.json()
        if not isinstance(body, dict):
            raise ValueError("本文は JSON オブジェクトにしてください")
        raw = body.get("image", body.get("images"))
        raw = [raw] if isinstance(raw, str) else (raw or [])
        if not all(isinstance(v, str) for v in raw):
            raise ValueError("image は文字列（base64 か data URL）か、その配列にしてください")
        images = [_decode_image_field(v) for v in raw]
        fields = {k: body.get(k) for k in _FIELDS}
    if not images:
        raise ValueError("image を 1 枚以上渡してください")
    if len(images) > MAX_IMAGES:
        raise ValueError(f"image は {MAX_IMAGES} 枚までです")
    try:
        max_tokens = int(fields["max_tokens"]) if fields["max_tokens"] not in (None, "") else DEFAULT_MAX_TOKENS
        temperature = float(fields["temperature"]) if fields["temperature"] not in (None, "") else 0.0
        top_p = float(fields["top_p"]) if fields["top_p"] not in (None, "") else 1.0
        seed = int(fields["seed"]) if fields["seed"] not in (None, "") else None
        resident = int(fields["resident_layers"]) if fields["resident_layers"] not in (None, "") else None
    except (TypeError, ValueError) as e:
        raise ValueError(f"数値の項目が不正です: {e}") from e
    if not 1 <= max_tokens <= MAX_TOKENS_LIMIT:
        raise ValueError(f"max_tokens は 1〜{MAX_TOKENS_LIMIT} にしてください")
    if temperature < 0 or not 0 < top_p <= 1:
        raise ValueError("temperature は 0 以上、top_p は 0 より大きく 1 以下にしてください")
    prompt = str(fields["prompt"] or "").strip() or DEFAULT_PROMPT
    return {
        "images": images,
        "prompt": prompt,
        "max_tokens": max_tokens,
        "temperature": temperature,
        "top_p": top_p,
        "seed": seed,
        "resident_layers": resident,
        "stream": fields["stream"] is True or str(fields["stream"] or "").strip().lower() in _TRUE,
    }


async def rpc_response(raw_request, method: str, kwargs: dict[str, Any], extra: dict[str, Any] | None = None):
    """ワーカーのメソッドを ``collective_rpc`` で呼び、API の応答（JSON）にする（説明文・翻訳で共用）。

    Args:
        raw_request: FastAPI のリクエスト。
        method: ワーカーのメソッド名。
        kwargs: メソッドの引数。
        extra: 成功時の応答に足す項目。

    Returns:
        dict | JSONResponse: 成功時は ``text``・``usage``・``seconds``・``resident_layers``、失敗時はエラーの JSON。
    """
    from fastapi.responses import JSONResponse

    engine_client = raw_request.app.state.engine_client
    result = _unwrap_rpc_result(await engine_client.collective_rpc(method, timeout=RPC_TIMEOUT_S, kwargs=kwargs))
    if not isinstance(result, dict):
        return JSONResponse(
            {"error": {"message": f"想定外の結果です: {result!r}"[:500], "type": "server_error"}}, status_code=500
        )
    if "error" in result:
        status = int(result.get("status", 500))
        kind = "invalid_request_error" if status == 400 else "server_error"
        return JSONResponse({"error": {"message": result["error"], "type": kind}}, status_code=status)
    return {
        "created": int(time.time()),
        "text": result["text"],
        "usage": {
            "prompt_tokens": result["prompt_tokens"],
            "completion_tokens": result["completion_tokens"],
            "total_tokens": result["prompt_tokens"] + result["completion_tokens"],
        },
        "seconds": round(result["seconds"], 2),
        "resident_layers": result.get("resident_layers", 0),
        **(extra or {}),
    }


def _sse(event: str, data: Any) -> bytes:
    return f"event: {event}\ndata: {json.dumps(data, ensure_ascii=False)}\n\n".encode()


def _read_partial(path: str) -> str | None:
    try:
        with open(path, encoding="utf-8") as f:
            return f.read()
    except OSError:
        return None


def _remove(path: str) -> None:
    for p in (path, f"{path}.tmp"):
        with contextlib.suppress(OSError):
            os.remove(p)


async def stream_response(raw_request, method: str, kwargs: dict[str, Any]):
    """``stream`` のときの応答（SSE）。ワーカーを呼びながら、途中の全文のファイルを読んで送る。

    イベント: ``partial``（``{"text": 途中の全文}``。変わったときだけ）、最後に ``done``（``rpc_response`` の成功と
    同じ JSON）か ``error``（``{"error": {...}, "status": HTTP の状態}``）。
    途中で接続が切れても、ワーカーの処理は止められないので最後まで走らせ、終わってからファイルを消す。
    """
    import asyncio

    from fastapi.responses import JSONResponse, StreamingResponse

    os.makedirs(STREAM_DIR, exist_ok=True)
    path = os.path.join(STREAM_DIR, f"{uuid.uuid4().hex}.txt")
    task = asyncio.ensure_future(rpc_response(raw_request, method, {**kwargs, "stream_path": path}))

    async def events():
        last: str | None = None
        try:
            while True:
                finished = task.done()
                text = _read_partial(path)
                if text is not None and text != last:
                    last = text
                    yield _sse("partial", {"text": text})
                if finished:
                    break
                await asyncio.sleep(STREAM_POLL_S)
            result = task.result()
            if isinstance(result, JSONResponse):
                yield _sse("error", {**json.loads(bytes(result.body)), "status": result.status_code})
            else:
                yield _sse("done", result)
        except Exception as e:  # noqa: BLE001 - 応答の途中なので、HTTP の状態ではなくイベントで返す
            yield _sse("error", {"error": {"message": f"{type(e).__name__}: {e}", "type": "server_error"}, "status": 500})
        finally:
            if task.done():
                _remove(path)
            else:
                task.add_done_callback(lambda _t: _remove(path))

    return StreamingResponse(
        events(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


def _patch_api_router() -> None:
    """OpenAI 互換サーバーのルーターに ``POST /v1/images/describe`` を足す（冪等）。

    API サーバーのプロセスでは、プラグインの読み込み（引数の解析時）より前に ``api_server`` が import され、
    ルーターがアプリに組み込まれるのはその後なので、ここで足せば反映される。ほかのプロセスでは何もしない。
    """
    mod = sys.modules.get("vllm_omni.entrypoints.openai.api_server")
    if mod is None or any(getattr(r, "path", None) == ROUTE for r in mod.router.routes):
        return
    from fastapi import Request
    from fastapi.responses import JSONResponse

    async def describe_image(raw_request: Request):
        try:
            kwargs = await _parse_request(raw_request)
        except ValueError as e:
            return JSONResponse({"error": {"message": str(e), "type": "invalid_request_error"}}, status_code=400)
        if kwargs.pop("stream"):
            return await stream_response(raw_request, WORKER_METHOD, kwargs)
        return await rpc_response(raw_request, WORKER_METHOD, kwargs)

    # ``from __future__ import annotations`` で注釈が文字列になり、FastAPI がローカルの Request を解決できないので実体を入れる
    describe_image.__annotations__["raw_request"] = Request
    mod.router.add_api_route(ROUTE, describe_image, methods=["POST"], name="qwen21_describe_image")
    logger.info("qwen21_gguf_patch: added POST %s", ROUTE)


def register() -> None:
    """ワーカーのメソッドと API のルートを足す。対象モジュールが無いプロセスでは足せる方だけ足す。"""
    try:
        _patch_worker()
    except ImportError:
        pass
    _patch_api_router()
