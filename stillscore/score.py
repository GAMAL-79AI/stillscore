"""Parse `.still` score files.

A score is a small header followed by a body. The body reads like a script:
plain lines are spoken, `# Heading` lines start a chapter, and `[directives]`
place timed events such as pauses, breath patterns and bells.

    ---
    title: Evening Unwind
    voice: af_heart
    bed: rain
    ---

    # Arrive
    Find a comfortable seat.
    Let your eyes close.
    [pause 5s]
    [breath 4-7-8 x4]
    [bell]

See docs/score-format.md for the full reference.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

# --------------------------------------------------------------------------- #
# Errors
# --------------------------------------------------------------------------- #


class ScoreError(ValueError):
    """A problem in a score, with the line it happened on."""

    def __init__(self, message: str, line: int | None = None):
        self.line = line
        super().__init__(f"line {line}: {message}" if line else message)


# --------------------------------------------------------------------------- #
# Nodes
# --------------------------------------------------------------------------- #


@dataclass
class Node:
    line: int


@dataclass
class Chapter(Node):
    title: str


@dataclass
class Speak(Node):
    text: str
    paragraph_start: bool = False


@dataclass
class Pause(Node):
    seconds: float


@dataclass
class BreathPhase:
    name: str  # "in", "hold", "out", "rest"
    seconds: float


@dataclass
class Breath(Node):
    phases: list[BreathPhase]
    rounds: int
    cues: str = "first"  # all | first | none
    tones: bool = True
    label: str = ""


@dataclass
class Bell(Node):
    kind: str = "bowl"  # bowl | chime | soft
    strikes: int = 1
    spacing: float = 4.0


@dataclass
class Count(Node):
    start: int
    end: int
    every: float


@dataclass
class BedChange(Node):
    name: str  # a bed name or "off"


@dataclass
class SetVoice(Node):
    voice: str


@dataclass
class SetSpeed(Node):
    speed: float


@dataclass
class Score:
    meta: dict[str, Any]
    nodes: list[Node]
    source: str = ""
    path: Path | None = None

    @property
    def title(self) -> str:
        return str(self.meta.get("title") or "Untitled practice")


# --------------------------------------------------------------------------- #
# Header defaults and types
# --------------------------------------------------------------------------- #

KINDS = {"meditation", "breathwork", "sleep", "body-scan", "affirmations", "visualization", "practice"}

DEFAULTS: dict[str, Any] = {
    "title": "Untitled practice",
    "subtitle": "",
    "kind": "meditation",
    "author": "",
    "language": "en-us",
    "voice": "af_heart",
    "speed": 0.9,
    "line_gap": 0.7,
    "paragraph_gap": 2.0,
    "bed": "off",
    "bed_level": -24.0,
    "duck": 8.0,
    "binaural": 0.0,
    "binaural_carrier": 200.0,
    "binaural_level": -30.0,
    "loudness": -16.0,
    "true_peak": -1.5,
    "lead_in": 2.0,
    "tail": 6.0,
    "bitrate": "160k",
    "tags": "",
    "description": "",
    "id": "",
    "palette": "",
}

FLOAT_KEYS = {
    "speed", "line_gap", "paragraph_gap", "bed_level", "duck", "binaural",
    "binaural_carrier", "binaural_level", "loudness", "true_peak", "lead_in", "tail",
}

BREATH_PRESETS: dict[str, list[float]] = {
    "box": [4, 4, 4, 4],
    "478": [4, 7, 8],
    "relax": [4, 7, 8],
    "coherent": [5.5, 5.5],
    "resonant": [5.5, 5.5],
    "calm": [4, 6],
    "sigh": [2, 1, 6],
}

PHASE_NAMES = {
    2: ["in", "out"],
    3: ["in", "hold", "out"],
    4: ["in", "hold", "out", "rest"],
}

_DURATION_RE = re.compile(r"^(?:(?P<m>\d+(?:\.\d+)?)m)?(?:(?P<s>\d+(?:\.\d+)?)s?)?$")


def parse_duration(text: str, line: int | None = None) -> float:
    """Parse "5s", "1m30s", "1.5m", "90" or "2m" into seconds."""
    t = text.strip().lower().replace(" ", "")
    m = _DURATION_RE.match(t)
    if not t or not m or (m.group("m") is None and m.group("s") is None):
        raise ScoreError(f"can't read duration '{text}' (try 5s, 1m30s or 90)", line)
    seconds = float(m.group("m") or 0) * 60 + float(m.group("s") or 0)
    if seconds <= 0:
        raise ScoreError("duration must be more than zero", line)
    return seconds


def _coerce(key: str, value: str, line: int) -> Any:
    if key in FLOAT_KEYS:
        v = value.strip().lower()
        if key == "binaural" and v in ("off", "none", "no", ""):
            return 0.0
        v = v.removesuffix("hz").removesuffix("db").removesuffix("lufs").removesuffix("s").strip()
        try:
            return float(v)
        except ValueError:
            raise ScoreError(f"'{key}' needs a number, got '{value}'", line) from None
    return value.strip()


# --------------------------------------------------------------------------- #
# Parser
# --------------------------------------------------------------------------- #

_DIRECTIVE_RE = re.compile(r"^\[(?P<body>[^\]]*)\]\s*$")


def parse(text: str, path: str | Path | None = None) -> Score:
    lines = text.replace("\r\n", "\n").replace("\r", "\n").split("\n")
    meta = dict(DEFAULTS)
    i = 0

    # Skip leading blank lines, then an optional --- header ---
    while i < len(lines) and not lines[i].strip():
        i += 1
    if i < len(lines) and lines[i].strip() == "---":
        i += 1
        closed = False
        while i < len(lines):
            raw = lines[i]
            i += 1
            s = raw.strip()
            if s == "---":
                closed = True
                break
            if not s or s.startswith("#"):
                continue
            if ":" not in s:
                raise ScoreError(f"header lines look like 'key: value', got '{s}'", i)
            key, value = s.split(":", 1)
            key = key.strip().lower().replace("-", "_")
            value = re.sub(r"\s+#.*$", "", value)  # trailing comment
            meta[key] = _coerce(key, value, i)
        if not closed:
            raise ScoreError("header opened with --- but never closed", i)

    kind = str(meta.get("kind", "meditation")).lower()
    if kind not in KINDS:
        raise ScoreError(f"kind must be one of {', '.join(sorted(KINDS))}, got '{kind}'")
    meta["kind"] = kind
    if not 0.5 <= float(meta["speed"]) <= 2.0:
        raise ScoreError("speed must be between 0.5 and 2.0")

    nodes: list[Node] = []
    new_paragraph = True
    for idx in range(i, len(lines)):
        lineno = idx + 1
        s = lines[idx].strip()
        if not s:
            new_paragraph = True
            continue
        if s.startswith("//"):
            continue
        if s.startswith("#"):
            title = s.lstrip("#").strip()
            if not title:
                raise ScoreError("a chapter heading needs a title", lineno)
            nodes.append(Chapter(lineno, title))
            new_paragraph = True
            continue
        dm = _DIRECTIVE_RE.match(s)
        if dm:
            nodes.append(_parse_directive(dm.group("body"), lineno))
            new_paragraph = True
            continue
        if s.startswith("["):
            raise ScoreError("a directive must sit alone on its line and end with ]", lineno)
        nodes.append(Speak(lineno, s, paragraph_start=new_paragraph))
        new_paragraph = False

    if not any(isinstance(n, (Speak, Pause, Breath, Bell, Count)) for n in nodes):
        raise ScoreError("the score has nothing to play yet: add a spoken line or a [pause]")

    return Score(meta=meta, nodes=nodes, source=text, path=Path(path) if path else None)


def parse_file(path: str | Path) -> Score:
    p = Path(path)
    return parse(p.read_text(encoding="utf-8"), p)


def _kv(tokens: list[str]) -> tuple[list[str], dict[str, str]]:
    pos, opts = [], {}
    for t in tokens:
        if "=" in t:
            k, v = t.split("=", 1)
            opts[k.lower()] = v.lower()
        else:
            pos.append(t)
    return pos, opts


def _parse_directive(body: str, line: int) -> Node:
    tokens = body.split()
    if not tokens:
        raise ScoreError("empty directive []", line)
    name, args = tokens[0].lower(), tokens[1:]

    if name in ("pause", "silence", "rest"):
        if len(args) != 1:
            raise ScoreError(f"[{name}] takes one duration, like [{name} 5s]", line)
        return Pause(line, parse_duration(args[0], line))

    if name == "breath":
        return _parse_breath(args, line)

    if name in ("bell", "chime", "bowl"):
        pos, opts = _kv(args)
        kind = {"bell": "bowl", "chime": "chime", "bowl": "bowl"}[name]
        strikes = 1
        for t in pos:
            if t.isdigit():
                strikes = int(t)
            elif t in ("bowl", "chime", "soft"):
                kind = t
            elif t.startswith("x") and t[1:].isdigit():
                strikes = int(t[1:])
            else:
                raise ScoreError(f"unknown bell option '{t}' (try bowl, chime, soft or a number)", line)
        if not 1 <= strikes <= 12:
            raise ScoreError("a bell can strike 1 to 12 times", line)
        spacing = parse_duration(opts["every"], line) if "every" in opts else 4.0
        return Bell(line, kind=kind, strikes=strikes, spacing=spacing)

    if name == "count":
        pos, opts = _kv(args)
        if not pos or ".." not in pos[0]:
            raise ScoreError("write a count like [count 10..1 every=4s]", line)
        a, b = pos[0].split("..", 1)
        try:
            start, end = int(a), int(b)
        except ValueError:
            raise ScoreError("count range needs whole numbers, like 10..1", line) from None
        if abs(start - end) > 100:
            raise ScoreError("a count can cover at most 100 numbers", line)
        every = parse_duration(opts.get("every", "4s"), line)
        return Count(line, start, end, every)

    if name == "bed":
        if len(args) != 1:
            raise ScoreError("write [bed rain] or [bed off]", line)
        return BedChange(line, args[0].lower())

    if name == "voice":
        if len(args) != 1:
            raise ScoreError("write [voice af_heart]", line)
        return SetVoice(line, args[0])

    if name == "speed":
        try:
            sp = float(args[0])
        except (IndexError, ValueError):
            raise ScoreError("write [speed 0.9]", line) from None
        if not 0.5 <= sp <= 2.0:
            raise ScoreError("speed must be between 0.5 and 2.0", line)
        return SetSpeed(line, sp)

    raise ScoreError(
        f"unknown directive [{name}] (known: pause, breath, bell, chime, count, bed, voice, speed)", line
    )


def _parse_breath(args: list[str], line: int) -> Breath:
    pos, opts = _kv(args)
    if not pos:
        raise ScoreError("write a breath pattern like [breath 4-7-8 x4] or [breath box x5]", line)
    pattern, rounds = pos[0].lower(), 1
    for t in pos[1:]:
        if t.lower().startswith("x") and t[1:].isdigit():
            rounds = int(t[1:])
        else:
            raise ScoreError(f"unknown breath option '{t}' (rounds look like x4)", line)
    if pattern in BREATH_PRESETS:
        secs = BREATH_PRESETS[pattern]
    else:
        try:
            secs = [float(p) for p in pattern.split("-")]
        except ValueError:
            raise ScoreError(f"can't read breath pattern '{pattern}' (try 4-7-8, 4-4-4-4 or box)", line) from None
    if len(secs) not in PHASE_NAMES:
        raise ScoreError("a breath pattern has 2, 3 or 4 parts: in-out, in-hold-out or in-hold-out-hold", line)
    if any(s <= 0 or s > 60 for s in secs):
        raise ScoreError("each breath phase must be between 0 and 60 seconds", line)
    if not 1 <= rounds <= 200:
        raise ScoreError("rounds must be between 1 and 200", line)
    cues = opts.get("cues", "first")
    if cues not in ("all", "first", "none"):
        raise ScoreError("cues can be all, first or none", line)
    tones = opts.get("tones", "on")
    if tones not in ("on", "off"):
        raise ScoreError("tones can be on or off", line)
    phases = [BreathPhase(n, s) for n, s in zip(PHASE_NAMES[len(secs)], secs)]
    return Breath(line, phases=phases, rounds=rounds, cues=cues, tones=tones == "on", label=pattern)
