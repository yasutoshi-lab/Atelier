"""動画（mp4）を後ろにつなぐ（動画の延長。#163）。

- 映像: vLLM-Omni の出力（H.264・B フレームなし）は、同じ設定（SPS/PPS・time_base・大きさ）なら
  再エンコードせずにパケットを写す。設定が違えば、全部を復号して H.264 にし直す
- 音声: AAC は各ファイルの先頭に前置き（1024 サンプル）があり、そのまま写すと時刻が重なるので、
  PCM に戻してつなぎ、AAC にし直す。つなぎ目の前後 `FADE_SECONDS` をフェードでならす
  （続きの音声は別に復号されるので、つなぎ目で小さな飛びが出ることがある）
- 音声の長さは映像とわずかに違う（MiniMax-H3 は 25 ms 単位）。continue_from の続きの音声は
  通しの時間軸の続きから始まるので、そのまま後ろにつなぐ
  （ずれはたまらない。bench の h3v の notes.md）
"""

from __future__ import annotations

import io
from dataclasses import dataclass

import numpy as np

FADE_SECONDS = 0.005


@dataclass
class _Part:
    data: bytes
    container: object
    video: object
    audio: object | None


def _same_video(a, b) -> bool:
    ca, cb = a.codec_context, b.codec_context
    return (
        ca.name == cb.name
        and ca.extradata == cb.extradata
        and a.time_base == b.time_base
        and (ca.width, ca.height) == (cb.width, cb.height)
    )


def _video_duration(stream) -> float:
    if stream.duration is not None and stream.time_base is not None:
        return float(stream.duration * stream.time_base)
    if stream.frames and stream.average_rate:
        return float(stream.frames / stream.average_rate)
    return 0.0


def _read_audio(part: _Part, rate: int, layout: str) -> np.ndarray:
    """1 本の音声を、そろえた形式（fltp・`rate`・`layout`）の [ch, n] にする。

    音声が無ければ、映像の長さの無音にする。
    """
    import av

    channels = len(av.AudioLayout(layout).channels)
    if part.audio is None:
        return np.zeros((channels, round(_video_duration(part.video) * rate)), dtype=np.float32)
    resampler = av.AudioResampler(format="fltp", layout=layout, rate=rate)
    chunks: list[np.ndarray] = []
    # seek(0) で巻き戻すと先頭のパケットが飛ぶ（32 ms 欠けた）ので、開き直す
    with av.open(io.BytesIO(part.data)) as c:
        for frame in c.decode(c.streams.audio[0]):
            for out in resampler.resample(frame):
                chunks.append(out.to_ndarray())
    for out in resampler.resample(None):
        chunks.append(out.to_ndarray())
    if not chunks:
        return np.zeros((channels, 0), dtype=np.float32)
    return np.concatenate(chunks, axis=1).astype(np.float32, copy=False)


def _fade_seam(pcm: np.ndarray, at: int, width: int) -> None:
    """`at` の前を下げて後ろを上げる（その場で書き換える）。"""
    n = pcm.shape[1]
    w = min(width, at, n - at)
    if w <= 0:
        return
    ramp = np.linspace(1.0, 0.0, w, endpoint=False, dtype=np.float32)
    pcm[:, at - w : at] *= ramp
    pcm[:, at : at + w] *= ramp[::-1]


def concat_mp4(parts: list[bytes]) -> bytes:
    """mp4 を順に後ろへつないだ 1 本の mp4（映像＋音声）を返す。

    Raises:
        ValueError: 映像が無い・開けない。
    """
    import av

    if not parts:
        raise ValueError("つなぐ動画がありません")
    opened: list[_Part] = []
    try:
        for data in parts:
            try:
                c = av.open(io.BytesIO(data))
            except Exception as e:  # noqa: BLE001  av は形式ごとに別の例外を出す
                raise ValueError(f"動画として開けません（{type(e).__name__}）") from None
            if not c.streams.video:
                c.close()
                raise ValueError("映像がありません")
            opened.append(
                _Part(data, c, c.streams.video[0], c.streams.audio[0] if c.streams.audio else None)
            )
        return _concat(opened)
    finally:
        for p in opened:
            p.container.close()


