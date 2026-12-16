"""Command line: stillscore render | check | new | voices | beds | setup | serve | validate."""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
import time
from pathlib import Path

from . import __version__
from .score import ScoreError, parse_file
from .sounds import BEDS, SR

TEMPLATES = {
    "meditation": """---
title: A Quiet Minute
kind: meditation
voice: af_heart
speed: 0.9
bed: drone
---

# Arrive
Find a comfortable way to sit.
Let your hands rest, and your eyes soften or close.
[pause 4s]
[bell soft]

# Breathe
Let the breath move on its own.
Notice where you feel it most.
[pause 20s]

# Return
Bring a little movement back into your fingers.
When you're ready, open your eyes.
[bell]
""",
    "breathwork": """---
title: Box Breathing
kind: breathwork
voice: af_heart
bed: pink
---

# Settle
Sit tall and let your shoulders drop.
We'll breathe in four equal parts.
[breath box x6]

# Rest
Let the breath go back to its own rhythm.
[pause 10s]
[bell]
""",
    "sleep": """---
title: Drift
kind: sleep
voice: af_nicole
speed: 0.85
bed: ocean
loudness: -20
tail: 30
---

# Settle
Let the bed hold all of your weight.
[pause 5s]
We'll count down slowly, and you can let each number carry you further.
[count 10..1 every=6s]
[pause 30s]
""",
}


def _progress(stage: str, frac: float, detail: str = "") -> None:
    label = {"voice": "Speaking", "mix": "Mixing", "master": "Mastering", "pack": "Packing", "done": "Done"}.get(stage, stage)
    bar = "#" * int(frac * 24)
    text = (detail[:40] + "…") if len(detail) > 40 else detail
    sys.stderr.write(f"\r  {label:<10} [{bar:<24}] {int(frac * 100):3d}%  {text:<42}")
    sys.stderr.flush()
    if stage == "done":
        sys.stderr.write("\n")


def _fmt(seconds: float) -> str:
    m, s = divmod(int(round(seconds)), 60)
    return f"{m}:{s:02d}"


def cmd_render(a: argparse.Namespace) -> int:
    from .pack import render_pack
    from .voices import get_engine

    score = parse_file(a.score)
    engine = get_engine(a.engine)
    formats = tuple(f.strip() for f in a.format.split(",") if f.strip())
    t0 = time.time()
    root, manifest, tl = render_pack(score, engine, Path(a.out), formats=formats, zip_pack=a.zip,
                                     progress=None if a.quiet else _progress)
    for w in tl.warnings:
        print(f"  note: {w}")
    loud = manifest["loudness"]
    print(f"\n  {manifest['title']}  ·  {_fmt(manifest['duration_ms'] / 1000)}  ·  "
          f"voice {loud['speech_lufs']} LUFS, peak {loud['true_peak_dbtp']} dBTP")
    print(f"  pack: {root}/  ({len(manifest['chapters'])} chapters, {len(tl.captions)} captions)")
    if a.zip:
        print(f"  zip:  {root.with_suffix('.stillpack.zip')}")
    print(f"  rendered in {time.time() - t0:.1f}s")
    return 0


def cmd_check(a: argparse.Namespace) -> int:
    from .timeline import build
    from .voices import PreviewEngine

    score = parse_file(a.score)
    tl = build(score, PreviewEngine())
    meta = score.meta
    print(f"\n  {meta['title']}  ({meta['kind']}, voice {meta['voice']}, bed {meta['bed']})")
    print(f"  about {_fmt(tl.seconds)} long (spoken parts are estimated until you render)\n")
    marks = {m.start: m.title for m in tl.chapters}
    for e in tl.events:
        for s in sorted(list(marks)):
            if s <= e.start:
                print(f"  ── {marks.pop(s)}")
        what = {
            "speech": lambda d: d["text"],
            "pause": lambda d: f"[pause {d['seconds']:g}s]",
            "bell": lambda d: f"[{d['kind']} bell x{d['strikes']}]",
            "breath": lambda d: f"[breath {d['pattern']} x{d['rounds']}]  "
                                + "-".join(f"{p['phase']} {p['seconds']:g}s" for p in d["phases"]),
            "count": lambda d: f"[count {d['from']}..{d['to']} every {d['every']:g}s]",
        }[e.type](e.data)
        print(f"  {_fmt(e.start / SR):>6}  {what}")
    for w in tl.warnings:
        print(f"\n  note: {w}")
    print()
    return 0


def cmd_new(a: argparse.Namespace) -> int:
    text = TEMPLATES[a.kind]
    out = Path(a.out or f"{a.kind}.still")
    if out.exists() and not a.force:
        print(f"{out} already exists (use --force to replace it)")
        return 1
    out.write_text(text, encoding="utf-8")
    print(f"  wrote {out}. Next: stillscore check {out}")
    return 0


