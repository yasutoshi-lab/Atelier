"""MiniMax-H3 の動画を後ろにつなぎ、つなぎ目の差を測る（#163）。

使い方: seam.py <出力.mp4> <入力1.mp4> <入力2.mp4> [...]

- 映像は再エンコードせずに写す（vLLM-Omni の出力は H.264 の Constrained Baseline で、B フレームが無い）。
  音声は AAC の先頭の前置き（1024 サンプル）があるので、PCM に戻してつなぎ、AAC にし直す
- 映像: 隣り合うフレームの差（画素の差の絶対値の平均、0〜255）を、つなぎ目と前後・全体で比べる
- 音声: つなぎ目の前後 64 サンプルの、隣り合うサンプルの差の最大（プツッという音の目安）と、10 ms ごとの RMS
"""

import sys
import time

import av
import numpy as np


def concat(out_path, paths):
    """映像は再エンコードせずに写し、音声は PCM に戻してつなぎ、AAC にし直す。"""
    t0 = time.time()
    ins = [av.open(p) for p in paths]
    vin0 = ins[0].streams.video[0]
    a0 = ins[0].streams.audio[0] if ins[0].streams.audio else None
    pcm = []
    if a0 is not None:
        for c in ins:
            pcm.extend(f.to_ndarray() for f in c.decode(audio=0))
            c.seek(0)
    out = av.open(out_path, "w", format="mp4")
    vout = out.add_stream_from_template(vin0)
    aout = (
        out.add_stream("aac", rate=a0.rate, layout=a0.layout.name)
        if a0 is not None
        else None
    )
    v_off = 0
    for c in ins:
        vs = c.streams.video[0]
        assert vs.codec_context.extradata == vin0.codec_context.extradata, (
            "SPS/PPS が違う"
        )
        assert vs.time_base == vin0.time_base
        v_end = 0
        for pkt in c.demux(vs):
            if pkt.dts is None:
                continue
            pkt.pts += v_off
            pkt.dts += v_off
            v_end = max(v_end, pkt.pts + (pkt.duration or 0))
            pkt.stream = vout
            out.mux(pkt)
        v_off = v_end
    if aout is not None:
        data = np.concatenate(pcm, axis=1)  # fltp: [ch, n]
        fr = av.AudioFrame.from_ndarray(
            data, format=a0.format.name, layout=a0.layout.name
        )
        fr.sample_rate = a0.rate
        fr.pts = 0
        for pkt in aout.encode(fr):
            out.mux(pkt)
        for pkt in aout.encode(None):
            out.mux(pkt)
    out.close()
    for c in ins:
        c.close()
    return time.time() - t0


def frames(path):
    with av.open(path) as c:
        return [
            f.to_ndarray(format="rgb24").astype(np.float32) for f in c.decode(video=0)
        ]


def audio(path):
    with av.open(path) as c:
        if not c.streams.audio:
            return None, None
        chunks = [f.to_ndarray() for f in c.decode(audio=0)]
        rate = c.streams.audio[0].rate
    return np.concatenate(chunks, axis=1), rate


out, paths = sys.argv[1], sys.argv[2:]
sec = concat(out, paths)
with av.open(out) as c:
    v = c.streams.video[0]
    print(f"concat {sec:.2f}s -> {out} frames={v.frames} dur={c.duration / 1e6:.3f}s")
fs = frames(out)
diffs = np.array([np.abs(fs[i + 1] - fs[i]).mean() for i in range(len(fs) - 1)])
bounds = []
n = 0
for p in paths[:-1]:
    with av.open(p) as c:
        n += sum(1 for _ in c.decode(video=0))
    bounds.append(n - 1)
print(
    f"decoded frames={len(fs)} inter-frame diff median={np.median(diffs):.2f} p95={np.percentile(diffs, 95):.2f} max={diffs.max():.2f}"
)
for b in bounds:
    print(
        f"  seam after frame {b}: diff={diffs[b]:.2f} (neighbors {diffs[b - 2]:.2f} {diffs[b - 1]:.2f} | {diffs[b + 1]:.2f} {diffs[b + 2]:.2f})"
    )
a, rate = audio(out)
if a is not None:
    mono = a.mean(axis=0)
    win = rate // 100  # 10ms
    rms = np.sqrt(np.convolve(mono**2, np.ones(win) / win, mode="same"))
    t_seams = []
    t = 0.0
    for p in paths[:-1]:
        with av.open(p) as c:
            t += float(c.streams.audio[0].duration * c.streams.audio[0].time_base)
        t_seams.append(t)
    print(
        f"audio rate={rate} len={len(mono) / rate:.3f}s rms median={np.median(rms):.4f}"
    )
    for t in t_seams:
        i = int(t * rate)
        jump = np.abs(np.diff(mono[i - 64 : i + 64])).max()
        typical = np.percentile(np.abs(np.diff(mono)), 99.9)
        print(
            f"  audio seam {t:.3f}s: rms before={rms[i - win * 3]:.4f} at={rms[i]:.4f} after={rms[i + win * 3]:.4f} sample-jump={jump:.4f} (p99.9 {typical:.4f})"
        )
