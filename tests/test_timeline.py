from stillscore.score import parse
from stillscore.sounds import SR, bed_loop, resample
from stillscore.timeline import build
from stillscore.voices import PreviewEngine, split_sentences
import numpy as np


def test_breath_is_sample_exact():
    tl = build(parse("---\nlead_in: 0\n---\n[breath 4-7-8 x3 cues=none]"), PreviewEngine())
    ev = tl.events[0]
    assert ev.end - ev.start == 19 * 3 * SR


def test_chapters_start_at_zero_and_captions_per_sentence():
    tl = build(parse("# Intro\nOne. Two words here.\n# Next\nThree."), PreviewEngine())
    assert tl.chapters[0].start == 0
    assert [c.title for c in tl.chapters] == ["Intro", "Next"]
    assert [c.text for c in tl.captions] == ["One.", "Two words here.", "Three."]
    assert all(c.end > c.start for c in tl.captions)


def test_bed_segments():
    tl = build(parse("---\nbed: drone\n---\nHi.\n[bed rain]\nThere.\n[bed off]\n[pause 2s]"), PreviewEngine())
    assert [b[0] for b in tl.bed_segments] == ["drone", "rain"]


def test_count_grid():
    tl = build(parse("[count 3..1 every=2s]"), PreviewEngine())
    starts = [c.start for c in tl.captions]
    assert np.allclose(np.diff(starts), 2 * SR)
    assert [c.text for c in tl.captions] == ["3", "2", "1"]


def test_split_sentences():
    assert split_sentences("Breathe in. Hold it! Now out?") == ["Breathe in.", "Hold it!", "Now out?"]


def test_bed_loops_are_seamless():
    for name in ("pink", "ocean", "drone"):
        loop = bed_loop(name)
        jump = np.abs(loop[0] - loop[-1]).max()
        typical = np.abs(np.diff(loop[:4800], axis=0)).max()
        assert jump <= typical * 1.5, name


def test_resample_length():
    x = np.sin(np.arange(24000) / 10).astype(np.float32)
    y = resample(x, 24000, 48000)
    assert len(y) == 48000
