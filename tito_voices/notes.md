# Tito voice candidates, round 2 (2026-12-20)
Original voices designed from text. No real person imitated or cloned, no pitch/speed edits.
Model: Qwen3-TTS-12Hz-1.7B-VoiceDesign, CPU float32, English, 24 kHz. Seed set with torch.manual_seed(seed) before each take.
Line: "Yeah. And now everybody on the internet's a genius. Where were these guys on Tuesday?"
Shared depth prefix (added to every style): "Extremely deep bass voice, very low pitch, chest resonance, like a large heavy-set man, subterranean, gravelly."

## Exact instructions
- tito_1: "Male, 40s. <prefix> Slow booming delivery, raspy, Southern hip-hop cadence, larger-than-life hype-man energy."
- tito_2: "Male, 40s. <prefix> Laid-back Southern drawl, warm and amused, talks like a hype man at a radio show."
- tito_3: "Male, 30s. <prefix> Fast hype energy, loud and confident, a little hoarse, Atlanta-style cadence."

## Median pitch per take (Hz, rough autocorrelation, same method on all; lower = deeper)
| style | s11 | s22 | s33 | s44 | kept |
|---|---|---|---|---|---|
| tito_1 | 131 | **118** | 126 | 136 | seed 22 |
| tito_2 | 136 | **113** | 161 | 137 | seed 22 |
| tito_3 | **112** | 129 | 133 | 159 | seed 11 |
Reference: old a_tito_host.wav 93 Hz; round 1 takes were 179 / 137 / 209 Hz (in old\).

Target was under ~110 Hz. None reached it; best are 112-118 Hz. All 12 takes are in takes\ (log.json has numbers). Pitch check is crude, so the ear decides.
