# ep2 voice notes (2026-12-20)

**Engine: Chatterbox TTS (ResembleAI, MIT), chatterbox-tts from PyPI, CPU only, no fallback needed.**
- Settings: exaggeration=0.65, cfg_weight=0.3, default sampling. Voice clone from voice_tests/a_tito_host.wav (Tito, T) and voice_tests/f_new_york.wav (guest, G).
- Output: mono WAV, 24000 Hz. Model load 7.7 s. Venv C:\Users\DomBa\.venvs\chatter (Python 3.11, ~1.7 GB), models ~3 GB in the Hugging Face cache. Nothing paid.

| file | seconds to generate | audio seconds |
|---|---|---|
| 01_G | 80.4 | 8.4 |
| 02_T | 40.6 | 5.1 |
| 03_G | 23.8 | 2.8 |
| 04_T | 24.7 | 2.7 |
| 05_G | 15.6 | 1.6 |
| 06_T | 102.2 | 10.6 |
| 07_G | 29.3 | 3.6 |
| 08_T | 84.0 | 9.8 |
| 09_G | 23.8 | 2.4 |

Total ~425 s generation, ~47 s of audio.

Errors: first run failed at load (perth watermarker was None because pkg_resources was missing); fixed with setuptools<81 in the venv. Harmless warnings only (Windows symlinks, sdpa attention).
Not checked: I cannot listen. Whether pacing and emotion sound natural, and how "S and P" / "sixty-eight ninety-three" are read, needs Dom's ear. Chatterbox embeds an inaudible Perth watermark by design.
