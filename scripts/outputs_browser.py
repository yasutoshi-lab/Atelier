"""``outputs/`` の過去の生成画像を一覧するための読み取り処理（Web UI の「履歴」タブ用）。

画像を直接置いているディレクトリを ``outputs/`` の下から探し、画像の一覧と ``history.jsonl`` の条件を返す。
読み取り専用で、ファイルの作成・削除はしない。パスはすべて ``outputs/`` の下に収まることを確かめてから使う
（``..`` やシンボリックリンクで外へ出るものは無視する）。

Read-only helpers to browse past generations under ``outputs/`` from the web UI.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path

IMAGE_SUFFIXES = {".png", ".jpg", ".jpeg", ".webp"}
# 一覧に出さないディレクトリ（参考画像のコピー置き場）
SKIP_DIR_NAMES = {"refs"}


@dataclass(frozen=True)
class OutputDir:
    """画像を含むディレクトリ 1 つ。"""

    rel: str  # outputs/ からの相対パス（一覧の値）
    count: int  # 直下の画像の枚数
    mtime: float  # 最後に更新された画像の時刻

    @property
    def label(self) -> str:
        return f"{self.rel}（{self.count} 枚）"


@dataclass
class ImageEntry:
    """画像 1 枚と、``history.jsonl`` にあればその条件。"""

    path: Path
    record: dict = field(default_factory=dict)


def inside(root: Path, path: Path) -> bool:
    """``path`` の実体が ``root`` の下にあるか（シンボリックリンクを解決して比べる）。

    Args:
        root: 基準のディレクトリ。
        path: 調べるパス。

    Returns:
        bool: 下にあれば True。``root`` 自身も True。
    """
    try:
        return path.resolve().is_relative_to(root.resolve())
    except OSError:
        return False


def _images_in(d: Path, root: Path) -> list[Path]:
    """ディレクトリ直下の画像（``root`` の外を指すリンクは除く）。"""
    try:
        return [
            p for p in d.iterdir() if p.suffix.lower() in IMAGE_SUFFIXES and p.is_file() and inside(root, p)
        ]
    except OSError:
        return []


def list_output_dirs(root: Path) -> list[OutputDir]:
    """``root`` の下で、画像を直接置いているディレクトリを新しい順に返す。

    ``refs/``（参考画像のコピー）と、``root`` の外を指すシンボリックリンクはたどらない。

    Args:
        root: ``outputs/`` のパス。

    Returns:
        list[OutputDir]: 最後に更新された画像の新しい順。
    """
    if not root.is_dir():
        return []
    found = []
    stack = [root]
    while stack:
        d = stack.pop()
        try:
            children = sorted(d.iterdir())
        except OSError:
            continue
        for c in children:
            if c.is_dir() and c.name not in SKIP_DIR_NAMES and not c.name.startswith(".") and inside(root, c):
                stack.append(c)
        imgs = _images_in(d, root) if d != root else []
        if imgs:
            mtime = max(p.stat().st_mtime for p in imgs)
            found.append(OutputDir(d.relative_to(root).as_posix(), len(imgs), mtime))
    return sorted(found, key=lambda o: o.mtime, reverse=True)


def resolve_dir(root: Path, rel: str | None) -> Path | None:
    """一覧で選んだ相対パスを、``root`` の下のディレクトリに直す。

    Args:
        root: ``outputs/`` のパス。
        rel: ``OutputDir.rel``。

    Returns:
        Path | None: ディレクトリ。空・存在しない・``root`` の外なら None。
    """
    if not rel:
        return None
    d = root / rel
    if not d.is_dir() or not inside(root, d) or d.resolve() == root.resolve():
        return None
    return d


def load_records(d: Path) -> dict[str, dict]:
    """``history.jsonl`` を読み、ファイル名ごとの条件を返す（壊れた行は飛ばす。同じ名前は後の行を使う）。

    Args:
        d: 生成画像のディレクトリ。

    Returns:
        dict[str, dict]: ``file`` をキーにした条件。``history.jsonl`` が無ければ空。
    """
    records: dict[str, dict] = {}
    try:
        lines = (d / "history.jsonl").read_text(encoding="utf-8").splitlines()
    except OSError:
        return records
    for line in lines:
        try:
            rec = json.loads(line)
        except ValueError:
            continue
        if isinstance(rec, dict) and isinstance(rec.get("file"), str):
            records[rec["file"]] = rec
    return records


def list_images(root: Path, rel: str | None) -> list[ImageEntry]:
    """選んだディレクトリの画像を、新しい順（更新時刻の降順、同じならファイル名の降順）で返す。

    Args:
        root: ``outputs/`` のパス。
        rel: ``OutputDir.rel``。

    Returns:
        list[ImageEntry]: 画像と条件。ディレクトリが不正なら空。
    """
    d = resolve_dir(root, rel)
    if d is None:
        return []
    records = load_records(d)
    imgs = sorted(_images_in(d, root), key=lambda p: (p.stat().st_mtime, p.name), reverse=True)
    return [ImageEntry(p, records.get(p.name, {})) for p in imgs]


def ref_paths(d: Path, root: Path, record: dict) -> list[Path]:
    """条件に残っている参考画像のコピー（``refs/``）のうち、今もあるものを渡した順に返す。

    Args:
        d: 生成画像のディレクトリ。
        root: ``outputs/`` のパス。
        record: ``history.jsonl`` の 1 行。

    Returns:
        list[Path]: 参考画像のパス。コピーが無いものは除く。
    """
    out = []
    for img in record.get("images") or []:
        saved = img.get("saved_as") if isinstance(img, dict) else None
        if not saved:
            continue
        p = d / saved
        if p.is_file() and inside(root, p):
            out.append(p)
    return out


def describe(entry: ImageEntry) -> str:
    """画像 1 枚の条件を Markdown にする（``history.jsonl`` に無ければファイル名だけ）。

    Args:
        entry: 画像と条件。

    Returns:
        str: 表示用の Markdown。
    """
    r = entry.record
    lines = [f"**{entry.path.name}**"]
    if not r:
        lines.append("（`history.jsonl` に条件がありません）")
        return "  \n".join(lines)

    def code(v: object) -> str:
        # 改行や ` を含むプロンプトでもコード表示が崩れないようにする
        return "`" + " ".join(str(v).replace("`", "'").split()) + "`" if str(v).strip() else "`（空白）`"

    rows = [
        ("プロンプト", r.get("prompt")),
        ("ネガティブプロンプト", r.get("negative_prompt")),
        ("シード", r.get("seed")),
        ("サイズ", r.get("size")),
        ("ステップ数", r.get("steps")),
        ("CFG", r.get("cfg_scale")),
        ("所要時間", f"{r['seconds']} 秒" if r.get("seconds") is not None else None),
        ("作成", r.get("created")),
    ]
    edit = r.get("edit") if isinstance(r.get("edit"), dict) else None
    if edit:
        # 「編集」タブで作った画像。プロンプトは定型文を足したものなので、利用者の指示を別に出す
        methods = {"whole": "全体", "mark": "赤い印"}
        rows[1:1] = [
            ("編集", methods.get(edit.get("method"), edit.get("method"))),
            ("編集の指示", edit.get("instruction")),
            ("元画像", Path(edit["source"]).name if edit.get("source") else None),
        ]
    for k, v in rows:
        if v is not None:
            lines.append(f"{k}: {code(v)}")
    for i, img in enumerate(r.get("images") or []):
        if isinstance(img, dict):
            lines.append(f"参考画像 {i + 1}: {code(img.get('name'))}（{img.get('size', '?')}）")
    return "  \n".join(lines)
