"""Turn a parsed score into an exact timeline of sounds.

Everything is placed on a sample grid at 48 kHz, so a 7-second hold is
exactly 336,000 samples of silence, whatever the voice model does.
"""

from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np

from . import score as S
from .sounds import BEDS, SR, bell, breath_tone, resample
from .voices import Engine, split_sentences

VOICE_RMS_DB = -20.0
CUE_WORDS = {
    "first": {"in": "Breathe in", "hold": "Hold", "out": "Breathe out", "rest": "Rest"},
    "short": {"in": "In", "hold": "Hold", "out": "Out", "rest": "Rest"},
}
NUMBER_WORDS = ["zero", "one", "two", "three", "four", "five", "six", "seven", "eight", "nine", "ten",
                "eleven", "twelve", "thirteen", "fourteen", "fifteen", "sixteen", "seventeen", "eighteen",
                "nineteen", "twenty"]


@dataclass
class Clip:
    start: int  # sample
    audio: np.ndarray  # mono float32 at SR
    gain_db: float = 0.0
    layer: str = "voice"  # voice | bell | tone

    @property
    def end(self) -> int:
        return self.start + len(self.audio)


@dataclass
class Event:
    type: str
    start: int
    end: int
    data: dict = field(default_factory=dict)


@dataclass
class Caption:
    start: int
    end: int
    text: str


@dataclass
class ChapterMark:
    title: str
    start: int


@dataclass
class Timeline:
    meta: dict
    clips: list[Clip]
    events: list[Event]
    captions: list[Caption]
    chapters: list[ChapterMark]
    bed_segments: list[tuple[str, int, int]]  # (name, start, end)
    speech: list[tuple[int, int]]  # intervals for ducking
    length: int
    voice_info: dict
    voices_used: list[str]
    warnings: list[str]

    @property
    def seconds(self) -> float:
        return self.length / SR


def _sec(x: float) -> int:
    return int(round(x * SR))


def _rms_db_active(x: np.ndarray) -> float:
    if len(x) == 0:
        return -120.0
    a = np.abs(x)
    thr = np.max(a) * 0.05
    act = x[a > thr]
    if len(act) == 0:
        return -120.0
    return float(20 * np.log10(np.sqrt(np.mean(act**2)) + 1e-12))


def _number_text(n: int) -> str:
    return NUMBER_WORDS[n] if 0 <= n < len(NUMBER_WORDS) else str(n)


