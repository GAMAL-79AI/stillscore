"""Voice engines.

Stillscore speaks through a local, open voice model. Nothing is sent to a
server and no API key is needed.

* ``kokoro``  - Kokoro-82M (Apache-2.0 weights) through kokoro-onnx. Default.
* ``preview`` - no model at all: a soft hum the length the words would take.
                Useful for checking timing, for tests and for CI.
"""

from __future__ import annotations

import os
import re
import sys
import urllib.request
from pathlib import Path

import numpy as np

MODEL_FILES = {
    "kokoro-v1.0.onnx": "https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.1/kokoro-v1.0.onnx",
    "voices-v1.0.bin": "https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.1/voices-v1.0.bin",
}

KOKORO_INFO = {
    "engine": "kokoro",
    "model": "Kokoro-82M v1.0 (ONNX)",
    "model_license": "Apache-2.0",
    "model_url": "https://huggingface.co/hexgrad/Kokoro-82M",
}

# A friendly subset, so `stillscore voices` is useful before setup.
SUGGESTED_VOICES = {
    "af_heart": "American English, warm female (default)",
    "af_bella": "American English, bright female",
    "af_nicole": "American English, soft close female",
    "af_sky": "American English, light female",
    "am_michael": "American English, calm male",
    "am_adam": "American English, deep male",
    "bf_emma": "British English, gentle female",
    "bm_george": "British English, low male",
    "ef_dora": "Spanish, female",
    "ff_siwis": "French, female",
    "if_sara": "Italian, female",
    "pf_dora": "Portuguese (BR), female",
    "hf_alpha": "Hindi, female",
    "jf_alpha": "Japanese, female",
    "zf_xiaoxiao": "Mandarin, female",
}


def models_dir() -> Path:
    env = os.environ.get("STILLSCORE_MODELS")
    if env:
        return Path(env).expanduser()
    return Path.home() / ".cache" / "stillscore" / "models"


def download_models(target: Path | None = None, quiet: bool = False) -> Path:
    target = target or models_dir()
    target.mkdir(parents=True, exist_ok=True)
    for name, url in MODEL_FILES.items():
        dest = target / name
        if dest.exists() and dest.stat().st_size > 1_000_000:
            if not quiet:
                print(f"  ok  {name} (already here)")
            continue
        if not quiet:
            print(f"  ... downloading {name}")
        tmp = dest.with_suffix(dest.suffix + ".part")
        with urllib.request.urlopen(url) as r, open(tmp, "wb") as f:  # noqa: S310 - fixed URLs
            total = int(r.headers.get("Content-Length") or 0)
            done = 0
            while True:
                chunk = r.read(1 << 20)
                if not chunk:
                    break
                f.write(chunk)
                done += len(chunk)
                if total and not quiet:
                    sys.stdout.write(f"\r      {done * 100 // total:3d}%  {done / 1e6:6.1f} MB")
                    sys.stdout.flush()
        tmp.replace(dest)
        if not quiet:
            print(f"\r  ok  {name}" + " " * 24)
    return target


_SENTENCE_RE = re.compile(r"(?<=[.!?…])\s+(?=[\"'“‘(\[]?[A-Z0-9À-ÖØ-Þ])")


def split_sentences(text: str) -> list[str]:
    parts = [p.strip() for p in _SENTENCE_RE.split(text.strip())]
    return [p for p in parts if p]


class Engine:
    name = "base"
    sample_rate = 24000

    def info(self, voice: str) -> dict:
        raise NotImplementedError

    def voices(self) -> list[str]:
        raise NotImplementedError

    def check_voice(self, voice: str) -> None:
        if voice not in self.voices():
            raise ValueError(f"unknown voice '{voice}'. Run `stillscore voices` to see the list.")

    def synth(self, text: str, voice: str, speed: float, lang: str) -> np.ndarray:
        raise NotImplementedError


class KokoroEngine(Engine):
    name = "kokoro"
    sample_rate = 24000

    def __init__(self, model_dir: Path | None = None):
        d = Path(model_dir) if model_dir else models_dir()
        model, voices = d / "kokoro-v1.0.onnx", d / "voices-v1.0.bin"
        if not model.exists() or not voices.exists():
            raise FileNotFoundError(
                f"Kokoro voice files aren't in {d} yet. Run `stillscore setup` once "
                "(about 350 MB), or use --engine preview to check timing without a voice."
            )
        try:
            from kokoro_onnx import Kokoro
        except ImportError as e:  # pragma: no cover
            raise ImportError("kokoro-onnx isn't installed: pip install kokoro-onnx") from e
        self._k = Kokoro(str(model), str(voices))
        self._cache: dict[tuple, np.ndarray] = {}

    def info(self, voice: str) -> dict:
        return {**KOKORO_INFO, "voice": voice}

    def voices(self) -> list[str]:
        return list(self._k.get_voices())

    def synth(self, text: str, voice: str, speed: float, lang: str) -> np.ndarray:
        key = (text, voice, round(speed, 3), lang)
        if key not in self._cache:
            samples, sr = self._k.create(text, voice=voice, speed=speed, lang=lang)
            assert sr == self.sample_rate
            self._cache[key] = np.asarray(samples, dtype=np.float32)
        return self._cache[key]


class PreviewEngine(Engine):
    """No voice model: a quiet hum shaped like speech, for timing checks."""

    name = "preview"
    sample_rate = 24000

    def info(self, voice: str) -> dict:
        return {"engine": "preview", "model": "none (timing preview)", "model_license": "n/a", "voice": voice}

    def voices(self) -> list[str]:
        return sorted(SUGGESTED_VOICES)

    def check_voice(self, voice: str) -> None:  # any name is fine for a preview
        return None

    def synth(self, text: str, voice: str, speed: float, lang: str) -> np.ndarray:
        words = max(1, len(re.findall(r"\w+", text)))
        seconds = (0.25 + words * 0.36) / speed
        n = int(seconds * self.sample_rate)
        t = np.arange(n) / self.sample_rate
        syll = 0.5 - 0.5 * np.cos(2 * np.pi * t * 3.2)
        env = np.minimum(1, np.minimum(t, seconds - t) / 0.08).clip(0, 1)
        tone = np.sin(2 * np.pi * 170 * t) + 0.3 * np.sin(2 * np.pi * 340 * t)
        return (0.2 * tone * syll * env).astype(np.float32)


def get_engine(name: str = "kokoro", model_dir: Path | None = None) -> Engine:
    if name == "kokoro":
        return KokoroEngine(model_dir)
    if name == "preview":
        return PreviewEngine()
    raise ValueError(f"unknown engine '{name}' (kokoro or preview)")
