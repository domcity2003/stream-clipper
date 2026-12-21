# Voice pack (2026-12-21)

Original voices designed from text; no real person imitated, no cloning, no pitch/speed edits.
Model: Qwen3-TTS-12Hz-1.7B-VoiceDesign, CPU float32, language English, 24 kHz. Same setup as assets\tito_voices. `torch.manual_seed(seed)` before each take.
Two takes per voice (seeds 101, 202). Kept the take with the wider pitch range (p90/p10 of voiced frames, in semitones, crude autocorrelation); ear should still decide. All takes are in takes\, numbers in log.json.

| voice | line | kept seed | kept secs | range st (s101 / s202) | median Hz (s101 / s202) |
|---|---|---|---|---|---|
| tito_a | The market is a casino where the house is also a golden retriever. | 101 | 6.6 | 14.4 / 5.9 | 146 / 87 |
| tito_b | The market is a casino where the house is also a golden retriever. | 101 | 4.7 | 12.2 / 8.9 | 216 / 247 |
| g_ny | Bro, a golden retriever would've sold the top. | 202 | 2.2 | 7.8 / 10.5 | 188 / 261 |
| g_jam | Bro, a golden retriever would've sold the top. | 101 | 3.0 | 9.8 / 9.0 | 200 / 156 |
| g_brit | Bro, a golden retriever would've sold the top. | 101 | 3.8 | 10.7 / 3.7 | 120 / 149 |
| g_tex | Bro, a golden retriever would've sold the top. | 101 | 3.5 | 7.0 / 5.5 | 104 / 112 |
| g_aus | Bro, a golden retriever would've sold the top. | 101 | 2.8 | 11.0 / 10.6 | 231 / 189 |
| g_fr | Bro, a golden retriever would've sold the top. | 101 | 3.7 | 13.1 / 7.7 | 171 / 157 |
| g_sing | Bro, a golden retriever would've sold the top. | 202 | 2.6 | 8.0 / 9.2 | 343 / 316 |

## Exact instructions

- tito_a: "Male, 40s. Extremely deep bass voice, very low pitch, chest resonance, like a large heavy-set man, gravelly. Extremely slow, booming, raspy Southern delivery, big-chested."
- tito_b: "Male, 30s. Deep, loud voice. Fast hype-man energy, laughing between phrases, animated and playful, big expressive intonation."
- g_ny: "Male, 30s. Loud, fast, street-wise New York accent, brash and punchy."
- g_jam: "Male, 30s. Warm, rhythmic Jamaican accent, playful and musical."
- g_brit: "Male, 40s. Posh, dry British accent, deadpan, understated."
- g_tex: "Male, 50s. Slow Texas drawl, gruff, laid back."
- g_aus: "Male, 30s. Loud, cheerful Australian accent, friendly and upbeat."
- g_fr: "Male, 40s. Dramatic, smug French accent, theatrical."
- g_sing: "Male, 20s. High-energy, squeaky, excitable voice, fast and bouncy."

## Caveats
- Guest line is only 8 words, so guest clips run ~2-4 s, shorter than the 4-8 s target. Tito clips are 4-7 s.
- Median pitch is not always low for the deep voices: tito_a kept seed 101 is 146 Hz (wide range) while seed 202 is 87 Hz (deeper, flatter). Listen to both if depth matters more than expression.
- I cannot hear audio; accent/emotion quality is unjudged.