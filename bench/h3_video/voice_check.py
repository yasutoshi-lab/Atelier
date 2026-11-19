"""動画の音声に声（ナレーション・台詞）が入っているかを測る（#165）。

使い方: voice_check.py <出力 JSON> <mp4>...   # 解析用の環境（torch・demucs・faster-whisper・silero-vad）で動かす

1 本ごとに:
- whisper: faster-whisper（large-v3）の書き起こし。no_speech_prob（声が無い確率）の平均と、文字数・言語
- vad_s: Silero VAD で声と判定した秒数（全体の音声で）
- vocals_db: Demucs（htdemucs）で分けた声の成分の RMS の、全体に対する比（dB。小さいほど声が少ない）
- rest_db: 声の成分を除いた音の RMS の、全体に対する比（dB。小さいと、除いたあとに残る音が小さい）
- removed: 声の成分を除いた音（drums＋bass＋other）での whisper・VAD（生成後に声を除く方法の効果）。
  除いた音は <mp4 の名前>.novocals.wav に書く

エンジン音を声と取り違えることがあるので、1 つの指標でなく、組み合わせて見る。
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import av
import numpy as np
import torch

SR = 16000


def load_audio(path: Path, rate: int, mono: bool) -> np.ndarray:
    resampler = av.AudioResampler(format="fltp", layout="mono" if mono else "stereo", rate=rate)
    chunks = []
    with av.open(str(path)) as c:
        for frame in c.decode(audio=0):
            chunks.extend(f.to_ndarray() for f in resampler.resample(frame))
    chunks.extend(f.to_ndarray() for f in resampler.resample(None))
    return np.concatenate(chunks, axis=1).astype(np.float32)


def rms(x: np.ndarray) -> float:
    return float(np.sqrt(np.mean(np.square(x)) + 1e-12))


class Checker:
    def __init__(self) -> None:
        from demucs.pretrained import get_model
        from faster_whisper import WhisperModel
        from silero_vad import load_silero_vad

        self.whisper = WhisperModel("large-v3", device="cuda", compute_type="float16")
        self.vad = load_silero_vad()
        self.demucs = get_model("htdemucs").cuda().eval()

    def speech(self, mono16k: np.ndarray) -> dict:
        from silero_vad import get_speech_timestamps

        segs, info = self.whisper.transcribe(mono16k, beam_size=5, vad_filter=False, condition_on_previous_text=False)
        segs = list(segs)
        text = "".join(s.text for s in segs).strip()
        ts = get_speech_timestamps(torch.from_numpy(mono16k), self.vad, sampling_rate=SR)
        return {
            "text": text,
            "chars": len(text),
            "lang": info.language,
            "lang_p": round(info.language_probability, 3),
            "no_speech": round(float(np.mean([s.no_speech_prob for s in segs])) if segs else 1.0, 3),
            "vad_s": round(sum(t["end"] - t["start"] for t in ts) / SR, 2),
        }

    def separate(self, path: Path) -> tuple[np.ndarray, np.ndarray, int]:
        from demucs.apply import apply_model

        rate = self.demucs.samplerate
        wav = torch.from_numpy(load_audio(path, rate, mono=False)).cuda()
        ref = wav.mean(0)
        with torch.no_grad():
            out = apply_model(self.demucs, ((wav - ref.mean()) / ref.std())[None], device="cuda")[0]
        out = out * ref.std() + ref.mean()
        names = self.demucs.sources
        vocals = out[names.index("vocals")].cpu().numpy()
        rest = sum(out[i] for i, n in enumerate(names) if n != "vocals").cpu().numpy()
        return vocals, rest, rate

    def check(self, path: Path) -> dict:
        import soundfile as sf

        mono = load_audio(path, SR, mono=True)[0]
        res = {"file": path.name, **self.speech(mono)}
        vocals, rest, rate = self.separate(path)
        res["vocals_db"] = round(20 * np.log10(rms(vocals) / max(rms(vocals + rest), 1e-9)), 1)
        # 声を除いた音の大きさ（元の全体に対する dB）と、元の全体の大きさ（dBFS）
        res["rest_db"] = round(20 * np.log10(rms(rest) / max(rms(vocals + rest), 1e-9)), 1)
        res["level_dbfs"] = round(20 * np.log10(max(rms(vocals + rest), 1e-9)), 1)
        wav = path.with_suffix(".novocals.wav")
        sf.write(wav, rest.T, rate)
        rest16 = load_audio(wav, SR, mono=True)[0]
        res["removed"] = self.speech(rest16)
        return res


def main() -> None:
    out, *paths = sys.argv[1:]
    checker = Checker()
    results = []
    for p in paths:
        r = checker.check(Path(p))
        results.append(r)
        rm = r["removed"]
        print(
            f"{r['file']}: vocals {r['vocals_db']} dB, rest {r['rest_db']} dB, vad {r['vad_s']} s, no_speech {r['no_speech']}, "
            f"{r['lang']}({r['lang_p']}) {r['text'][:60]!r} | 除いた後: vad {rm['vad_s']} s, "
            f"no_speech {rm['no_speech']}, {rm['text'][:40]!r}",
            flush=True,
        )
    Path(out).write_text(json.dumps(results, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
