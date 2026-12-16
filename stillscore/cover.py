"""Cover art drawn from the session itself.

The ring is the whole session read clockwise from the top: solid arcs are
spoken words, the thin ring is silence, waves are breath patterns, dots are
bells and the small ticks mark chapters. Two sessions never look alike.
"""

from __future__ import annotations

import hashlib
import math
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter, ImageFont

from .sounds import SR
from .timeline import Timeline

PALETTES = {
    "meditation": ("#141833", "#3b376a", "#f2d6a2"),
    "sleep": ("#070b1c", "#1d2a4d", "#a9bdff"),
    "breathwork": ("#0b2e2e", "#1d6a64", "#e6f7ef"),
    "body-scan": ("#2b1a17", "#7a4a3a", "#ffe1c2"),
    "affirmations": ("#2d1025", "#7a2e57", "#ffd7ea"),
    "visualization": ("#0f2340", "#43205f", "#ffe08a"),
    "practice": ("#1a2229", "#3e4c59", "#e8ecef"),
}


def _hex(c: str) -> tuple[int, int, int]:
    c = c.strip().lstrip("#")
    return tuple(int(c[i:i + 2], 16) for i in (0, 2, 4))  # type: ignore[return-value]


def _palette(meta: dict) -> tuple[tuple, tuple, tuple]:
    custom = str(meta.get("palette") or "").strip()
    if custom:
        parts = [p for p in custom.replace(" ", "").split(",") if p]
        if len(parts) == 3:
            return tuple(_hex(p) for p in parts)  # type: ignore[return-value]
    a, b, c = PALETTES.get(meta.get("kind", "meditation"), PALETTES["meditation"])
    return _hex(a), _hex(b), _hex(c)


def _font(size: int) -> ImageFont.ImageFont:
    for name in ("DejaVuSans.ttf", "Arial.ttf", "Helvetica.ttc"):
        try:
            return ImageFont.truetype(name, size)
        except OSError:
            continue
    return ImageFont.load_default(size=size)


def _fmt_minutes(seconds: float) -> str:
    m = max(1, round(seconds / 60))
    return f"{m} min"


def draw_cover(tl: Timeline, out: Path, size: int = 1400) -> dict:
    S = size * 2  # draw large, then shrink for smooth edges
    top, bottom, accent = _palette(tl.meta)
    seed = int(hashlib.sha1(str(tl.meta.get("title", "")).encode()).hexdigest()[:8], 16)

    img = Image.new("RGB", (S, S), top)
    px = ImageDraw.Draw(img)
    for y in range(S):  # vertical gradient
        u = y / (S - 1)
        px.line([(0, y), (S, y)], fill=tuple(int(top[i] + (bottom[i] - top[i]) * u) for i in range(3)))

    # soft glow behind the ring
    glow = Image.new("L", (S, S), 0)
    gd = ImageDraw.Draw(glow)
    cx, cy = S / 2, S * 0.41
    R = S * 0.27
    gd.ellipse([cx - R * 1.25, cy - R * 1.25, cx + R * 1.25, cy + R * 1.25], fill=70)
    glow = glow.filter(ImageFilter.GaussianBlur(S * 0.06))
    img = Image.composite(Image.new("RGB", (S, S), accent), img, glow.point(lambda v: int(v * 0.35)))

    layer = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    acc = (*accent, 255)
    faint = (*accent, 70)
    L = max(1, tl.length)

    def ang(sample: int) -> float:
        return -90 + 360 * sample / L

    def pt(a_deg: float, r: float) -> tuple[float, float]:
        a = math.radians(a_deg)
        return cx + r * math.cos(a), cy + r * math.sin(a)

    # silence ring
    w_thin = max(2, int(S * 0.0025))
    d.ellipse([cx - R, cy - R, cx + R, cy + R], outline=faint, width=w_thin)

    # spoken words as solid arcs
    w = int(S * 0.018)
    for c in tl.captions:
        a0, a1 = ang(c.start), ang(c.end)
        if a1 - a0 < 0.4:
            a1 = a0 + 0.4
        d.arc([cx - R, cy - R, cx + R, cy + R], a0, a1, fill=acc, width=w)

    # breath patterns as waves
    for ev in tl.events:
        if ev.type != "breath":
            continue
        cycle = sum(p["seconds"] for p in ev.data["phases"])
        steps = max(40, int((ev.end - ev.start) / SR * 12))
        pts = []
        for k in range(steps + 1):
            s = ev.start + (ev.end - ev.start) * k / steps
            phase = ((s - ev.start) / SR) % cycle / cycle
            amp = 0.5 - 0.5 * math.cos(2 * math.pi * phase)
            pts.append(pt(ang(int(s)), R + S * 0.012 + amp * S * 0.045))
        d.line(pts, fill=acc, width=max(3, int(S * 0.004)), joint="curve")

    # bells as dots
    for ev in tl.events:
        if ev.type == "bell":
            x, y = pt(ang(ev.start), R + S * 0.075)
            r = S * 0.011
            d.ellipse([x - r, y - r, x + r, y + r], fill=acc)

    # chapter ticks
    for m in tl.chapters:
        a = ang(m.start)
        d.line([pt(a, R - S * 0.035), pt(a, R - S * 0.06)], fill=acc, width=max(3, int(S * 0.003)))

    # a faint inner star field, seeded by the title
    rnd = seed
    for _ in range(60):
        rnd = (1103515245 * rnd + 12345) & 0x7FFFFFFF
        a = (rnd % 3600) / 10
        rnd = (1103515245 * rnd + 12345) & 0x7FFFFFFF
        rr = R * 0.82 * math.sqrt((rnd % 1000) / 1000)
        x, y = pt(a, rr)
        r = S * 0.0014 * (1 + (rnd % 3))
        d.ellipse([x - r, y - r, x + r, y + r], fill=(*accent, 40 + rnd % 60))

    img = Image.alpha_composite(img.convert("RGBA"), layer)
    d = ImageDraw.Draw(img)

    # type
    margin = S * 0.075
    title = str(tl.meta.get("title", ""))
    sub = str(tl.meta.get("subtitle") or "")
    kind = str(tl.meta.get("kind", "")).replace("-", " ").upper()
    small = _font(int(S * 0.026))
    d.text((margin, S * 0.80), f"{kind}  ·  {_fmt_minutes(tl.seconds)}", font=small, fill=(*accent, 220))
    tsize = int(S * 0.062)
    tf = _font(tsize)
    while d.textlength(title, font=tf) > S - 2 * margin and tsize > S * 0.035:
        tsize -= 4
        tf = _font(tsize)
    d.text((margin, S * 0.835), title, font=tf, fill=(255, 255, 255, 245))
    if sub:
        d.text((margin, S * 0.835 + tsize * 1.25), sub, font=_font(int(S * 0.03)), fill=(255, 255, 255, 170))

    img = img.convert("RGB").resize((size, size), Image.LANCZOS)
    img.save(out, "PNG", optimize=True)
    return {"width": size, "height": size}
