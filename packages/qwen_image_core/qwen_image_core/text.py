"""プロンプトの文字種の判定。"""

from __future__ import annotations

import re

JAPANESE_CHARS = re.compile(r"[\u3040-\u30ff\u3400-\u4dbf\u4e00-\u9fff\uff66-\uff9f]")


def has_japanese(text: str) -> bool:
    """ひらがな・カタカナ・漢字を含むか（翻訳の向きを決めるのに使う）。"""
    return bool(JAPANESE_CHARS.search(text))
