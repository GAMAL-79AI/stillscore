# Third-party components and licences

Stillscore's own code is MIT licensed (see `LICENSE`). It does not ship any
model weights, voice files, fonts or audio samples. Here is everything it uses,
and where each licence applies.

| Component | Used for | Licence | Shipped in this repo? |
|---|---|---|---|
| [Kokoro-82M](https://huggingface.co/hexgrad/Kokoro-82M) model weights and voices | Speech | Apache-2.0 | No. `stillscore setup` downloads them to your machine. |
| [kokoro-onnx](https://github.com/thewh1teagle/kokoro-onnx) | Runs Kokoro on CPU | MIT | No, installed from PyPI |
| espeak-ng (pulled in by kokoro-onnx's phonemizer) | Turning text into phonemes | GPL-3.0 | No, installed from PyPI as a separate program |
| [ONNX Runtime](https://github.com/microsoft/onnxruntime) | Model inference | MIT | No, installed from PyPI |
| NumPy, soundfile, Pillow | Audio maths, WAV files, cover art | BSD / MIT-CMU style | No, installed from PyPI |
| FFmpeg | Loudness, MP3/M4A encoding, chapters | LGPL/GPL depending on your build | No, you install it |

## Sounds

Every bell, breath tone, binaural tone and sound bed is synthesised by
`stillscore/sounds.py` at render time. There are no recorded samples, so there
is no third-party audio licence to track in a pack.

## Using rendered packs commercially

This is not legal advice. As of this release, the Kokoro-82M weights are
published under Apache-2.0, which permits commercial use, and Stillscore adds
no restrictions of its own to the audio you render. Check the model card for
the current terms before you sell or gate access to sessions, and keep the
`voice` block of each `manifest.json`, which records the model and licence
used for that pack.
