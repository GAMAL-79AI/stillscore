"""Mix a timeline into a stereo WAV, one block at a time.

Working in 30-second blocks keeps memory flat, so long sleep sessions are as
easy as short ones. The sound bed dips under the voice ("ducking") using the
exact speech times from the timeline, not a guess from the audio.
"""

from __future__ import annotations

from pathlib import Path

import numpy as np
import soundfile as sf

from .sounds import SR, bed_chunk, binaural_chunk, db
from .timeline import VOICE_RMS_DB, Timeline

BLOCK = 30 * SR
ATTACK = int(0.35 * SR)
RELEASE = int(1.2 * SR)
XFADE = int(3.0 * SR)
PEAK_BINS = 1000


def _merge(intervals: list[tuple[int, int]], gap: int) -> list[tuple[int, int]]:
    out: list[list[int]] = []
    for s, e in sorted(intervals):
        if out and s - out[-1][1] <= gap:
            out[-1][1] = max(out[-1][1], e)
        else:
            out.append([s, e])
    return [(s, e) for s, e in out]


def duck_curve(speech: list[tuple[int, int]], b0: int, n: int) -> np.ndarray:
    """1.0 where the voice speaks, easing in before and out after; 0 elsewhere."""
    t = b0 + np.arange(n)
    d = np.zeros(n, np.float32)
    for s, e in speech:
        if e + RELEASE < b0 or s - ATTACK > b0 + n:
            continue
        rise = np.clip((t - (s - ATTACK)) / ATTACK, 0, 1)
        fall = np.clip(((e + RELEASE) - t) / RELEASE, 0, 1)
        np.maximum(d, np.minimum(rise, fall), out=d)
    # ease the ramps
    return (0.5 - 0.5 * np.cos(np.pi * d)).astype(np.float32)


def _segment_env(t: np.ndarray, s: int, e: int, length: int, lead_in: int, tail_fade: int) -> np.ndarray:
    fi = max(1, lead_in if s == 0 else XFADE)
    if e >= length:
        fo_start, fo_len = length - tail_fade, max(1, tail_fade)
    else:
        fo_start, fo_len = e, XFADE
    up = np.clip((t - s) / fi, 0, 1)
    down = np.clip((fo_start + fo_len - t) / fo_len, 0, 1)
    env = np.sqrt(np.minimum(up, down))
    env[t < s] = 0
    return env.astype(np.float32)


def render_wav(tl: Timeline, out: Path, progress=None) -> dict:
    meta = tl.meta
    voice_ref = db(VOICE_RMS_DB)
    bed_gain = voice_ref * db(float(meta["bed_level"]))
    duck = db(-abs(float(meta["duck"])))
    beat = float(meta["binaural"])
    bin_gain = voice_ref * db(float(meta["binaural_level"]))
    lead_in = int(float(meta["lead_in"]) * SR)
    tail_fade = int(min(max(float(meta["tail"]), 1.0), 8.0) * SR)
    speech = _merge(tl.speech, ATTACK + RELEASE)
    clips = sorted(tl.clips, key=lambda c: c.start)
    length = tl.length

    peaks = np.zeros(PEAK_BINS, np.float32)

    with sf.SoundFile(str(out), "w", samplerate=SR, channels=2, subtype="FLOAT") as f:
        for b0 in range(0, length, BLOCK):
            n = min(BLOCK, length - b0)
            t = b0 + np.arange(n)
            mix = np.zeros((n, 2), np.float32)

            for c in clips:
                if c.start >= b0 + n:
                    break
                if c.end <= b0:
                    continue
                a0, a1 = max(c.start, b0), min(c.end, b0 + n)
                seg = c.audio[a0 - c.start:a1 - c.start] * db(c.gain_db)
                mix[a0 - b0:a1 - b0] += seg[:, None]

            if tl.bed_segments or beat > 0:
                g = 1 - duck_curve(speech, b0, n) * (1 - duck)
                for name, s, e in tl.bed_segments:
                    hi = e + XFADE if e < length else length
                    if s >= b0 + n or hi <= b0:
                        continue
                    env = _segment_env(t, s, e, length, lead_in, tail_fade)
                    mix += bed_chunk(name, b0, n) * (bed_gain * env * g)[:, None]
                if beat > 0:
                    env = _segment_env(t, 0, length, length, lead_in, tail_fade)
                    mix += binaural_chunk(b0, n, float(meta["binaural_carrier"]), beat) * (bin_gain * env)[:, None]

            # a gentle master fade so nothing clicks at either end
            edge = np.clip(np.minimum(t, length - t) / (0.05 * SR), 0, 1).astype(np.float32)
            mix *= edge[:, None]
            f.write(mix)

            bins = np.minimum(t.astype(np.int64) * PEAK_BINS // max(1, length), PEAK_BINS - 1)
            np.maximum.at(peaks, bins, np.max(np.abs(mix), axis=1))
            if progress:
                progress(min(1.0, (b0 + n) / length))

    top = float(peaks.max()) or 1.0
    return {"peaks": [round(float(p) / top, 4) for p in peaks]}
