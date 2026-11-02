"""Qwen-Image-2.1 を GGUF で読むための vLLM-Omni 向け最小パッチ。

vLLM-Omni 0.32.0 の ``QwenImage21Pipeline`` は、グローバルの量子化設定を Qwen3-VL text encoder にも
そのまま渡す。事前量子化形式は ``PRE_QUANTIZED_METHODS`` に入っていれば text encoder 側で外されるが、
``gguf`` は登録されていない。そのため BF16 の text encoder に GGUF 用の重み枠（qweight 等）が作られ、
「Following weights were not initialized from checkpoint」で読み込みが失敗する。

GGUF に入っているのは transformer の重みだけなので、``gguf`` を事前量子化形式として登録し、
text encoder を BF16 のまま読むようにする。``vllm.general_plugins`` のエントリポイントとして
登録するので、エンジンのワーカープロセスでも読み込まれる。

Minimal patch so the Qwen-Image-2.1 text encoder is not GGUF-quantized.
"""

from __future__ import annotations


def register() -> None:
    """``gguf`` を vLLM-Omni の事前量子化形式に加える（冪等）。

    Raises:
        ImportError: vLLM-Omni が入っていない場合は何もせずに戻る（送出しない）。
    """
    try:
        from vllm_omni.quantization import component_config
    except ImportError:
        return
    if "gguf" not in component_config.PRE_QUANTIZED_METHODS:
        component_config.PRE_QUANTIZED_METHODS = component_config.PRE_QUANTIZED_METHODS | {"gguf"}
