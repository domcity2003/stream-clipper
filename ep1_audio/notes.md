# ep1 voice notes (2026-12-20)

**Method: CLONE** (Qwen3-TTS-12Hz-0.6B-Base, CPU, float32, language English). Worked on the first attempt; no fallback to VoiceDesign.
- Tito = clone of voice_tests/a_tito_host.wav; Guest = clone of voice_tests/f_new_york.wav (note: file is f_new_york, not f_newyork).
- Reference text for both: "Check it out yourself and decide. Don't just take a dog's word for it."
- Output: mono WAV, native sample rate 24000 Hz.
- Model in C:\Users\DomBa\.venvs\voicetest_models\base06 (download ~3.5 min). Model load 2.3 s.

| file | seconds to generate | audio seconds |
|---|---|---|
| 01_G | 56.0 | 7.5 |
| 02_T | 83.1 | 11.0 |
| 03_G | 25.2 | 2.9 |
| 04_T | 103.0 | 13.3 |
| 05_G | 32.0 | 3.4 |
| 06_T | 69.1 | 7.8 |
| 07_G | 26.5 | 2.7 |

Total ~395 s generation, ~48.6 s of audio.

Errors: none. Harmless warnings only (flash-attn missing, SoX missing, pad_token_id notice).
Not checked: I cannot judge by ear whether the voices match the samples or sound natural. Dom needs to listen. Numbers like "S and P" were typed as given and may be read oddly.
