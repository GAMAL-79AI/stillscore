"""Render a score into a membership pack: one folder an app can import as-is.

    evening-unwind/
      manifest.json      everything an app needs, described by schema/pack-v1.schema.json
      audio.mp3          mastered, chapters and cover embedded
      captions.vtt/.srt  one cue per sentence, timed from the render itself
      chapters.vtt       chapter track for web and native players
      cover.png          1400 x 1400 artwork drawn from the session
      waveform.json      1000 peaks for a player scrubber
      transcript.txt     plain text, by chapter
      score.still        the source, so the session can be rebuilt or edited
"""

from __future__ import annotations

import datetime as _dt
import hashlib
import json
import re
import shutil
import tempfile
import zipfile
from pathlib import Path

from . import __version__
from . import captions as cap
from . import master
from .cover import draw_cover
from .mix import render_wav
from .score import Score
from .sounds import BEDS, SR
from .timeline import Timeline, build
from .voices import Engine

FORMAT = "stillscore.pack"
FORMAT_VERSION = 1


def slugify(text: str) -> str:
    s = re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")
    return s[:64] or "session"


def _sha(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def _ms(samples: int) -> int:
    return int(round(samples * 1000 / SR))


def _file(path: Path, root: Path, **extra) -> dict:
    return {"path": path.relative_to(root).as_posix(), "bytes": path.stat().st_size, "sha256": _sha(path), **extra}


def write_speech_only(mix: Path, out: Path, tl: Timeline) -> bool:
    """Copy just the spoken stretches of the mix into one file, for measuring."""
    import soundfile as sf

    from .mix import _merge

    spans = _merge(tl.speech, int(0.3 * SR))
    if sum(e - s for s, e in spans) < 3 * SR:  # too little speech to measure reliably
        return False
    with sf.SoundFile(str(mix)) as src, sf.SoundFile(str(out), "w", samplerate=SR, channels=2, subtype="FLOAT") as dst:
        for s, e in spans:
            src.seek(s)
            dst.write(src.read(e - s, dtype="float32"))
    return True


def render_pack(score: Score, engine: Engine, out_dir: Path, formats: tuple[str, ...] = ("mp3",),
                zip_pack: bool = False, progress=None) -> tuple[Path, dict, Timeline]:
    def report(stage: str, frac: float, detail: str = "") -> None:
        if progress:
            progress(stage, frac, detail)

    meta = score.meta
    pack_id = slugify(str(meta.get("id") or meta["title"]))
    root = Path(out_dir) / pack_id
    if root.exists():
        shutil.rmtree(root)
    root.mkdir(parents=True)

    report("voice", 0.0, "")
    tl = build(score, engine, progress=lambda f, text: report("voice", f, text))

    with tempfile.TemporaryDirectory(prefix="stillscore-") as tmp:
        tmpd = Path(tmp)
        raw = tmpd / "mix.wav"
        report("mix", 0.0)
        wave = render_wav(tl, raw, progress=lambda f: report("mix", f))

        report("master", 0.2)
        mastered = tmpd / "master.wav"
        speech_ref = tmpd / "speech.wav"
        has_speech = write_speech_only(raw, speech_ref, tl)
        loud = master.normalize(raw, mastered, float(meta["loudness"]), float(meta["true_peak"]),
                                speech=speech_ref if has_speech else None)

        cover = root / "cover.png"
        cover_info = draw_cover(tl, cover)

        chapters = cap.chapter_ranges(tl)
        ffmeta = tmpd / "meta.txt"
        master.write_ffmetadata(ffmeta, {
            "title": meta["title"],
            "artist": meta.get("author") or "",
            "album": meta.get("subtitle") or "",
            "genre": str(meta["kind"]).replace("-", " ").title(),
            "comment": meta.get("description") or "",
            "encoded_by": f"Stillscore {__version__}",
        }, [(t, _ms(s), _ms(e)) for t, s, e in chapters])

        audio_entries = []
        bitrate = str(meta.get("bitrate") or "160k")
        for i, fmt in enumerate(formats):
            report("master", 0.4 + 0.5 * i / max(1, len(formats)), fmt)
            dst = root / f"audio.{fmt}"
            master.encode(mastered, dst, fmt, bitrate, ffmeta, cover)
            audio_entries.append(_file(dst, root, mime={"mp3": "audio/mpeg", "m4a": "audio/mp4"}[fmt],
                                       codec={"mp3": "mp3", "m4a": "aac"}[fmt],
                                       bitrate_kbps=int(bitrate.rstrip("kK")), sample_rate=SR, channels=2))

    report("pack", 0.5)
    lang = str(meta["language"]).split("-")[0]
    (root / "captions.vtt").write_text(cap.vtt(tl), encoding="utf-8")
    (root / "captions.srt").write_text(cap.srt(tl), encoding="utf-8")
    (root / "chapters.vtt").write_text(cap.chapters_vtt(tl), encoding="utf-8")
    (root / "transcript.txt").write_text(cap.transcript(tl), encoding="utf-8")
    (root / "waveform.json").write_text(json.dumps({"bins": len(wave["peaks"]), "duration_ms": _ms(tl.length),
                                                    "peaks": wave["peaks"]}), encoding="utf-8")
    (root / "score.still").write_text(score.source, encoding="utf-8")

    beat = float(meta["binaural"])
    tags = [t.strip() for t in str(meta.get("tags") or "").split(",") if t.strip()]
    manifest = {
        "format": FORMAT,
        "format_version": FORMAT_VERSION,
        "id": pack_id,
        "title": meta["title"],
        "subtitle": meta.get("subtitle") or "",
        "kind": meta["kind"],
        "description": meta.get("description") or "",
        "author": meta.get("author") or "",
        "language": meta["language"],
        "tags": tags,
        "duration_ms": _ms(tl.length),
        "created_at": _dt.datetime.now(_dt.timezone.utc).replace(microsecond=0).isoformat(),
        "audio": audio_entries,
        "loudness": loud,
        "headphones_recommended": beat > 0,
        "binaural": {"beat_hz": beat, "carrier_hz": float(meta["binaural_carrier"])} if beat > 0 else None,
        "captions": [
            _file(root / "captions.vtt", root, format="webvtt", language=lang),
            _file(root / "captions.srt", root, format="srt", language=lang),
        ],
        "chapters": [{"title": t, "start_ms": _ms(s), "end_ms": _ms(e)} for t, s, e in chapters],
        "chapters_file": _file(root / "chapters.vtt", root, format="webvtt"),
        "cover": _file(cover, root, mime="image/png", **cover_info),
        "waveform": _file(root / "waveform.json", root, bins=len(wave["peaks"])),
        "transcript": _file(root / "transcript.txt", root),
        "timeline": [
            {"type": e.type, "start_ms": _ms(e.start), "end_ms": _ms(e.end), **e.data} for e in tl.events
        ],
        "voice": {**{k: v for k, v in tl.voice_info.items() if k != "voice"}, "voices": tl.voices_used},
        "sound": {
            "beds": [{"name": n, "description": BEDS[n], "start_ms": _ms(s), "end_ms": _ms(e)}
                     for n, s, e in tl.bed_segments],
            "note": "Beds, bells and breath tones are synthesised by Stillscore; no sample files are used.",
        },
        "source": _file(root / "score.still", root),
        "generator": {"name": "stillscore", "version": __version__},
        "warnings": tl.warnings,
    }
    (root / "manifest.json").write_text(json.dumps(manifest, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    if zip_pack:
        zpath = root.with_suffix(".stillpack.zip")
        with zipfile.ZipFile(zpath, "w", zipfile.ZIP_DEFLATED) as z:
            for f in sorted(root.iterdir()):
                z.write(f, f"{pack_id}/{f.name}")
    report("done", 1.0)
    return root, manifest, tl
