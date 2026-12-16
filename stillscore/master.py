"""Loudness, encoding and tagging with ffmpeg.

Two-pass EBU R128 loudness normalisation (linear, so the dynamics you wrote
stay intact), then MP3 (and optionally M4A) with chapter marks and cover art
embedded, so even a plain podcast player shows chapters.
"""

from __future__ import annotations

import json
import re
import shutil
import subprocess
from pathlib import Path

from .sounds import SR


class FFmpegError(RuntimeError):
    pass


def ffmpeg_path() -> str:
    exe = shutil.which("ffmpeg")
    if not exe:
        raise FFmpegError(
            "ffmpeg isn't installed. Install it (macOS: brew install ffmpeg, "
            "Ubuntu: sudo apt install ffmpeg, Windows: winget install ffmpeg) and try again."
        )
    return exe


def _run(args: list[str]) -> str:
    p = subprocess.run([ffmpeg_path(), "-hide_banner", "-nostdin", *args], capture_output=True, text=True)
    if p.returncode != 0:
        raise FFmpegError(p.stderr[-2000:])
    return p.stderr


def _last_json(text: str) -> dict:
    blocks = re.findall(r"\{[^{}]*\}", text, re.S)
    if not blocks:
        raise FFmpegError("couldn't read loudness stats from ffmpeg")
    return json.loads(blocks[-1])


def measure(src: Path) -> dict:
    """Integrated loudness, true peak and loudness range of a file (EBU R128)."""
    m = _last_json(_run(["-i", str(src), "-af", "loudnorm=print_format=json", "-f", "null", "-"]))
    return {"i": float(m["input_i"]), "tp": float(m["input_tp"]), "lra": float(m["input_lra"])}


def normalize(src: Path, dst: Path, target_i: float, target_tp: float, speech: Path | None = None) -> dict:
    """Set the session's level with one plain gain change, measured on the voice.

    Guided sessions are mostly quiet, so measuring the whole programme would
    push the voice louder in a session with long silences than in one without.
    Stillscore measures only the spoken parts (dialogue-gated loudness), so the
    voice sits at the same level in every pack. Dynamics stay as written: one
    linear gain, plus a transparent limiter only for a rare peak above the
    true-peak ceiling.
    """
    ref = measure(speech if speech is not None else src)
    before = measure(src)
    gain = target_i - ref["i"]
    limited = False
    for _ in range(3):  # the limiter can shave a little loudness, so top up and retry
        filters = [f"volume={gain:.2f}dB"]
        limited = before["tp"] + gain > target_tp
        if limited:
            ceiling = 10 ** ((target_tp - 0.6) / 20)
            filters.append(f"alimiter=limit={ceiling:.4f}:attack=2:release=80:level=0:asc=1")
        _run(["-y", "-i", str(src), "-af", ",".join(filters), "-ar", str(SR), "-c:a", "pcm_f32le", str(dst)])
        if not limited:
            break
        if speech is None:
            short = target_i - measure(dst)["i"]
        else:  # the limiter only touches peaks; estimate its effect on the voice from the whole mix
            short = (before["i"] + gain) - measure(dst)["i"]
        if abs(short) <= 0.3:
            break
        gain += short
    after = measure(dst)
    return {
        "speech_lufs": round(ref["i"] + gain, 1) if speech is not None else round(after["i"], 1),
        "integrated_lufs": round(after["i"], 1),
        "true_peak_dbtp": round(after["tp"], 1),
        "loudness_range_lu": round(after["lra"], 1),
        "target_speech_lufs": target_i,
        "target_true_peak_dbtp": target_tp,
        "method": ("EBU R128, gated on speech" if speech is not None else "EBU R128, whole programme")
        + ", single linear gain" + (" with peak limiter" if limited else ""),
    }


def _esc(v: str) -> str:
    return re.sub(r"([=;#\\\n])", r"\\\1", str(v))


def write_ffmetadata(path: Path, tags: dict, chapters: list[tuple[str, int, int]]) -> None:
    lines = [";FFMETADATA1"]
    for k, v in tags.items():
        if v:
            lines.append(f"{k}={_esc(v)}")
    for title, start_ms, end_ms in chapters:
        lines += ["", "[CHAPTER]", "TIMEBASE=1/1000", f"START={start_ms}", f"END={end_ms}", f"title={_esc(title)}"]
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def encode(src: Path, dst: Path, fmt: str, bitrate: str, metadata: Path, cover: Path | None) -> None:
    args = ["-y", "-i", str(src), "-i", str(metadata)]
    if cover is not None:
        args += ["-i", str(cover)]
    args += ["-map", "0:a", "-map_metadata", "1", "-map_chapters", "1"]
    if fmt == "mp3":
        args += ["-c:a", "libmp3lame", "-b:a", bitrate, "-id3v2_version", "3"]
        if cover is not None:
            args += ["-map", "2:v", "-c:v", "png", "-disposition:v", "attached_pic",
                     "-metadata:s:v", "title=Cover", "-metadata:s:v", "comment=Cover (front)"]
    elif fmt == "m4a":
        args += ["-c:a", "aac", "-b:a", bitrate, "-movflags", "+faststart"]
        if cover is not None:
            args += ["-map", "2:v", "-c:v", "png", "-disposition:v", "attached_pic"]
    else:
        raise ValueError(f"unknown audio format '{fmt}' (mp3 or m4a)")
    args.append(str(dst))
    _run(args)