def _concat(parts: list[_Part]) -> bytes:
    import av

    first = parts[0]
    audio_src = next((p.audio for p in parts if p.audio is not None), None)
    pcm: np.ndarray | None = None
    rate, layout = 0, ""
    if audio_src is not None:
        rate, layout = audio_src.rate, audio_src.layout.name
        chunks, seams, pos = [], [], 0
        for i, p in enumerate(parts):
            a = _read_audio(p, rate, layout)
            if i:
                seams.append(pos)
            chunks.append(a)
            pos += a.shape[1]
        pcm = np.concatenate(chunks, axis=1)
        # AAC のフレームの端数を埋めた無音が、つなぐたびにたまらないよう、映像より長い分は切る
        pcm = pcm[:, : round(sum(_video_duration(p.video) for p in parts) * rate)]
        for at in seams:
            _fade_seam(pcm, at, round(FADE_SECONDS * rate))

    buf = io.BytesIO()
    copy = all(_same_video(first.video, p.video) for p in parts[1:])
    with av.open(buf, "w", format="mp4") as out:
        if copy:
            vout = out.add_stream_from_template(first.video)
        else:
            vout = out.add_stream("libx264", rate=first.video.average_rate or 24)
            vout.width, vout.height = (
                first.video.codec_context.width,
                first.video.codec_context.height,
            )
            vout.pix_fmt = "yuv420p"
        aout = out.add_stream("aac", rate=rate, layout=layout) if pcm is not None else None
        if copy:
            offset = 0
            for p in parts:
                end = 0
                for pkt in p.container.demux(p.video):
                    if pkt.dts is None:
                        continue
                    pkt.pts += offset
                    pkt.dts += offset
                    end = max(end, pkt.pts + (pkt.duration or 0))
                    pkt.stream = vout
                    out.mux(pkt)
                offset = end
        else:
            index = 0
            for p in parts:
                for frame in p.container.decode(p.video):
                    frame = frame.reformat(vout.width, vout.height, "yuv420p")
                    frame.pts = index
                    frame.time_base = vout.codec_context.time_base
                    index += 1
                    for pkt in vout.encode(frame):
                        out.mux(pkt)
            for pkt in vout.encode():
                out.mux(pkt)
        if aout is not None and pcm is not None:
            _encode_audio(out, aout, pcm, rate, layout)
    return buf.getvalue()


def _encode_audio(out, stream, pcm: np.ndarray, rate: int, layout: str) -> None:
    """AAC のフレームの大きさ（1024 サンプル）に分けて渡す。最後の端数は無音で埋める
    （1 つの大きなフレームで渡すと、終わりが欠けて、つなぐたびに短くなった）。"""
    import av

    size = stream.codec_context.frame_size or 1024
    n = pcm.shape[1]
    total = -(-n // size) * size
    if total > n:
        pcm = np.pad(pcm, ((0, 0), (0, total - n)))
    for start in range(0, total, size):
        frame = av.AudioFrame.from_ndarray(
            np.ascontiguousarray(pcm[:, start : start + size]), format="fltp", layout=layout
        )
        frame.sample_rate = rate
        frame.pts = start
        for pkt in stream.encode(frame):
            out.mux(pkt)
    for pkt in stream.encode(None):
        out.mux(pkt)


def last_frame_png(data: bytes) -> bytes:
    """動画の最後のフレームを PNG にする（continue_from が使えないときの延長の先頭のフレーム）。

    Raises:
        ValueError: 開けない・映像が無い。
    """
    import av

    last = None
    try:
        with av.open(io.BytesIO(data)) as c:
            if not c.streams.video:
                raise ValueError("映像がありません")
            for frame in c.decode(c.streams.video[0]):
                last = frame
    except ValueError:
        raise
    except Exception as e:  # noqa: BLE001
        raise ValueError(f"動画として開けません（{type(e).__name__}）") from None
    if last is None:
        raise ValueError("フレームがありません")
    buf = io.BytesIO()
    last.to_image().save(buf, format="PNG")
    return buf.getvalue()


def strip_audio(data: bytes) -> bytes:
    """音声を外した mp4（映像は再エンコードせずに写す。「音声なしで保存」。#165）。

    Raises:
        ValueError: 開けない・映像が無い。
    """
    import av

    buf = io.BytesIO()
    try:
        with av.open(io.BytesIO(data)) as src:
            if not src.streams.video:
                raise ValueError("映像がありません")
            vin = src.streams.video[0]
            with av.open(buf, "w", format="mp4") as out:
                vout = out.add_stream_from_template(vin)
                for pkt in src.demux(vin):
                    if pkt.dts is None:
                        continue
                    pkt.stream = vout
                    out.mux(pkt)
    except ValueError:
        raise
    except Exception as e:  # noqa: BLE001
        raise ValueError(f"動画として開けません（{type(e).__name__}）") from None
    return buf.getvalue()
