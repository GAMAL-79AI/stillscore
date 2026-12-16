# The pack format

Every render produces one folder, and optionally the same folder as a
`.stillpack.zip`. Everything an app needs is in `manifest.json`, described by
[`stillscore/pack-v1.schema.json`](../stillscore/pack-v1.schema.json).

```
box-breathing/
  manifest.json      the description below
  audio.mp3          mastered audio; chapters (ID3 CHAP) and cover embedded
  audio.m4a          only with --format mp3,m4a
  captions.vtt       one cue per sentence
  captions.srt       same captions, SRT
  chapters.vtt       WebVTT chapter track
  cover.png          1400 x 1400
  waveform.json      { bins, duration_ms, peaks[0..1] }
  transcript.txt     plain text, by chapter
  score.still        the source
```

## What an app reads

```jsonc
{
  "format": "stillscore.pack",
  "format_version": 1,
  "id": "box-breathing",            // stable: use it as your content id
  "title": "Box Breathing",
  "kind": "breathwork",
  "duration_ms": 134139,
  "audio": [{ "path": "audio.mp3", "mime": "audio/mpeg", "bytes": 2900759, "sha256": "…" }],
  "loudness": { "speech_lufs": -16.0, "integrated_lufs": -18.2, "true_peak_dbtp": -2.1 },
  "headphones_recommended": false,
  "captions": [{ "path": "captions.vtt", "format": "webvtt", "language": "en" }],
  "chapters": [{ "title": "Arrive", "start_ms": 0, "end_ms": 27976 }, …],
  "cover": { "path": "cover.png", "width": 1400, "height": 1400 },
  "timeline": [
    { "type": "speech", "start_ms": 2000, "end_ms": 5329, "text": "Sit tall, …" },
    { "type": "breath", "start_ms": 27976, "end_ms": 107976, "pattern": "box", "rounds": 5,
      "phases": [{ "phase": "in", "seconds": 4 }, { "phase": "hold", "seconds": 4 }, …] },
    { "type": "bell", "start_ms": 122139, "end_ms": 125139, "kind": "bowl", "strikes": 1 }
  ],
  "voice": { "engine": "kokoro", "model": "Kokoro-82M v1.0 (ONNX)", "model_license": "Apache-2.0", "voices": ["af_heart"] }
}
```

Rules an importer can rely on:

* Every file entry has `path`, `bytes` and `sha256`. Paths are relative and never leave the folder.
* `chapters` are in order, touch end to start, begin at 0 and end at `duration_ms`.
* `timeline` times are exact: the breath phases in the manifest are the phases in the audio.
* `format_version` changes only when a field is removed or changes meaning. New fields may appear in v1.

Check a pack with `stillscore validate path/to/pack` (it also runs the JSON
Schema when `jsonschema` is installed).

## Using a pack

### Web

```html
<audio controls src="box-breathing/audio.mp3">
  <track kind="captions" srclang="en" src="box-breathing/captions.vtt" default>
  <track kind="chapters" srclang="en" src="box-breathing/chapters.vtt">
</audio>
```

### Breath animation in sync

The `timeline` makes a breathing circle trivial, in any framework:

```js
function breathState(manifest, tMs) {
  const ev = manifest.timeline.find(e => e.type === "breath" && tMs >= e.start_ms && tMs < e.end_ms);
  if (!ev) return null;
  const cycle = ev.phases.reduce((s, p) => s + p.seconds * 1000, 0);
  let t = (tMs - ev.start_ms) % cycle;
  for (const p of ev.phases) {
    const len = p.seconds * 1000;
    if (t < len) return { phase: p.phase, progress: t / len }; // scale your circle from this
    t -= len;
  }
}
```

### iOS (AVFoundation)

```swift
let item = AVPlayerItem(url: packURL.appendingPathComponent("audio.mp3"))
let player = AVPlayer(playerItem: item)
// Chapters are embedded as ID3 CHAP frames; or read manifest.chapters directly.
// Captions: parse captions.vtt, or use the timeline's speech events.
```

### Android (Media3 / ExoPlayer)

```kotlin
val media = MediaItem.Builder()
  .setUri(packUri.buildUpon().appendPath("audio.mp3").build())
  .setSubtitleConfigurations(listOf(
    MediaItem.SubtitleConfiguration.Builder(packUri.buildUpon().appendPath("captions.vtt").build())
      .setMimeType(MimeTypes.TEXT_VTT).setLanguage("en").build()))
  .build()
player.setMediaItem(media)
```

### Gating for paid members

A pack is static files, so it works with any storage you already use: put the
folder behind signed URLs (S3, R2, GCS, Supabase Storage, Firebase Storage) and
hand the manifest to members only. The `id` stays the same when you re-render
a score, so saved progress and favourites keep working.
