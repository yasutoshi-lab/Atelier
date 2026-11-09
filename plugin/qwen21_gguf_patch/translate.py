"""プロンプトを日本語↔英語に翻訳する API（``POST /v1/text/translate``）を、画像生成と同じサーバーに足す。

Qwen-Image-2.1-Turbo に翻訳の機能は無いが、text encoder は Qwen3-VL 8B そのもので、画像の説明文（``describe.py``）と同じく
読み込み済みの text encoder に画像なしで ``generate`` させれば翻訳できる。別のモデルを読まないので、サーバーの再起動も要らない。

- 画像生成のプロンプトの翻訳であることと、訳文だけを出すことを指示する
- 引用符（「」『』""）の中は、画像に描かせる文字として訳さずに残す
- 生成は ``describe.generate_text``（空き VRAM に収まる層を GPU に置いたままにする）を使う

Adds a Japanese <-> English prompt translation endpoint that reuses the loaded Qwen3-VL text encoder.
"""

from __future__ import annotations

import logging
import sys
from typing import Any

from . import describe

logger = logging.getLogger(__name__)

ROUTE = "/v1/text/translate"
WORKER_METHOD = "qwen21_translate"
TARGETS = {"en": "English", "ja": "Japanese"}
SOURCES = {"en": "Japanese", "ja": "English"}  # 翻訳先から決まる翻訳元（対象は日本語↔英語だけ）
MAX_TEXT_CHARS = 8000

INSTRUCTION = """Translate the following {source} prompt for an image generation model into natural {target}.
Rules:
- Output only the {target} translation. Do not add explanations, notes, headings, or quotation marks around the whole output.
- Keep the meaning, every detail, and the order of the original. Do not add or remove content.
- Text inside quotation marks (「」, 『』, or "") is text to be drawn in the image. Copy it exactly as written without translating it, and put it in "double quotes".
- Keep proper nouns, numbers, units, and line breaks.

{source} prompt:
{text}"""


def default_max_tokens(text: str) -> int:
    """訳文の長さの目安から ``max_tokens`` を決める（日本語 1 文字・英語 1 語がおよそ 1〜2 トークン）。"""
    return int(min(describe.MAX_TOKENS_LIMIT, max(64, len(text) * 2 + 64)))


def build_content(text: str, target: str, instruction: str | None = None) -> list[dict[str, Any]]:
    """翻訳を頼む user メッセージの中身を作る。

    Args:
        text: 翻訳する文。
        target: ``en`` / ``ja``。
        instruction: 指示文のひな形（``{source}``・``{target}``・``{text}`` を含む）。None なら ``INSTRUCTION``。

    Returns:
        list[dict]: チャットの content。

    Raises:
        ValueError: 翻訳先が ``en`` / ``ja`` でない、またはひな形に ``{text}`` が無い・書式が壊れている場合。
    """
    if target not in TARGETS:
        raise ValueError(f"target は {' / '.join(TARGETS)} にしてください")
    template = instruction or INSTRUCTION
    if "{text}" not in template:
        raise ValueError("instruction には {text} を入れてください")
    try:
        prompt = template.format(source=SOURCES[target], target=TARGETS[target], text=text.strip())
    except (KeyError, IndexError, ValueError) as e:
        raise ValueError(f"instruction の書式が不正です（使えるのは {{source}}・{{target}}・{{text}}）: {e}") from e
    return [{"type": "text", "text": prompt}]


def clean_output(text: str) -> str:
    """訳文の前後に付きがちな飾り（全体を囲む引用符・「Translation:」・中身の無い引用符）を外す。"""
    out = text.strip()
    for head in ("Translation:", "English translation:", "Japanese translation:", "翻訳:", "訳文:"):
        if out.lower().startswith(head.lower()):
            out = out[len(head):].strip()
    if len(out) >= 2 and out[0] == out[-1] == '"' and out.count('"') == 2:
        out = out[1:-1].strip()
    # 引用符の無い文に、中身の無い引用符を付けることがある（英語→日本語で「」）ので消す
    for empty in ("「」", "『』", '""', "“”"):
        out = out.replace(empty, "")
    return out.strip()


