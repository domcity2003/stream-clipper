"""Turns a script into one audio track plus a timeline of who speaks when.

Backends (pick with TTS_BACKEND or `--voice-backend`):
  wavs    pre-made audio files, one per line (e.g. made with Qwen3-TTS on another machine): each line dict
          carries a `wav` path. Leading/trailing silence is trimmed.
  kokoro  free, local, Apache 2.0, 54 preset voices (US/UK English plus a few other languages)
  tone    silent-ish test beeps, one pitch per character: for tests and previews, needs no model

Not wired yet: Qwen3-TTS (voice design from a text description, and cloning from a 3-second sample).
It is the plan for the thick-accent guests; run an accent test on it before connecting it here.
"""

import logging
import wave
from pathlib import Path

import numpy as np

log = logging.getLogger(__name__)

SAMPLE_RATE = 24000
LEAD_IN, GAP, TAIL = 0.35, 0.22, 0.6  # seconds of silence before, between and after lines


def _tone(text: str, voice: dict) -> np.ndarray:
    """A beep per word, pitched per character. Duration scales with the words, like speech would."""
    hz = float(voice.get("tone_hz", 140))
    chunks = []
    for w in text.split():
        n = int(SAMPLE_RATE * (0.12 + 0.045 * len(w)))
        t = np.arange(n) / SAMPLE_RATE
        env = np.minimum(1, np.minimum(t, t[-1] - t) / 0.02)  # 20 ms fade in/out
        chunks.append((0.4 * np.sin(2 * np.pi * hz * t) * env).astype(np.float32))
        chunks.append(np.zeros(int(SAMPLE_RATE * 0.05), np.float32))
    return np.concatenate(chunks) if chunks else np.zeros(1, np.float32)


_kokoro_pipes: dict = {}


def _kokoro(text: str, voice: dict) -> np.ndarray:
    try:
        from kokoro import KPipeline
    except ImportError as e:
        raise RuntimeError("Kokoro isn't installed. Run `uv pip install kokoro`, or use "
                           "`--voice-backend tone` for a quick test without real voices.") from e
    name = voice.get("kokoro")
    if not name:
        raise ValueError("character has no `voice.kokoro` preset in characters.yaml")
    lang = "b" if name.startswith("b") else "a"  # kokoro voice ids: a* = American, b* = British
    pipe = _kokoro_pipes.setdefault(lang, KPipeline(lang_code=lang))
    parts = []
    for _, _, audio in pipe(text, voice=name):
        parts.append(audio.detach().cpu().numpy() if hasattr(audio, "detach") else np.asarray(audio))
    return np.concatenate(parts).astype(np.float32)


def _qwen3(text: str, voice: dict) -> np.ndarray:
    raise RuntimeError("The Qwen3-TTS backend isn't wired yet. Use kokoro for now (see clipper/voice.py).")


def load_wav(path: str | Path) -> np.ndarray:
    """Any audio file -> mono float32 at SAMPLE_RATE, with edge silence trimmed (TTS adds padding)."""
    import subprocess

    raw = subprocess.run(["ffmpeg", "-v", "error", "-i", str(path), "-ac", "1", "-ar", str(SAMPLE_RATE), "-f", "f32le", "-"],
                         capture_output=True, check=True).stdout
    audio = np.frombuffer(raw, np.float32).copy()
    loud = np.flatnonzero(np.abs(audio) > 0.01)
    if len(loud) == 0:
        return audio
    pad = int(SAMPLE_RATE * 0.06)
    return audio[max(loud[0] - pad, 0): loud[-1] + pad]


BACKENDS = {"kokoro": _kokoro, "tone": _tone, "qwen3": _qwen3}


def word_times(text: str, start: float, end: float) -> list[dict]:
    """Spread a line's words across its duration by length. Good enough for captions, and free:
    no speech recognition needed because we already know the text and the exact line timing."""
    words = text.split()
    if not words:
        return []
    weights = np.array([len(w) + 1 for w in words], float)
    edges = start + np.concatenate([[0], np.cumsum(weights)]) / weights.sum() * max(end - start - 0.04, 0.1)
    return [{"w": w, "s": round(float(edges[i]), 2), "e": round(float(edges[i + 1]), 2)} for i, w in enumerate(words)]


def write_wav(path: Path, audio: np.ndarray) -> None:
    pcm = (np.clip(audio, -1, 1) * 32767).astype("<i2")
    with wave.open(str(path), "wb") as f:
        f.setnchannels(1)
        f.setsampwidth(2)
        f.setframerate(SAMPLE_RATE)
        f.writeframes(pcm.tobytes())


def synthesize(lines: list[dict], characters: dict[str, dict], out_wav: Path, backend: str = "kokoro") -> dict:
    """`lines` = [{speaker, text}]; `characters` maps id -> character config. Writes `out_wav` and returns
    {"sample_rate", "duration", "lines": [{speaker, text, start, end, words}]}."""
    if backend not in BACKENDS and backend != "wavs":
        raise ValueError(f"unknown voice backend '{backend}' (choose from {', '.join(BACKENDS)})")
    speak = BACKENDS.get(backend)
    out_wav.parent.mkdir(parents=True, exist_ok=True)
    pieces, timeline = [np.zeros(int(SAMPLE_RATE * LEAD_IN), np.float32)], []
    t = LEAD_IN
    for line in lines:
        char = characters[line["speaker"]]
        audio = load_wav(line["wav"]) if backend == "wavs" else speak(line["text"], char.get("voice", {}))
        dur = len(audio) / SAMPLE_RATE
        timeline.append({"speaker": line["speaker"], "text": line["text"], "start": round(t, 3),
                         "end": round(t + dur, 3), "words": word_times(line["text"], t, t + dur)})
        pieces += [audio, np.zeros(int(SAMPLE_RATE * GAP), np.float32)]
        t += dur + GAP
    pieces[-1] = np.zeros(int(SAMPLE_RATE * TAIL), np.float32)
    t += TAIL - GAP
    full = np.concatenate(pieces)
    peak = float(np.abs(full).max()) or 1.0
    write_wav(out_wav, full * min(1.0, 0.9 / peak))
    log.info("Voiced %d lines, %.1fs (%s)", len(lines), t, backend)
    return {"sample_rate": SAMPLE_RATE, "duration": round(t, 3), "lines": timeline}


def envelope(wav_path: Path, fps: int) -> np.ndarray:
    """Loudness per video frame, 0 to 1. Drives mouth openness (2D) or the jaw bone (Blender)."""
    with wave.open(str(wav_path), "rb") as f:
        pcm = np.frombuffer(f.readframes(f.getnframes()), "<i2").astype(np.float32) / 32768
    hop = SAMPLE_RATE // fps
    n = len(pcm) // hop
    rms = np.sqrt((pcm[: n * hop].reshape(n, hop) ** 2).mean(axis=1))
    ref = np.percentile(rms[rms > 0.005], 90) if (rms > 0.005).any() else 1.0
    return np.clip(rms / ref, 0, 1)