def build(score: S.Score, engine: Engine, progress=None) -> Timeline:
    meta = dict(score.meta)
    lang = str(meta["language"])
    voice = str(meta["voice"])
    speed = float(meta["speed"])
    engine.check_voice(voice)

    clips: list[Clip] = []
    events: list[Event] = []
    captions: list[Caption] = []
    chapters: list[ChapterMark] = []
    speech: list[tuple[int, int]] = []
    warnings: list[str] = []
    voices_used: list[str] = [voice]
    bed_changes: list[tuple[int, str]] = [(0, str(meta["bed"]).lower())]

    speakables = [n for n in score.nodes if isinstance(n, S.Speak)]
    total_speak = max(1, len(speakables))
    spoken = 0

    def say(text: str, at: int, v: str, sp: float) -> np.ndarray:
        raw = engine.synth(text, v, sp, lang)
        audio = resample(raw, engine.sample_rate, SR)
        level = _rms_db_active(audio)
        gain = float(np.clip(VOICE_RMS_DB - level, -12, 18))
        audio = audio * (10 ** (gain / 20))
        clips.append(Clip(at, audio.astype(np.float32), 0.0, "voice"))
        speech.append((at, at + len(audio)))
        return audio

    t = _sec(float(meta["lead_in"]))
    prev: S.Node | None = None

    for node in score.nodes:
        if isinstance(node, S.Chapter):
            chapters.append(ChapterMark(node.title, t))
            prev = node
            continue

        if isinstance(node, S.SetVoice):
            engine.check_voice(node.voice)
            voice = node.voice
            if voice not in voices_used:
                voices_used.append(voice)
            continue
        if isinstance(node, S.SetSpeed):
            speed = node.speed
            continue

        if isinstance(node, S.BedChange):
            if node.name != "off" and node.name not in BEDS:
                raise S.ScoreError(f"unknown sound bed '{node.name}' (choose: {', '.join(BEDS)}, or off)", node.line)
            bed_changes.append((t, node.name))
            continue

        if isinstance(node, S.Speak):
            if isinstance(prev, S.Speak):
                t += _sec(float(meta["paragraph_gap"] if node.paragraph_start else meta["line_gap"]))
            elif isinstance(prev, (S.Bell, S.Breath, S.Count)):
                t += _sec(0.8)
            start = t
            for i, sentence in enumerate(split_sentences(node.text)):
                if i:
                    t += _sec(0.45)
                audio = say(sentence, t, voice, speed)
                captions.append(Caption(t, t + len(audio), sentence))
                t += len(audio)
            events.append(Event("speech", start, t, {"text": node.text, "voice": voice}))
            spoken += 1
            if progress:
                progress(spoken / total_speak, node.text)
            prev = node
            continue

        if isinstance(node, S.Pause):
            if isinstance(prev, S.Speak):
                pass  # the pause starts right after the words
            events.append(Event("pause", t, t + _sec(node.seconds), {"seconds": node.seconds}))
            t += _sec(node.seconds)
            prev = node
            continue

        if isinstance(node, S.Bell):
            if isinstance(prev, S.Speak):
                t += _sec(0.6)
            b = bell(node.kind)
            start = t
            for k in range(node.strikes):
                at = t + _sec(k * node.spacing)
                clips.append(Clip(at, b, -8.0 if node.kind != "soft" else -12.0, "bell"))
            advance = _sec((node.strikes - 1) * node.spacing + 3.0)
            events.append(Event("bell", start, start + advance, {"kind": node.kind, "strikes": node.strikes}))
            t = start + advance
            prev = node
            continue

        if isinstance(node, S.Breath):
            if isinstance(prev, S.Speak):
                t += _sec(1.0)
            start = t
            for r in range(node.rounds):
                for ph in node.phases:
                    plen = _sec(ph.seconds)
                    if node.tones:
                        tone = breath_tone(ph.name, ph.seconds)
                        if tone is not None:
                            clips.append(Clip(t, tone, -24.0, "tone"))
                    speak_cue = node.cues == "all" or (node.cues == "first" and r == 0)
                    if speak_cue:
                        words = CUE_WORDS["first" if r == 0 else "short"][ph.name]
                        raw = resample(engine.synth(words, voice, speed, lang), engine.sample_rate, SR)
                        if len(raw) > plen - _sec(0.15):
                            warnings.append(
                                f"line {node.line}: the cue '{words}' is longer than the {ph.seconds:g}s "
                                f"{ph.name} phase, so it was left out"
                            )
                        else:
                            audio = say(words, t, voice, speed)
                            captions.append(Caption(t, t + len(audio), words))
                    t += plen
            events.append(Event("breath", start, t, {
                "pattern": node.label,
                "rounds": node.rounds,
                "phases": [{"phase": p.name, "seconds": p.seconds} for p in node.phases],
            }))
            prev = node
            continue

        if isinstance(node, S.Count):
            if isinstance(prev, S.Speak):
                t += _sec(1.0)
            start = t
            step = 1 if node.end >= node.start else -1
            for k, n in enumerate(range(node.start, node.end + step, step)):
                at = start + _sec(k * node.every)
                audio = say(_number_text(n), at, voice, speed)
                if len(audio) > _sec(node.every):
                    warnings.append(f"line {node.line}: numbers take longer than every={node.every:g}s")
                captions.append(Caption(at, at + len(audio), str(n)))
                t = at + _sec(node.every)
            events.append(Event("count", start, t, {"from": node.start, "to": node.end, "every": node.every}))
            prev = node
            continue

    content_end = max([t] + [c.end for c in clips if c.layer == "voice"])
    # Let the final bell ring out before the tail starts.
    bell_end = max([c.end for c in clips if c.layer == "bell"], default=0)
    length = max(content_end + _sec(float(meta["tail"])), bell_end + _sec(1.0))

    # Chapters: the first one always starts at 0 so the lead-in belongs to it.
    if not chapters:
        chapters = [ChapterMark(score.title, 0)]
    else:
        chapters[0].start = 0
    dedup: list[ChapterMark] = []
    for c in chapters:
        if dedup and dedup[-1].start == c.start:
            dedup[-1] = c
        else:
            dedup.append(c)
    chapters = dedup

    bed_segments: list[tuple[str, int, int]] = []
    for i, (at, name) in enumerate(bed_changes):
        end = bed_changes[i + 1][0] if i + 1 < len(bed_changes) else length
        if name != "off" and end > at:
            bed_segments.append((name, at, end))
    for name, *_ in bed_segments:
        if name not in BEDS:
            raise S.ScoreError(f"unknown sound bed '{name}' (choose: {', '.join(BEDS)}, or off)")

    return Timeline(
        meta=meta, clips=clips, events=events, captions=captions, chapters=chapters,
        bed_segments=bed_segments, speech=speech, length=length,
        voice_info=engine.info(voices_used[0]), voices_used=voices_used, warnings=warnings,
    )