def cmd_voices(a: argparse.Namespace) -> int:
    from .voices import SUGGESTED_VOICES, KokoroEngine

    try:
        names = KokoroEngine().voices()
        print(f"  {len(names)} voices installed. A few to start with:\n")
    except FileNotFoundError:
        names = []
        print("  Voice files aren't downloaded yet (run `stillscore setup`). Suggested voices:\n")
    for v, desc in SUGGESTED_VOICES.items():
        print(f"  {v:<14} {desc}")
    if names:
        others = [n for n in names if n not in SUGGESTED_VOICES]
        print("\n  Also: " + ", ".join(others))
    return 0


def cmd_beds(a: argparse.Namespace) -> int:
    for name, desc in BEDS.items():
        print(f"  {name:<8} {desc}")
    print("  off      no sound bed")
    return 0


def cmd_setup(a: argparse.Namespace) -> int:
    from .master import ffmpeg_path
    from .voices import download_models

    print("  Downloading the Kokoro voice model (Apache-2.0, about 350 MB, once).")
    d = download_models()
    print(f"  Saved in {d}")
    try:
        ffmpeg_path()
        print("  ffmpeg found.")
    except Exception as e:  # noqa: BLE001
        print(f"  {e}")
    print("  Ready. Try: stillscore render examples/box-breathing.still")
    return 0


def cmd_serve(a: argparse.Namespace) -> int:
    from .server import serve

    serve(a.host, a.port, Path(a.packs), a.engine)
    return 0


def validate_pack(root: Path) -> list[str]:
    problems: list[str] = []
    mpath = root / "manifest.json"
    if not mpath.exists():
        return ["manifest.json is missing"]
    m = json.loads(mpath.read_text(encoding="utf-8"))
    if m.get("format") != "stillscore.pack":
        problems.append("format is not stillscore.pack")
    entries = list(m.get("audio", [])) + list(m.get("captions", []))
    entries += [m[k] for k in ("chapters_file", "cover", "waveform", "transcript", "source") if m.get(k)]
    for e in entries:
        p = root / e["path"]
        if not p.exists():
            problems.append(f"{e['path']} is missing")
            continue
        h = hashlib.sha256(p.read_bytes()).hexdigest()
        if h != e.get("sha256"):
            problems.append(f"{e['path']} doesn't match its sha256")
    last = 0
    for c in m.get("chapters", []):
        if c["start_ms"] < last or c["end_ms"] < c["start_ms"]:
            problems.append(f"chapter '{c['title']}' is out of order")
        last = c["start_ms"]
    try:
        import jsonschema  # optional

        schema = json.loads((Path(__file__).parent / "pack-v1.schema.json").read_text(encoding="utf-8"))
        for err in jsonschema.Draft202012Validator(schema).iter_errors(m):
            problems.append(f"schema: {'/'.join(map(str, err.path))}: {err.message}")
    except ImportError:
        pass
    return problems


def cmd_validate(a: argparse.Namespace) -> int:
    root = Path(a.pack)
    problems = validate_pack(root)
    if problems:
        for p in problems:
            print(f"  ✗ {p}")
        return 1
    print(f"  ✓ {root} is a valid Stillscore pack")
    return 0


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="stillscore", description="Write a practice like sheet music. Render it into an app-ready session pack, free, on your own computer.")
    p.add_argument("--version", action="version", version=f"stillscore {__version__}")
    sub = p.add_subparsers(dest="cmd", required=True)

    r = sub.add_parser("render", help="render a .still score into a pack folder")
    r.add_argument("score")
    r.add_argument("-o", "--out", default="packs", help="where packs go (default: packs/)")
    r.add_argument("--engine", default="kokoro", choices=["kokoro", "preview"])
    r.add_argument("--format", default="mp3", help="mp3, m4a or mp3,m4a")
    r.add_argument("--zip", action="store_true", help="also write a .stillpack.zip")
    r.add_argument("-q", "--quiet", action="store_true")
    r.set_defaults(func=cmd_render)

    c = sub.add_parser("check", help="show the timeline and length without rendering a voice")
    c.add_argument("score")
    c.set_defaults(func=cmd_check)

    n = sub.add_parser("new", help="start a score from a template")
    n.add_argument("kind", choices=sorted(TEMPLATES))
    n.add_argument("-o", "--out")
    n.add_argument("--force", action="store_true")
    n.set_defaults(func=cmd_new)

    sub.add_parser("voices", help="list voices").set_defaults(func=cmd_voices)
    sub.add_parser("beds", help="list sound beds").set_defaults(func=cmd_beds)
    sub.add_parser("setup", help="download the free voice model once").set_defaults(func=cmd_setup)

    s = sub.add_parser("serve", help="open the studio in your browser")
    s.add_argument("--host", default="127.0.0.1")
    s.add_argument("--port", type=int, default=7860)
    s.add_argument("--packs", default="packs")
    s.add_argument("--engine", default="kokoro", choices=["kokoro", "preview"])
    s.set_defaults(func=cmd_serve)

    v = sub.add_parser("validate", help="check a pack folder against its manifest")
    v.add_argument("pack")
    v.set_defaults(func=cmd_validate)
    return p


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        return args.func(args)
    except ScoreError as e:
        print(f"  score problem: {e}", file=sys.stderr)
        return 2
    except (FileNotFoundError, ValueError, RuntimeError) as e:
        print(f"  {e}", file=sys.stderr)
        return 1
