"""Every non-voice sound in Stillscore is made here, from maths.

There are no sample files, so every bell, tone and sound bed is original and
can ship inside a paid app with no licence to track. Beds are built as
seamless 60-second loops (noise is shaped in the frequency domain, which makes
it circular), so a two-hour sleep session costs no more memory than a minute.
"""

from __future__ import annotations

from functools import lru_cache

import numpy as np

SR = 48000
LOOP_SECONDS = 60
BEDS = {
    "rain": "soft steady rain with light droplets",
    "ocean": "slow waves rolling in, about one every 10 seconds",
    "pink": "pink noise, an even and warm hush",
    "brown": "brown noise, deep and low like a distant rumble",
    "drone": "a warm harmonic pad that slowly breathes",
    "stream": "a small brook running over stones",
}


def db(x: float) -> float:
    return float(10 ** (x / 20))


def _rng(seed: int) -> np.random.Generator:
    return np.random.default_rng(seed)


def _shaped_noise(n: int, slope: float, rng: np.random.Generator, lo: float = 20.0, hi: float = 20000.0,
                  band: tuple[float, float, float] | None = None) -> np.ndarray:
    """Periodic noise with a 1/f**slope power spectrum, band-limited."""
    spec = rng.normal(size=n // 2 + 1) + 1j * rng.normal(size=n // 2 + 1)
    f = np.fft.rfftfreq(n, 1 / SR)
    f[0] = 1.0
    amp = 1.0 / f ** (slope / 2)
    amp[(f < lo) | (f > hi)] *= 0.0
    if band:  # gentle bump: (centre, width_octaves, gain_db)
        c, w, g = band
        oct_ = np.log2(np.maximum(f, 1) / c)
        amp *= 1 + (db(g) - 1) * np.exp(-0.5 * (oct_ / w) ** 2)
    x = np.fft.irfft(spec * amp, n)
    return (x / (np.sqrt(np.mean(x**2)) + 1e-12)).astype(np.float32)


def _stereo(a: np.ndarray, b: np.ndarray, common: np.ndarray, width: float = 0.35) -> np.ndarray:
    left = (1 - width) * common + width * a
    right = (1 - width) * common + width * b
    return np.stack([left, right], axis=1)


def _norm(x: np.ndarray) -> np.ndarray:
    return (x / (np.sqrt(np.mean(x**2)) + 1e-12)).astype(np.float32)


@lru_cache(maxsize=8)
def bed_loop(name: str, seed: int = 7) -> np.ndarray:
    """A seamless stereo loop at unit RMS, shape (LOOP_SECONDS*SR, 2)."""
    n = LOOP_SECONDS * SR
    rng = _rng(seed + sum(map(ord, name)))
    t = np.arange(n) / SR

    if name in ("pink", "brown"):
        slope = 1.0 if name == "pink" else 2.0
        lo = 20 if name == "pink" else 30
        hi = 16000 if name == "pink" else 4000
        c, a, b = (_shaped_noise(n, slope, rng, lo, hi) for _ in range(3))
        return _norm(_stereo(a, b, c, 0.3))

    if name == "rain":
        c, a, b = (_shaped_noise(n, 0.6, rng, 200, 14000, band=(2500, 1.2, 6)) for _ in range(3))
        hush = _stereo(a, b, c, 0.5)
        drops = np.zeros((n, 2), np.float32)
        k = np.arange(int(0.03 * SR)) / SR
        for _ in range(int(LOOP_SECONDS * 14)):
            pos = rng.integers(0, n)
            freq = rng.uniform(1800, 5200)
            amp = rng.uniform(0.3, 1.3)
            pan = rng.uniform(0.15, 0.85)
            d = amp * np.sin(2 * np.pi * freq * k * (1 - 0.6 * k / k[-1])) * np.exp(-k * rng.uniform(150, 320))
            idx = (pos + np.arange(len(k))) % n  # wrap: keeps the loop seamless
            drops[idx, 0] += (1 - pan) * d
            drops[idx, 1] += pan * d
        return _norm(hush + 0.55 * drops / (np.sqrt(np.mean(drops**2)) + 1e-12))

    if name == "ocean":
        c, a, b = (_shaped_noise(n, 1.6, rng, 40, 9000) for _ in range(3))
        body = _stereo(a, b, c, 0.4)
        foam_c, foam_a, foam_b = (_shaped_noise(n, 0.4, rng, 800, 12000) for _ in range(3))
        foam = _stereo(foam_a, foam_b, foam_c, 0.6)
        period = 10.0  # 6 waves per loop: integer, so the loop is seamless
        phase = 2 * np.pi * t / period
        swell = (0.5 - 0.5 * np.cos(phase)) ** 1.6
        wash = np.clip(np.sin(phase - 0.6), 0, 1) ** 3
        sl = 0.35 + 0.65 * swell[:, None]
        sr = 0.35 + 0.65 * (0.5 - 0.5 * np.cos(phase - 0.5))[:, None] ** 1.6
        mix = np.concatenate([body[:, :1] * sl, body[:, 1:] * sr], axis=1) + 0.45 * foam * wash[:, None]
        return _norm(mix)

    if name == "stream":
        c, a, b = (_shaped_noise(n, 0.8, rng, 300, 12000, band=(1400, 1.0, 5)) for _ in range(3))
        base = _stereo(a, b, c, 0.5)
        burble = np.zeros(n, np.float32)
        k = np.arange(int(0.06 * SR)) / SR
        for _ in range(int(LOOP_SECONDS * 22)):
            pos = rng.integers(0, n)
            f0 = rng.uniform(500, 1400)
            g = np.sin(2 * np.pi * f0 * k * (1 + 1.5 * k / k[-1])) * np.sin(np.pi * k / k[-1]) ** 2
            burble[(pos + np.arange(len(k))) % n] += rng.uniform(0.2, 1.0) * g
        flutter = 0.8 + 0.2 * np.sin(2 * np.pi * t * 0.5)  # 30 cycles per loop
        mix = base * flutter[:, None] + 0.5 * _norm(burble)[:, None]
        return _norm(mix)

    if name == "drone":
        # Frequencies are multiples of 1/60 Hz, so every partial completes whole
        # cycles in the loop. Two voices per note, slightly detuned, for warmth.
        notes = [(110.0, 1.0), (165.0, 0.55), (220.0, 0.6), (277.5, 0.22), (330.0, 0.3), (440.0, 0.12)]
        left = np.zeros(n)
        right = np.zeros(n)
        for i, (f, g) in enumerate(notes):
            lfo = 0.65 + 0.35 * np.sin(2 * np.pi * t / (60 / (i % 3 + 1)) + i)
            left += g * lfo * np.sin(2 * np.pi * (f - 0.1) * t + i)
            right += g * lfo * np.sin(2 * np.pi * (f + 0.1) * t + 2 * i)
        return _norm(np.stack([left, right], axis=1))

    raise ValueError(f"unknown sound bed '{name}' (choose: {', '.join(BEDS)}, or off)")


def bed_chunk(name: str, start: int, length: int) -> np.ndarray:
    loop = bed_loop(name)
    idx = (start + np.arange(length)) % len(loop)
    return loop[idx]


def binaural_chunk(start: int, length: int, carrier: float, beat: float) -> np.ndarray:
    """Left at `carrier`, right at `carrier + beat`. Headphones needed for the effect."""
    t = (start + np.arange(length)) / SR
    left = np.sin(2 * np.pi * carrier * t)
    right = np.sin(2 * np.pi * (carrier + beat) * t)
    return (np.stack([left, right], axis=1) * np.sqrt(2)).astype(np.float32)  # unit RMS


@lru_cache(maxsize=8)
def bell(kind: str = "bowl") -> np.ndarray:
    """A struck bell, mono, peak 1.0."""
    if kind == "chime":
        f0, ratios, decays, amps, length = 880.0, [1, 2.0, 3.01, 4.17, 5.43], [3.2, 2.2, 1.5, 1.0, 0.7], [1, 0.4, 0.3, 0.18, 0.1], 5.0
    elif kind == "soft":
        f0, ratios, decays, amps, length = 196.0, [1, 2.71, 5.15], [9, 5, 3], [1, 0.35, 0.12], 10.0
    else:  # singing bowl
        f0, ratios, decays, amps, length = 220.0, [1, 2.71, 5.15, 8.17], [9, 6, 3.5, 2.2], [1, 0.5, 0.25, 0.12], 11.0
    n = int(length * SR)
    t = np.arange(n) / SR
    x = np.zeros(n)
    for r, d, a in zip(ratios, decays, amps):
        f = f0 * r
        beat = 0.6 + 0.4 * r  # gently shimmering pairs
        x += a * np.exp(-t / d) * (np.sin(2 * np.pi * (f - beat / 2) * t) + np.sin(2 * np.pi * (f + beat / 2) * t))
    attack = np.minimum(1, t / (0.004 if kind == "chime" else 0.012))
    rng = _rng(3)
    strike = rng.normal(size=n) * np.exp(-t / 0.004) * (0.05 if kind == "soft" else 0.12)
    x = x * attack + strike
    fade = np.minimum(1, (length - t) / 1.0)
    x *= fade
    peak = np.max(np.abs(x)) + 1e-12
    return (x / peak).astype(np.float32)


def breath_tone(phase: str, seconds: float, low: float = 196.0, high: float = 294.0) -> np.ndarray | None:
    """A soft pacing tone: rises on the in-breath, stays on hold, falls on the out-breath."""
    if phase == "rest":
        return None
    n = int(round(seconds * SR))
    t = np.arange(n) / SR
    u = t / seconds
    if phase == "in":
        f = low + (high - low) * (0.5 - 0.5 * np.cos(np.pi * u))
        env = np.sin(np.pi * np.minimum(u * 1.0, 1)) ** 0.6 * 0.9 + 0.1 * u
    elif phase == "out":
        f = high - (high - low) * (0.5 - 0.5 * np.cos(np.pi * u))
        env = (1 - u) ** 0.8 * np.minimum(1, u / 0.08) * 0.95
    else:  # hold
        f = np.full(n, high)
        env = 0.55 + 0.05 * np.sin(2 * np.pi * 1.5 * t)
    edge = np.minimum(1, np.minimum(t, seconds - t) / 0.12)
    ph = 2 * np.pi * np.cumsum(f) / SR
    x = (np.sin(ph) + 0.25 * np.sin(2 * ph) + 0.08 * np.sin(3 * ph)) * env * edge
    return (x / 1.33).astype(np.float32)


def resample(x: np.ndarray, sr_in: int, sr_out: int = SR) -> np.ndarray:
    """Band-limited resample via FFT (clips are short, so this is exact and quick)."""
    if sr_in == sr_out or len(x) == 0:
        return x.astype(np.float32)
    n_out = int(round(len(x) * sr_out / sr_in))
    pad = int(0.05 * sr_in)  # pad to avoid wrap-around ringing at the edges
    xp = np.concatenate([np.zeros(pad, x.dtype), x, np.zeros(pad, x.dtype)])
    n_out_p = int(round(len(xp) * sr_out / sr_in))
    spec = np.fft.rfft(xp)
    want = n_out_p // 2 + 1
    if want > len(spec):
        spec = np.concatenate([spec, np.zeros(want - len(spec), spec.dtype)])
    else:
        spec = spec[:want]
    y = np.fft.irfft(spec, n_out_p) * (n_out_p / len(xp))
    off = int(round(pad * sr_out / sr_in))
    return y[off:off + n_out].astype(np.float32)
