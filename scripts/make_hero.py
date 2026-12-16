"""Draw the README hero: a score on the left, the pack it becomes on the right.

    python scripts/make_hero.py examples/box-breathing.still samples/box-breathing docs/img/hero.png
"""

import json
import sys
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

W, H = 1600, 900
BG, CARD, LINE = (14, 17, 22), (21, 26, 34), (37, 44, 56)
TEXT, MUTED, ACCENT, TEAL, LILAC = (233, 237, 242), (139, 149, 165), (242, 214, 162), (143, 211, 193), (183, 166, 255)


def font(names, size):
    for n in names:
        try:
            return ImageFont.truetype(n, size)
        except OSError:
            pass
    return ImageFont.load_default(size=size)


def main(score_path, pack_dir, out):
    mono = font(["DejaVuSansMono.ttf", "Menlo.ttc", "Consolas.ttf"], 19)
    sans = font(["DejaVuSans.ttf", "Arial.ttf"], 20)
    sans_b = font(["DejaVuSans-Bold.ttf", "Arial Bold.ttf"], 34)
    img = Image.new("RGB", (W, H), BG)
    d = ImageDraw.Draw(img)

    d.text((60, 44), "STILLSCORE", font=sans_b, fill=TEXT)
    d.text((330, 54), "write a practice like sheet music  →  get an app-ready session pack", font=sans, fill=MUTED)

    # score card
    d.rounded_rectangle([60, 120, 860, 850], 16, fill=CARD, outline=LINE, width=2)
    d.text((84, 136), Path(score_path).name, font=mono, fill=MUTED)
    y = 176
    in_header = False
    for raw in Path(score_path).read_text().splitlines():
        line = raw.rstrip()
        if y > 820:
            break
        if line.strip() == "---":
            in_header = not in_header
            col = MUTED
        elif in_header:
            if line.split(":")[0] not in ("title", "kind", "voice", "bed"):
                continue  # keep the picture short: the full header is in the file
            col = MUTED
        elif line.startswith("#"):
            col = ACCENT
        elif line.startswith("["):
            col = LILAC if "bell" in line else TEAL
        else:
            col = TEXT
        while len(line) > 66:
            cut = line.rfind(" ", 0, 66)
            d.text((84, y), line[:cut], font=mono, fill=col)
            y += 26
            line = "  " + line[cut + 1:]
        d.text((84, y), line, font=mono, fill=col)
        y += 26

    # arrow
    d.line([(890, 480), (950, 480)], fill=ACCENT, width=4)
    d.polygon([(950, 470), (966, 480), (950, 490)], fill=ACCENT)

    # pack
    pack = Path(pack_dir)
    m = json.loads((pack / "manifest.json").read_text())
    cover = Image.open(pack / "cover.png").resize((430, 430), Image.LANCZOS)
    img.paste(cover, (1000, 120))
    d.text((1000, 572), f"{pack.name}/", font=mono, fill=ACCENT)
    mins, secs = divmod(m["duration_ms"] // 1000, 60)
    rows = [
        ("audio.mp3", f"{mins}:{secs:02d} · voice {m['loudness']['speech_lufs']} LUFS"),
        ("captions.vtt", f"{sum(1 for _ in (pack / 'captions.srt').read_text().split(chr(10) + chr(10)) if _.strip())} cues"),
        ("chapters.vtt", " · ".join(c["title"] for c in m["chapters"])),
        ("cover.png", "1400 × 1400, drawn from the session"),
        ("waveform.json", "1000 peaks for your player"),
        ("manifest.json", "one schema any app can read"),
    ]
    y = 606
    for name, note in rows:
        d.text((1020, y), name, font=mono, fill=TEXT)
        d.text((1200, y + 1), note[:40], font=font(["DejaVuSans.ttf"], 17), fill=MUTED)
        y += 34
    d.text((1000, 830), "free local voice · no API keys · exact timing", font=sans, fill=MUTED)
    img.save(out, optimize=True)


if __name__ == "__main__":
    main(*sys.argv[1:4])
