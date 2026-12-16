"""Captions (SRT, WebVTT) and WebVTT chapter files from exact timeline times."""

from __future__ import annotations

from .sounds import SR
from .timeline import Timeline


def _ts(samples: int, sep: str) -> str:
    ms = int(round(samples * 1000 / SR))
    h, ms = divmod(ms, 3_600_000)
    m, ms = divmod(ms, 60_000)
    s, ms = divmod(ms, 1000)
    return f"{h:02d}:{m:02d}:{s:02d}{sep}{ms:03d}"


def srt(tl: Timeline) -> str:
    out = []
    for i, c in enumerate(tl.captions, 1):
        out.append(f"{i}\n{_ts(c.start, ',')} --> {_ts(c.end, ',')}\n{c.text}\n")
    return "\n".join(out)


def vtt(tl: Timeline) -> str:
    out = ["WEBVTT", ""]
    for i, c in enumerate(tl.captions, 1):
        out += [f"cue-{i}", f"{_ts(c.start, '.')} --> {_ts(c.end, '.')}", c.text, ""]
    return "\n".join(out)


def chapter_ranges(tl: Timeline) -> list[tuple[str, int, int]]:
    marks = tl.chapters
    return [
        (m.title, m.start, marks[i + 1].start if i + 1 < len(marks) else tl.length)
        for i, m in enumerate(marks)
    ]


def chapters_vtt(tl: Timeline) -> str:
    out = ["WEBVTT", ""]
    for i, (title, s, e) in enumerate(chapter_ranges(tl), 1):
        out += [f"chapter-{i}", f"{_ts(s, '.')} --> {_ts(e, '.')}", title, ""]
    return "\n".join(out)


def transcript(tl: Timeline) -> str:
    lines = [tl.meta.get("title", ""), ""]
    marks = {m.start: m.title for m in tl.chapters}
    chapter_starts = sorted(marks)
    ci = 0
    for c in tl.captions:
        while ci < len(chapter_starts) and chapter_starts[ci] <= c.start:
            lines += ["", f"## {marks[chapter_starts[ci]]}", ""]
            ci += 1
        lines.append(c.text)
    return "\n".join(lines).strip() + "\n"
