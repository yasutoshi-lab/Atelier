"""MiniMax-H3 の動画の延長（#163）を、vLLM-Omni の /v1/videos で試す。

使い方: extend.py <vLLM の URL> <出力ディレクトリ> <手順...>

手順（前の手順の動画 id は <出力ディレクトリ>/state.json に残す）:
- base: 元の動画（文字から、864×480・107 フレーム）
- cont: base の続き（`extra_params.continue_from`。新しい部分 102 フレーム）
- chain: cont の続き（3 本目）
- prompt: base の続きを、展開を変えたプロンプトで
- lastframe: base の最後のフレームを先頭のフレームにして作り直す（continue_from を使わない方法）
- long: base の続きを 153 フレーム（重なりを足して 175 フレーム。16 GB の GPU の上限に近い）
- deleted: 作った動画を DELETE してから continue_from に渡す（失敗のしかた）
- unknown: 存在しない id を continue_from に渡す
"""

import io
import json
import sys
import time
from pathlib import Path

import av
import requests

URL, OUT = sys.argv[1], Path(sys.argv[2])
STEPS = sys.argv[3:]
OUT.mkdir(parents=True, exist_ok=True)
MODEL = "MiniMaxAI/MiniMax-H3"
W, H = 864, 480
P1 = (
    "A red vintage car drives along a winding coastal road at sunset, the camera tracking it from the side. "
    "Waves crash against the rocks below. The engine hums and seagulls cry."
)
P2 = (
    "The red vintage car continues along the coastal road at sunset, the camera still tracking it from the side. "
    "Waves crash against the rocks below. The engine hums and seagulls cry."
)
P3 = (
    "The red vintage car slows down and stops at a scenic overlook at sunset; the driver steps out and looks at the sea. "
    "Waves crash below, the engine ticks as it cools."
)
STATE = OUT / "state.json"
state = json.loads(STATE.read_text()) if STATE.exists() else {}


def log(*a):
    print(time.strftime("%H:%M:%S"), *a, flush=True)


def create(prompt, frames, seed, extra, image=None):
    data = {
        "model": MODEL,
        "prompt": prompt,
        "width": str(W),
        "height": str(H),
        "num_frames": str(frames),
        "fps": "24",
        "num_inference_steps": "20",
        "guidance_scale": "1.0",
        "seed": str(seed),
        "extra_params": json.dumps({"generator_device": "cpu", **extra}),
    }
    files = {"input_reference": ("first.png", image, "image/png")} if image else None
    r = requests.post(f"{URL}/v1/videos", data=data, files=files, timeout=60)
    if r.status_code >= 400:
        return None, f"{r.status_code} {r.text[:400]}"
    return r.json()["id"], None


def wait(vid):
    t0 = time.time()
    while True:
        j = requests.get(f"{URL}/v1/videos/{vid}", timeout=30).json()
        if j["status"] in ("completed", "failed"):
            return j, time.time() - t0
        time.sleep(5)


def run(name, prompt, frames, seed, extra, image=None):
    vid, err = create(prompt, frames, seed, extra, image)
    if err:
        log(name, "REJECTED", err)
        return None
    j, sec = wait(vid)
    if j["status"] != "completed":
        log(name, "FAILED", json.dumps(j.get("error"))[:400])
        return None
    b = requests.get(f"{URL}/v1/videos/{vid}/content", timeout=120).content
    p = OUT / f"{name}.mp4"
    p.write_bytes(b)
    c = av.open(str(p))
    v = c.streams.video[0]
    log(
        name,
        "done",
        f"{sec:.1f}s",
        f"{v.width}x{v.height}",
        f"frames={v.frames}",
        f"dur={float(c.duration / 1e6):.3f}s",
        "audio" if c.streams.audio else "noaudio",
        vid,
    )
    state[name] = vid
    STATE.write_text(json.dumps(state, indent=1))
    return vid


def last_frame_png(path):
    c = av.open(str(path))
    last = None
    for f in c.decode(video=0):
        last = f
    buf = io.BytesIO()
    last.to_image().save(buf, "PNG")
    return buf.getvalue()


for step in STEPS:
    if step == "base":
        run("a", P1, 107, 42, {"aspect_ratio": "16:9"})
    elif step == "cont":  # a の続き（同じプロンプトの続き）
        run("a_b", P2, 102, 43, {"aspect_ratio": "16:9", "continue_from": state["a"]})
    elif step == "chain":  # 続きの続き
        run(
            "a_b_c",
            P2,
            102,
            44,
            {"aspect_ratio": "16:9", "continue_from": state["a_b"]},
        )
    elif step == "prompt":  # 展開を変えた続き
        run("a_p3", P3, 102, 45, {"aspect_ratio": "16:9", "continue_from": state["a"]})
    elif step == "lastframe":  # B: a の最後のフレームを先頭のフレームにして作り直す
        run("a_lf", P2, 107, 43, {}, image=last_frame_png(OUT / "a.mp4"))
    elif step == "long":  # 16GB の上限に近い延長（153 フレーム＝窓 175）
        run(
            "a_long", P2, 153, 46, {"aspect_ratio": "16:9", "continue_from": state["a"]}
        )
    elif step == "deleted":  # DELETE したあとの続き
        vid = run("tmp", P1, 107, 7, {"aspect_ratio": "16:9"})
        log("delete", requests.delete(f"{URL}/v1/videos/{vid}", timeout=30).status_code)
        run("tmp_cont", P2, 102, 8, {"aspect_ratio": "16:9", "continue_from": vid})
    elif step == "unknown":
        run(
            "unknown",
            P2,
            102,
            8,
            {"aspect_ratio": "16:9", "continue_from": "video_gen_doesnotexist"},
        )
