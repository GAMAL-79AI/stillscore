# The score format (`.still`)

A score is plain text. A small header sets the session up, then the body is
read top to bottom like a script.

```
---
title: Evening Unwind
kind: meditation
voice: af_heart
bed: drone
---

# Arrive
Welcome. Find a position you can rest in.
[pause 4s]
[bell soft]
```

## Body

| You write | What happens |
|---|---|
| `Any plain line.` | Spoken. Each sentence becomes its own caption, timed from the render. |
| a blank line | Starts a new paragraph: the next line waits `paragraph_gap` instead of `line_gap`. |
| `# Title` | Starts a chapter. Chapters go into the MP3, `chapters.vtt` and the manifest. |
| `// note` | A note to yourself. Never spoken. |
| `[pause 5s]` | Exact silence. Also `[pause 1m30s]`, `[pause 90]`, `[silence 2m]`. |
| `[breath 4-7-8 x4]` | A breath pattern, timed to the sample. See below. |
| `[bell]` | A singing bowl. `[bell soft]`, `[chime]`, `[bell x3 every=5s]`. |
| `[count 10..1 every=6s]` | Speaks numbers on a fixed grid. Counts up or down, up to 100 numbers. |
| `[bed rain]` | Crossfades the sound bed from here. `[bed off]` fades it out. |
| `[voice am_michael]` | Switches voice from here on. |
| `[speed 0.85]` | Changes speaking speed from here on (0.5 to 2.0). |

A directive sits alone on its line, inside square brackets.

### Breath patterns

Write the phase lengths in seconds, joined by `-`:

| Parts | Phases |
|---|---|
| 2 | in, out (`4-6`) |
| 3 | in, hold, out (`4-7-8`) |
| 4 | in, hold, out, rest (the hold after breathing out) (`4-4-4-4`) |

Presets: `box` (4-4-4-4), `478` or `relax` (4-7-8), `coherent` or `resonant`
(5.5-5.5), `calm` (4-6), `sigh` (2-1-6).

Options:

* `x5` — number of rounds (default 1).
* `cues=first|all|none` — speak "Breathe in", "Hold", "Breathe out" on the
  first round only (default), on every round ("In", "Hold", "Out" after the
  first), or never. A cue that wouldn't fit inside its phase is left out and
  you get a note.
* `tones=on|off` — a soft pacing tone that rises on the in-breath, holds, and
  falls on the out-breath (default on).

Phase lengths are exact. `[breath 4-7-8 x4]` is always 76.000 seconds.

## Header

All keys are optional.

| Key | Default | Meaning |
|---|---|---|
| `title` | Untitled practice | Shown in players and on the cover. |
| `subtitle` | | Second line on the cover, album tag in the MP3. |
| `kind` | meditation | meditation, breathwork, sleep, body-scan, affirmations, visualization, practice. Sets the cover colours. |
| `author` | | Artist tag. |
| `description`, `tags` | | Copied into the manifest. Tags are comma separated. |
| `id` | slug of the title | Folder name and manifest id. Keep it stable if your app stores progress by id. |
| `language` | en-us | Passed to the voice. Pick a voice that speaks it. |
| `voice` | af_heart | See `stillscore voices`. |
| `speed` | 0.9 | 0.5 to 2.0. Guided sessions usually sound best between 0.8 and 0.95. |
| `line_gap` | 0.7 | Seconds between lines in a paragraph. |
| `paragraph_gap` | 2.0 | Seconds between paragraphs. |
| `bed` | off | rain, ocean, stream, pink, brown, drone, or off. |
| `bed_level` | -24 | Bed level in dB relative to the voice. |
| `duck` | 8 | How many dB the bed dips while the voice speaks. |
| `binaural` | off | Beat frequency in Hz, e.g. `6` (theta) or `3` (delta). Needs headphones; the manifest says so. |
| `binaural_carrier` | 200 | Left-ear tone in Hz; the right ear gets carrier + beat. |
| `binaural_level` | -30 | dB relative to the voice. |
| `loudness` | -16 | Target loudness of the **voice** in LUFS. Try -18 to -20 for sleep. |
| `true_peak` | -1.5 | Ceiling in dBTP. |
| `lead_in` | 2 | Seconds of bed before the first word. |
| `tail` | 6 | Seconds after the last sound, with a slow fade. |
| `bitrate` | 160k | Audio bitrate. |
| `palette` | by kind | Three hex colours for the cover: `#top,#bottom,#accent`. |

## Loudness, in one paragraph

Stillscore measures loudness on the spoken parts only, then moves the whole
session by one gain. A session with long silences and a session with none end
up with the voice at exactly the same level, which is what listeners notice
when they play one session after another in your app. A limiter only touches a
rare peak above the ceiling. The manifest records both the voice loudness and
the whole-programme loudness.
