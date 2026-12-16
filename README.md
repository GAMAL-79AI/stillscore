# Stillscore

**Write a meditation like sheet music. Get an app-ready session pack. Free, on your own computer.**

![A Stillscore score on the left and the pack it renders on the right](docs/img/hero.png)

## See it in action

**Score to sound:** a `.still` score renders into a pack, then the session plays with captions in sync.



https://github.com/user-attachments/assets/8b088fe0-d208-40b7-b373-36063149f6e2

**Listen:** the opening of the Box Breathing sample, voiced locally with a free Kokoro voice.



https://github.com/user-attachments/assets/193f2479-87f9-4755-ac30-1c3e95d93bbd



Text-to-speech can already read a meditation script out loud. That's the easy
10%. The rest is what makes a session feel finished: silences that are exactly
as long as you meant, a breath pattern that holds for seven seconds every
time, a bell that rings out under the next line, rain that dips while the
voice speaks, captions, chapters, cover art, consistent loudness, and a file
your app can actually import.

Stillscore is a compiler for guided practices. You write a `.still` score, and
it renders a **pack**: one folder with the mastered audio and everything an
app needs to play it well.

- **Free voices, locally.** [Kokoro-82M](https://huggingface.co/hexgrad/Kokoro-82M) (Apache-2.0) runs on your CPU. No API keys, no per-minute bill, nothing uploaded.
- **Exact timing.** `[breath 4-7-8 x4]` is 76.000 seconds of perfectly placed in, hold and out, with an optional pacing tone and spoken cues.
- **Sound layers.** Rain, ocean, stream, pink and brown noise, a warm drone, singing bowls, chimes and binaural beats. All synthesised, so there are no sample licences to track.
- **Mastered for apps.** The voice is set to the same loudness in every session (-16 LUFS by default), with a true-peak ceiling.
- **A pack, not just an MP3.** Captions (VTT and SRT), chapters (embedded and VTT), 1400 px cover art drawn from the session, waveform peaks, transcript and a `manifest.json` with a published [JSON Schema](stillscore/pack-v1.schema.json).
- **One format for every practice.** Meditations, breathwork, sleep countdowns, body scans and affirmations.

## Thirty seconds to a session

```bash
git clone https://github.com/GAMAL-79AI/stillscore.git && cd stillscore
pip install -e .          # Python 3.10+, plus ffmpeg on your PATH
stillscore setup          # downloads the free voice model once (about 350 MB)
stillscore render examples/box-breathing.still --zip
```

```
  Box Breathing  ·  2:14  ·  voice -16.0 LUFS, peak -2.1 dBTP
  pack: packs/box-breathing/  (3 chapters, 12 captions)
  zip:  packs/box-breathing.stillpack.zip
  rendered in 20.0s
```

Listen to the result in [`samples/box-breathing/`](samples/box-breathing).

Prefer a window to a terminal? `stillscore serve` opens **Stillscore Studio** in
your browser: write on the left, see the timeline laid out, render, play it
back with live captions and chapters, and download the pack.

## The score

```
---
title: Evening Unwind
kind: meditation
voice: af_heart
bed: drone
---

# Arrive
Welcome. Find a position you can rest in for the next few minutes.
Let your hands be heavy, and let your eyes close.
[pause 4s]
[bell soft]

# Settle the breath
Take one slow breath in through the nose.
[breath 4-6 x3]

# Let the day go
[bed rain]
Picture setting it down on a shelf, where it will wait for you until tomorrow.
[pause 20s]

# Return
When you're ready, open your eyes.
[bell x2 every=5s]
```

| You write | You get |
|---|---|
| a plain line | spoken words, one caption per sentence |
| `# Chapter` | a chapter mark in the MP3, the VTT and the manifest |
| `[pause 5s]` | exact silence (`1m30s`, `90` and `2m` work too) |
| `[breath 4-7-8 x4]` | timed breath pattern. Presets: `box`, `478`, `coherent`, `calm`, `sigh`. Options: `cues=first\|all\|none`, `tones=on\|off` |
| `[bell]` `[bell soft]` `[chime]` | a struck bowl or chime that rings out naturally |
| `[count 10..1 every=6s]` | numbers on a fixed grid, for sleep countdowns |
| `[bed ocean]` `[bed off]` | crossfade the sound bed from here |
| `[voice am_michael]` `[speed 0.85]` | change voice or pace mid-session |

Full reference: [docs/score-format.md](docs/score-format.md). Check a score
without rendering a voice:

```
$ stillscore check examples/box-breathing.still

  Box Breathing  (breathwork, voice af_heart, bed pink)
  about 2:22 long (spoken parts are estimated until you render)

  ── Arrive
    0:02  Sit tall, and let your shoulders drop away from your ears.
    0:07  Rest your hands wherever they feel easy.
    0:10  [pause 3s]
    ...
  ── Breathe
    0:33  [breath box x5]  in 4s-hold 4s-out 4s-rest 4s
```

## The pack

```
box-breathing/
  manifest.json     everything an app needs (schema: stillscore/pack-v1.schema.json)
  audio.mp3         mastered; chapters and cover embedded
  captions.vtt/.srt one cue per sentence, timed from the render
  chapters.vtt      chapter track
  cover.png         1400 x 1400, drawn from the session itself
  waveform.json     1000 peaks for your scrubber
  transcript.txt    plain text by chapter
  score.still       the source, to rebuild or edit later
```

The manifest's `timeline` lists every speech, pause, bell and breath phase
with exact times, so your app can animate a breathing circle or a countdown in
perfect sync with the audio. Integration snippets for the web, iOS and Android
are in [docs/pack-format.md](docs/pack-format.md).

Because a pack is just static files, it fits any membership setup you already
have: put the folder behind signed URLs and hand the manifest to members.

## Covers that are drawn from the session

The ring is the whole session read clockwise: solid arcs are spoken words,
waves are breath patterns, dots are bells, ticks are chapters. No two sessions
look the same.

| | | |
|---|---|---|
| ![](docs/img/cover-evening-unwind.jpg) | ![](docs/img/cover-drift.jpg) | ![](docs/img/cover-4-7-8-wind-down.jpg) |
| ![](docs/img/cover-body-scan.jpg) | ![](docs/img/cover-morning-intentions.jpg) | ![](docs/img/cover-box-breathing.jpg) |

## Voices and sound beds

```bash
stillscore voices   # 54 Kokoro voices across English, Spanish, French, Italian, Portuguese, Hindi, Japanese and Mandarin
stillscore beds     # rain, ocean, stream, pink, brown, drone
```

## How it works

```
 .still score ──► parser ──► timeline (48 kHz sample grid)
                               │  speech: Kokoro, one clip per sentence
                               │  breath / pauses / counts: exact sample counts
                               │  bells, tones, beds, binaural: synthesised
                               ▼
                         block mixer (30 s blocks, flat memory)
                               │  bed ducks under the voice using known speech times
                               ▼
                 ffmpeg: speech-gated loudness ► MP3/M4A + chapters + cover
                               ▼
                    pack folder + manifest.json (+ .stillpack.zip)
```

Long sessions are cheap: beds are seamless 60-second loops and the mixer works
in blocks, so a two-hour sleep track uses no more memory than a two-minute one.

## Commercial use

Stillscore is MIT. It ships no model weights, samples or fonts. The voice
model, Kokoro-82M, is published under Apache-2.0, and every other sound is
generated by Stillscore's own code. Each manifest records the model and
licence used. Details and caveats: [THIRD_PARTY.md](THIRD_PARTY.md).

## Roadmap

- More voice engines (Piper and others) behind the same `--engine` flag
- `[repeat]` blocks and per-line emphasis
- HLS output for streaming
- A tiny player SDK that reads `manifest.json`

## Development

```bash
pip install -e ".[dev]"
pytest                    # runs with the preview voice, no model download needed
stillscore render examples/drift-to-sleep.still --engine preview   # timing-only render
```

Contributions are welcome: new sound beds, voice engines, example scores and
importers for app frameworks are especially useful.
