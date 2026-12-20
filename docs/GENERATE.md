# Original episodes (the talkin_dogs account)

`./clip generate <campaign>` writes, voices and renders a dog-podcast episode about a sponsor and puts it in the
review queue as a normal clip. Nothing is posted until a person approves it.

```
campaign (mode: original, brief) + config/characters.yaml
  -> brain/script.py     script, checked for banned claims and a spoken sponsor disclosure
  -> voice.py            one audio track + timeline (who speaks when, word timing, loudness)
  -> render/scene.py     shot list -> scene.json   <- the contract every renderer reads
  -> render/puppet.py    flat 2D TEST renderer (works anywhere)      [Blender renderer: not built yet]
  -> generate.py         copy (with #ad / disclosure) -> clip in status 'review'
```

## Try it

```bash
./clip generate example_original --script-only                 # just print a script
./clip generate example_original --voice-backend tone --guests 2   # full test video with beep voices
./clip generate <campaign> --topic "why traders watch odds"    # real voices (needs Kokoro, see below)
```

Set `CAPTION_FONT` on non-Mac machines (default is a macOS font path). Output lands in `data/out/episode_<id>/`:
`script.json`, `voice.wav`, `scene.json`, plus `episode_<id>.mp4` beside it.

## Voices

- `kokoro` (default): free, local, Apache 2.0. `uv pip install kokoro`. Only US and UK English accents.
- `tone`: silent-ish beeps for tests.
- Qwen3-TTS (designed voices for thick accents, cloned host voice) is the plan but **not wired yet**. Run an
  accent test on it first; its accent control is claimed but unproven.

## Characters

Copy `config/characters.example.yaml` to `config/characters.yaml`. The host is in every episode; 1-3 guests are
drawn per episode and recently used guests are skipped while others remain, so a bigger guest list means fewer repeats.

## Safety rules the code enforces

- Banned words (built-in list plus the brief's `banned_claims`): guaranteed, risk-free, bet, parlay, and so on.
- The script must say, out loud, that the named sponsor is paying for the spot, and must include one honest limitation or risk (Rogan-style: clearly paid, still objective).
- The disclosure text from the brief is burned into the video and put first in the caption.
- If the campaign's own talking points break a rule, generation stops and says to fix the brief.
You still need the platform's paid-partnership toggle on each post, and each brief must allow original AI videos.

## Look and next renderers

Dom's reference image (photoreal bulldog host Tito and a Doberman guest, blue-curtain studio, 9:16 two-shot) is the style
anchor. The plan is consistent AI stills (Gemini Nano Banana, edited from the reference) animated from the voice track with
InfiniteTalk in ComfyUI, one mask per speaker. `scene.json` already carries the cast, shots and audio timeline for that.
Not built yet: `render/comfyui.py` (send stills + audio to a local ComfyUI workflow) and `render/stills.py` (a no-GPU fallback
that cuts between close-up stills with zooms). Photoreal dogs likely need TikTok's AI-generated label on every post.
