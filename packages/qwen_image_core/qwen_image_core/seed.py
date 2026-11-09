"""生成のシード。"""

from __future__ import annotations

import random

SEED_MAX = 2**31 - 1


def pick_seed(base: int | None, offset: int) -> int:
    """1 枚分のシードを決める。

    Args:
        base: 最初のシード。None ならランダム。
        offset: 何枚目か（0 始まり）。指定シードに足す。

    Returns:
        int: この 1 枚のシード。
    """
    return base + offset if base is not None else random.randint(0, SEED_MAX)
