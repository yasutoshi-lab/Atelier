"""MiniMax-H3 の動画で、意図しない声（ナレーション・台詞）が入る条件を比べる（#165）。

使い方: audio_prompts.py <vLLM の URL> <出力ディレクトリ> gen [変種...]   # 変種ごとにシード 1〜3 で作る
        audio_prompts.py <vLLM の URL> <出力ディレクトリ> regen <元の変種> <音声のプロンプトの変種>
            # 元の変種の動画の映像を固定し（video_noise_mask=0）、音声だけを作り直す（audio_noise_mask=1）

- 864×480・107 フレーム（4.46 秒）・20 ステップ・CFG 1.0（アプリと同じ）
- 変種のプロンプトは PROMPTS。ja_free は利用者が実際に入れた文
"""

from __future__ import annotations

import json
import sys
import time
from pathlib import Path

import requests

MODEL = "MiniMaxAI/MiniMax-H3"
W, H, FRAMES = 864, 480, 107
SEEDS = (1, 2, 3)

_DESC_EN = (
    "Live-action, cinematic, night. A rider in a dark jacket and helmet speeds on a motorcycle through a "
    "neon-lit cyberpunk city street, the rain-slick asphalt reflecting pink and cyan signs. The camera tracks "
    "alongside at high speed as streaks of light blur past and the rider leans into a curve."
)
_SOUND_EN = (
    "A motorcycle engine roars at high revs, rising and falling with gear shifts, while wind rushes past and "
    "the tires hiss on the wet asphalt."
)
_DESC_JA = (
    "実写、映画的、夜。暗いジャケットとヘルメットのライダーが、ネオンの光るサイバーパンクな街の通りをバイクで高速に走る。"
    "濡れた路面にピンクと水色の看板が映る。カメラは横から高速で並走し、光の筋が後ろへ流れ、ライダーはカーブで車体を傾ける。"
)
_SOUND_JA = "高回転のバイクのエンジン音が、シフトチェンジに合わせて上下し、風を切る音と、濡れた路面を走るタイヤの音が続く。"

PROMPTS = {
    # 利用者が実際に入れた文（日本語の自由な文）
    "ja_free": (
        "サイバーパンクな街並みをバイクにまたがって高速で走行し、疾走感溢れるイメージで\n\n"
        "音声はバイクの走行音だけでにしてください"
    ),
    "en_free": (
        "Riding a motorcycle at high speed through a cyberpunk cityscape, with an exhilarating sense of speed.\n\n"
        "For the audio, only the sound of the motorcycle running."
    ),
    "en_free_nov": (
        "Riding a motorcycle at high speed through a cyberpunk cityscape, with an exhilarating sense of speed.\n\n"
        "For the audio, only the sound of the motorcycle running. No dialogue, no narration, no voice."
    ),
    # 構造化と同じ中身を、項目に分けずに書いたもの（書式と中身の詳しさを分けるため）
    "en_detail": f"{_DESC_EN} {_SOUND_EN}",
    # 公式の書き方（VIDEO_PROMPT_WRITING_GUIDE_base_en.md）: 話す人がいなければ話者も <d> も書かない
    "en_struct": (
        f"integrated_multimodal_description: [Shot 1] {_DESC_EN}\n\n"
        f"overall_soundscape: {_SOUND_EN}\n\n"
        "non_diegetic_music: N/A"
    ),
    "ja_struct": (
        f"integrated_multimodal_description: [Shot 1] {_DESC_JA}\n\n"
        f"overall_soundscape: {_SOUND_JA}\n\n"
        "non_diegetic_music: N/A"
    ),
}


def log(*a: object) -> None:
    print(time.strftime("%H:%M:%S"), *a, flush=True)


def run(url: str, out: Path, name: str, prompt: str, seed: int, files=None, extra=None) -> None:
    data = {
        "model": MODEL,
        "prompt": prompt,
        "width": str(W),
        "height": str(H),
        "num_frames": str(FRAMES),
        "fps": "24",
        "num_inference_steps": "20",
        "guidance_scale": "1.0",
        "seed": str(seed),
        "extra_params": json.dumps({"generator_device": "cpu", "aspect_ratio": "16:9", **(extra or {})}),
    }
    t0 = time.time()
    r = requests.post(f"{url}/v1/videos", data=data, files=files, timeout=120)
    if r.status_code >= 400:
        log(name, "REJECTED", r.status_code, r.text[:400])
        return
    vid = r.json()["id"]
    while True:
        j = requests.get(f"{url}/v1/videos/{vid}", timeout=30).json()
        if j["status"] in ("completed", "failed"):
            break
        time.sleep(5)
    if j["status"] != "completed":
        log(name, "FAILED", json.dumps(j.get("error"))[:400])
        return
    (out / f"{name}.mp4").write_bytes(requests.get(f"{url}/v1/videos/{vid}/content", timeout=120).content)
    requests.delete(f"{url}/v1/videos/{vid}", timeout=30)
    log(name, "done", f"{time.time() - t0:.1f}s")


def main() -> None:
    url, out, mode, *rest = sys.argv[1:]
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    if mode == "gen":
        for variant in rest or list(PROMPTS):
            for seed in SEEDS:
                run(url, out, f"{variant}_s{seed}", PROMPTS[variant], seed)
    elif mode == "regen":
        src, audio_variant = rest
        for seed in SEEDS:
            path = out / f"{src}_s{seed}.mp4"
            files = {
                "source_video": (path.name, path.read_bytes(), "video/mp4"),
                "video_noise_mask": ("video_mask.json", b"0", "application/json"),
                "audio_noise_mask": ("audio_mask.json", b"1", "application/json"),
            }
            run(url, out, f"{src}_s{seed}__audio_{audio_variant}", PROMPTS[audio_variant], seed, files=files)
    else:
        raise SystemExit(f"unknown mode {mode}")


if __name__ == "__main__":
    main()
