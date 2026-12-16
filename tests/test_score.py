import pytest

from stillscore.score import Bell, Breath, Chapter, Count, Pause, ScoreError, Speak, parse, parse_duration


def test_header_and_body():
    s = parse("""---
title: Test  # a comment
speed: 0.8
bed: rain
---
# One
Hello there.
Second line.

New paragraph.
[pause 1m30s]
[breath 4-7-8 x3 cues=all]
[bell chime 2]
[count 5..1 every=3s]
""")
    assert s.title == "Test"
    assert s.meta["speed"] == 0.8
    kinds = [type(n) for n in s.nodes]
    assert kinds == [Chapter, Speak, Speak, Speak, Pause, Breath, Bell, Count]
    assert s.nodes[3].paragraph_start and not s.nodes[2].paragraph_start
    assert s.nodes[4].seconds == 90
    b = s.nodes[5]
    assert [p.name for p in b.phases] == ["in", "hold", "out"] and b.rounds == 3 and b.cues == "all"
    assert s.nodes[6].kind == "chime" and s.nodes[6].strikes == 2


@pytest.mark.parametrize("text,seconds", [("5s", 5), ("90", 90), ("1m", 60), ("1m30s", 90), ("2.5s", 2.5)])
def test_durations(text, seconds):
    assert parse_duration(text) == seconds


def test_presets():
    s = parse("[breath box x2]")
    assert [p.seconds for p in s.nodes[0].phases] == [4, 4, 4, 4]
    assert [p.name for p in s.nodes[0].phases] == ["in", "hold", "out", "rest"]


@pytest.mark.parametrize("bad", ["[pause]", "[breath 4-x]", "[breath 1-2-3-4-5]", "[nope]", "[count 3]", "[bell weird]"])
def test_errors_have_line_numbers(bad):
    with pytest.raises(ScoreError) as e:
        parse("Hello.\n" + bad)
    assert e.value.line == 2


def test_empty_score_rejected():
    with pytest.raises(ScoreError):
        parse("---\ntitle: x\n---\n# Only a heading\n")


def test_comments_are_skipped():
    s = parse("// note\nHello.")
    assert len(s.nodes) == 1
