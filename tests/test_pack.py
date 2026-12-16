import json
import shutil

import pytest

from stillscore.cli import validate_pack
from stillscore.pack import render_pack
from stillscore.score import parse
from stillscore.voices import PreviewEngine

pytestmark = pytest.mark.skipif(shutil.which("ffmpeg") is None, reason="needs ffmpeg")

SCORE = """---
title: Pack Test
kind: breathwork
bed: rain
binaural: 6
---
# Start
Hello and welcome. Let's begin.
[breath 2-2 x2]
# End
That's all.
[bell]
"""


def test_render_preview_pack(tmp_path):
    root, manifest, tl = render_pack(parse(SCORE), PreviewEngine(), tmp_path, formats=("mp3", "m4a"), zip_pack=True)
    for f in ("audio.mp3", "audio.m4a", "captions.vtt", "captions.srt", "chapters.vtt", "cover.png",
              "waveform.json", "transcript.txt", "score.still", "manifest.json"):
        assert (root / f).exists(), f
    assert (tmp_path / "pack-test.stillpack.zip").exists()
    assert validate_pack(root) == []
    m = json.loads((root / "manifest.json").read_text())
    assert m["headphones_recommended"] is True
    assert [c["title"] for c in m["chapters"]] == ["Start", "End"]
    assert m["chapters"][-1]["end_ms"] == m["duration_ms"]
    assert abs(m["loudness"]["speech_lufs"] - (-16)) < 1.0
    assert m["loudness"]["true_peak_dbtp"] <= -1.0
    assert (root / "captions.vtt").read_text().startswith("WEBVTT")
