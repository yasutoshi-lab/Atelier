"""動画（MiniMax-H3）に送るプロンプトを、公式の構造化した形に組み立てる（#165）。

MiniMax-H3 は、公式の前処理（H3-Context-IR、非公開）が書き直した次の形を前提にしている
（GGUF リポジトリの docs/VIDEO_PROMPT_WRITING_GUIDE_base_en.md）:

    integrated_multimodal_description: [Shot 1] 映像（台詞は <d>[言語] …</d>）
    overall_soundscape: 環境音・効果音
    non_diegetic_music: BGM（無ければ N/A）

自由な文をそのまま渡すと、モデルが文を「話す内容」として読み上げ、意味の通らない声が入った
（日本語で 3/3 本。構造化すれば、中身が日本語のままでも声は入らなかった。
bench の h3v の notes.md）。
中身は日本語のままでよいので、翻訳はしない。
"""

from __future__ import annotations

import re
from dataclasses import asdict, dataclass

MAX_FIELD = 2000
# 公式の形をすでに書いた文は、そのまま送る
_STRUCTURED = re.compile(r"^\s*integrated_multimodal_description\s*:", re.IGNORECASE | re.MULTILINE)
_JAPANESE = re.compile(r"[぀-ヿ㐀-鿿]")
DEFAULT_SOUND = "Natural ambient sounds that match the scene."
DEFAULT_SPEAKER = "The person on screen"


@dataclass(frozen=True)
class VideoPrompt:
    """利用者が入れた欄（ジョブの params.video_prompt に残し、やり直し・延長で欄に戻す）。"""

    visual: str
    sound: str = ""
    music: str = ""
    dialogue: str = ""
    speaker: str = ""

    @classmethod
    def from_params(cls, data: object) -> VideoPrompt | None:
        if not isinstance(data, dict):
            return None
        keys = ("visual", "sound", "music", "dialogue", "speaker")
        return cls(**{k: str(data.get(k) or "") for k in keys})

    def to_params(self) -> dict[str, str]:
        return asdict(self)

    @property
    def raw(self) -> bool:
        """公式の形をすでに書いた文か（そのまま送る）。"""
        return bool(_STRUCTURED.search(self.visual))

    def build(self) -> str:
        if self.raw:
            return self.visual.strip()
        desc = " ".join(self.visual.split())
        if not desc.startswith("[Shot"):
            desc = f"[Shot 1] {desc}"
        speaker = " ".join(self.speaker.split()) or DEFAULT_SPEAKER
        for line in (ln.strip() for ln in self.dialogue.splitlines()):
            if line:
                lang = "Japanese" if _JAPANESE.search(line) else "English"
                desc += f" {speaker} (S1) says: <d>[{lang}] {line}</d>"
        sound = " ".join(self.sound.split()) or DEFAULT_SOUND
        music = " ".join(self.music.split()) or "N/A"
        return (
            f"integrated_multimodal_description: {desc}\n\n"
            f"overall_soundscape: {sound}\n\n"
            f"non_diegetic_music: {music}"
        )
