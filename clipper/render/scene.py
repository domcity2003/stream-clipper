"""Turns a voiced timeline into a shot list. This is the contract between the writing side and any renderer:
the 2D test renderer (puppet.py) and, later, the Blender renderer both read the same scene.json.

Shot types:
  wide      everyone in frame
  speaker   close-up on whoever is talking
  reaction  close-up on a listener while the speaker keeps talking
"""

import json
import random
from pathlib import Path

FPS = 30
SIZE = (1080, 1920)
WIDE_OPEN = 0.9          # seconds of wide establishing shot (inside the opening silence + first words)
SPLIT_OVER = 4.5         # lines longer than this get a cut to a wide shot halfway through
REACTION_OVER = 3.0      # lines longer than this end on a quick reaction shot
REACTION_LEN = 0.8


def build_shots(timeline: dict, cast_ids: list[str], rng: random.Random | None = None) -> list[dict]:
    rng = rng or random.Random(0)
    total = timeline["duration"]
    shots: list[dict] = [{"type": "wide", "start": 0.0, "end": min(WIDE_OPEN, total), "focus": None}]

    def add(kind: str, start: float, end: float, focus: str | None):
        start = max(start, shots[-1]["end"])
        if end - start < 0.2:
            return
        if shots[-1]["type"] == kind and shots[-1]["focus"] == focus:
            shots[-1]["end"] = end
        else:
            shots.append({"type": kind, "start": round(start, 3), "end": round(end, 3), "focus": focus})

    for line in timeline["lines"]:
        s, e, who = line["start"], line["end"], line["speaker"]
        listeners = [c for c in cast_ids if c != who]
        dur = e - s
        if dur > SPLIT_OVER:
            mid = s + dur / 2
            add("speaker", s, mid, who)
            add("wide", mid, mid + 1.0, None)
            add("speaker", mid + 1.0, e, who)
        elif dur > REACTION_OVER and listeners:
            add("speaker", s, e - REACTION_LEN, who)
            add("reaction", e - REACTION_LEN, e, rng.choice(listeners))
        else:
            add("speaker", s, e, who)
    shots[-1]["end"] = total  # hold the last shot through the tail
    # close any gaps (the pauses between lines) by extending the previous shot
    for a, b in zip(shots, shots[1:]):
        a["end"] = b["start"]
    return [{**s, "start": round(s["start"], 3), "end": round(s["end"], 3)} for s in shots if s["end"] > s["start"]]


def place_broll(timeline: dict, cards: list[dict]) -> list[dict]:
    """Cards say which line they appear in: {"line": 0, "offset": 0.4, "dur": 2.6, ...card fields}."""
    out = []
    for c in cards:
        ln = timeline["lines"][c["line"]]
        start = ln["start"] + c.get("offset", 0.0)
        end = min(start + c.get("dur", 2.5), timeline["duration"])
        out.append({**{k: v for k, v in c.items() if k not in ("line", "offset", "dur")},
                    "start": round(start, 3), "end": round(end, 3)})
    return out


def build_scene(timeline: dict, cast: list[dict], hook: str, disclosure: str, audio: str,
                rng: random.Random | None = None, broll: list[dict] | None = None, tag: str | None = None) -> dict:
    ids = [c["id"] for c in cast]
    extra = {"broll": place_broll(timeline, broll)} if broll else {}
    if tag is not None:
        extra["tag"] = tag
    return {**extra, "fps": FPS, "size": list(SIZE), "duration": timeline["duration"], "audio": audio, "hook": hook,
            "disclosure": disclosure, "cast": cast, "timeline": timeline, "shots": build_shots(timeline, ids, rng)}


def save(scene: dict, path: Path) -> Path:
    path.write_text(json.dumps(scene, indent=2))
    return path