def _worker_translate(
    self,
    text: str,
    target: str,
    max_tokens: int | None = None,
    resident_layers: int | None = None,
    instruction: str | None = None,
) -> dict[str, Any]:
    """ワーカー上で翻訳する。``collective_rpc("qwen21_translate", ...)`` で呼ばれる。

    Args:
        self: ``DiffusionWorker``。
        text: 翻訳する文。
        target: ``en`` / ``ja``。
        max_tokens: 生成する最大トークン数。None なら ``default_max_tokens``。
        resident_layers: GPU に置いたままにする層数（-1 で自動、0 で無効）。
        instruction: 指示文のひな形。None なら ``INSTRUCTION``。

    Returns:
        dict: ``describe.generate_text`` の結果（``text`` は ``clean_output`` 済み）。
    """
    try:
        content = build_content(text, target, instruction)
    except ValueError as e:
        return {"error": str(e), "status": 400}
    result = describe.generate_text(
        self,
        content,
        max_tokens=max_tokens or default_max_tokens(text),
        resident_layers=resident_layers,
        label=f"translate to {target}",
    )
    if "text" in result:
        result["text"] = clean_output(result["text"])
    return result


def _patch_worker() -> None:
    """``DiffusionWorker`` に ``qwen21_translate`` を足す（冪等）。"""
    from vllm_omni.diffusion.worker import diffusion_worker as dw

    if not hasattr(dw.DiffusionWorker, WORKER_METHOD):
        setattr(dw.DiffusionWorker, WORKER_METHOD, _worker_translate)


async def _parse_request(raw_request) -> dict[str, Any]:
    """JSON の本文（``text``・``target``・``max_tokens``・``resident_layers``・``instruction``）をワーカーの引数にする。

    Raises:
        ValueError: 必須項目が無い、値が不正な場合。
    """
    try:
        body = await raw_request.json()
    except Exception as e:  # noqa: BLE001 - 壊れた JSON は 400 にする
        raise ValueError(f"本文を JSON として読めません: {e}") from e
    if not isinstance(body, dict):
        raise ValueError("本文は JSON オブジェクトにしてください")
    text = body.get("text")
    if not isinstance(text, str) or not text.strip():
        raise ValueError("text に翻訳する文を入れてください")
    if len(text) > MAX_TEXT_CHARS:
        raise ValueError(f"text は {MAX_TEXT_CHARS} 文字までです")
    target = body.get("target")
    if target not in TARGETS:
        raise ValueError(f"target は {' / '.join(TARGETS)} にしてください")
    try:
        max_tokens = int(body["max_tokens"]) if body.get("max_tokens") not in (None, "") else None
        resident = int(body["resident_layers"]) if body.get("resident_layers") not in (None, "") else None
    except (TypeError, ValueError) as e:
        raise ValueError(f"数値の項目が不正です: {e}") from e
    if max_tokens is not None and not 1 <= max_tokens <= describe.MAX_TOKENS_LIMIT:
        raise ValueError(f"max_tokens は 1〜{describe.MAX_TOKENS_LIMIT} にしてください")
    instruction = body.get("instruction")
    if instruction is not None and not isinstance(instruction, str):
        raise ValueError("instruction は文字列にしてください")
    build_content(text, target, instruction or None)  # ひな形の誤りをここで 400 にする
    return {"text": text, "target": target, "max_tokens": max_tokens, "resident_layers": resident, "instruction": instruction or None}


def _patch_api_router() -> None:
    """OpenAI 互換サーバーのルーターに ``POST /v1/text/translate`` を足す（冪等。API サーバーのプロセスだけ）。"""
    mod = sys.modules.get("vllm_omni.entrypoints.openai.api_server")
    if mod is None or any(getattr(r, "path", None) == ROUTE for r in mod.router.routes):
        return
    from fastapi import Request
    from fastapi.responses import JSONResponse

    async def translate_text(raw_request: Request):
        try:
            kwargs = await _parse_request(raw_request)
        except ValueError as e:
            return JSONResponse({"error": {"message": str(e), "type": "invalid_request_error"}}, status_code=400)
        return await describe.rpc_response(raw_request, WORKER_METHOD, kwargs, extra={"target": kwargs["target"]})

    # ``from __future__ import annotations`` で注釈が文字列になり、FastAPI がローカルの Request を解決できないので実体を入れる
    translate_text.__annotations__["raw_request"] = Request
    mod.router.add_api_route(ROUTE, translate_text, methods=["POST"], name="qwen21_translate_text")
    logger.info("qwen21_gguf_patch: added POST %s", ROUTE)


def register() -> None:
    """ワーカーのメソッドと API のルートを足す。対象モジュールが無いプロセスでは足せる方だけ足す。"""
    try:
        _patch_worker()
    except ImportError:
        pass
    _patch_api_router()
