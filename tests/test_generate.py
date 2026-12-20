"""Original-episode path: script rules, voices + timeline, shot list, and one full render with test voices."""

import json
import random
import subprocess
from pathlib import Path

import pytest

from clipper import db, generate
from clipper.brain import script as script_mod
from clipper.brain.script import DEFAULT_BANNED, Script, ScriptLine, banned_hits, check, fallback, pick_cast
from clipper.render.scene import build_shots
from clipper.voice import envelope, synthesize, word_times

CHARS = {
    "host": {"id": "host", "name": "Tito", "voice": {"tone_hz": 110}, "color": "#b98b5e", "accessories": ["glasses"]},
    "guests": [
        {"id": "g1", "name": "A", "personality": "gruff", "voice": {"tone_hz": 130}, "color": "#888888"},
        {"id": "g2", "name": "B", "personality": "sing-song", "voice": {"tone_hz": 150}, "color": "#e0b050"},
        {"id": "g3", "name": "C", "personality": "slow", "voice": {"tone_hz": 100}, "color": "#c07a4a"},
    ],
}
CAMP = {"id": "orig", "mode": "original", "creator": "Talkin Dogs", "brand": "ExampleMarkets", "niche": "business_money",
        "brief": {"talking_points": ["ExampleMarkets lets you trade on events", "You can exit any time"],
                  "disclosure": "#ad Sponsored by ExampleMarkets"},
        "rules": {"required_hashtags": ["#ad"]}}


def test_banned_words_match_whole_words_only():
    assert banned_hits("It is a sure thing, guaranteed!", DEFAULT_BANNED)
    assert banned_hits("Place a bet today", DEFAULT_BANNED)
    assert not banned_hits("A better, trading-first idea", DEFAULT_BANNED)


def test_cast_has_host_plus_one_to_three_guests_and_avoids_recent():
    rng = random.Random(1)
    for n in (1, 2, 3):
        assert len(pick_cast(CHARS, n, rng)) == n + 1
    cast = pick_cast(CHARS, 1, rng, avoid=["g1", "g2"])
    assert cast[1]["id"] == "g3"


def test_fallback_script_passes_all_checks():
    cast = pick_cast(CHARS, 2, random.Random(3))
    s = fallback("ExampleMarkets", CAMP["brief"]["talking_points"], "event trading", cast, "Talkin' Dogs")
    assert check(s, {c["id"] for c in cast}, DEFAULT_BANNED, "ExampleMarkets") == []


def test_check_catches_missing_disclosure_unknown_speaker_and_banned_claims():
    lines = [ScriptLine(speaker="host", text="Welcome back."), ScriptLine(speaker="zzz", text="This is guaranteed money.")] * 3
    problems = check(Script(title="t", hook="h", lines=lines), {"host"}, DEFAULT_BANNED, "ExampleMarkets")
    text = " ".join(problems)
    assert "unknown speaker" in text and "banned words" in text and "disclosure" in text
    assert "paying" in text and "limitation or risk" in text


def test_bad_campaign_brief_fails_loudly(monkeypatch):
    monkeypatch.setattr(script_mod.llm, "available", lambda: False)
    camp = {**CAMP, "brief": {"talking_points": ["Guaranteed profit every day"]}}
    with pytest.raises(ValueError, match="Fix the campaign brief"):
        script_mod.write_script(camp, pick_cast(CHARS, 1, random.Random(0)))


def test_word_times_cover_the_line_in_order():
    ws = word_times("hello there my friend", 2.0, 4.0)
    assert ws[0]["s"] == 2.0 and ws[-1]["e"] <= 4.0
    assert all(a["e"] <= b["s"] + 1e-6 for a, b in zip(ws, ws[1:]))


@pytest.fixture
def voiced(tmp_path):
    chars = {c["id"]: c for c in [CHARS["host"], *CHARS["guests"]]}
    lines = [{"speaker": s, "text": t} for s, t in [
        ("host", "Before we go on, this episode is sponsored by ExampleMarkets and they are paying us to show it."),
        ("g1", "Sponsored? I came for the snacks."),
        ("host", "ExampleMarkets lets you trade on events and you can exit any time, which is a very long sentence "
                 "on purpose so that the shot list has to cut away to a wide shot halfway through it."),
        ("g1", "Fine, that is useful.")]]
    tl = synthesize(lines, chars, tmp_path / "v.wav", "tone")
    return tmp_path / "v.wav", tl


def test_timeline_is_ordered_and_matches_audio(voiced):
    wav, tl = voiced
    starts = [ln["start"] for ln in tl["lines"]]
    assert starts == sorted(starts) and tl["lines"][-1]["end"] < tl["duration"]
    env = envelope(wav, 30)
    assert abs(len(env) / 30 - tl["duration"]) < 0.1 and env.max() == 1.0
    mid = tl["lines"][0]
    assert env[int((mid["start"] + mid["end"]) / 2 * 30)] > 0.1   # voice is loud while someone speaks
    assert env[int(0.1 * 30)] < 0.05                               # silent in the lead-in


def test_shots_cover_the_whole_timeline_with_no_gaps(voiced):
    _, tl = voiced
    shots = build_shots(tl, ["host", "g1"], random.Random(0))
    assert shots[0]["start"] == 0 and shots[-1]["end"] == tl["duration"]
    assert all(a["end"] == b["start"] for a, b in zip(shots, shots[1:]))
    assert {"wide", "speaker"} <= {s["type"] for s in shots}
    first_speaker = next(s for s in shots if s["type"] == "speaker")
    assert first_speaker["focus"] == "host"


def test_full_episode_renders_and_lands_in_review(tmp_path, monkeypatch):
    from clipper.render import captions, puppet

    font = Path("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf")
    if font.exists():  # the repo's default font path is a macOS one
        monkeypatch.setattr(captions, "CAPTION_FONT", str(font))
        monkeypatch.setattr(puppet, "CAPTION_FONT", str(font))
    monkeypatch.setattr(db, "DB_PATH", tmp_path / "t.db")
    monkeypatch.setattr(generate, "OUT", tmp_path / "out")
    monkeypatch.setattr(generate, "campaign", lambda cid: CAMP)
    monkeypatch.setattr(generate, "characters", lambda: CHARS)
    monkeypatch.setattr(script_mod.llm, "available", lambda: False)
    monkeypatch.setattr("clipper.brain.copywrite.llm.available", lambda: False)

    clip_id = generate.make_episode("orig", topic="event trading", n_guests=2, seed=5, voice_backend="tone")

    clip = db.row("SELECT * FROM clips WHERE id = ?", clip_id)
    assert clip["status"] == "review" and "Sponsored by ExampleMarkets" in clip["description"]
    assert "#ad" in json.loads(clip["hashtags"])
    probe = json.loads(subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "stream=codec_type,width,height", "-of", "json", clip["video_path"]],
        capture_output=True, text=True, check=True).stdout)["streams"]
    assert {s["codec_type"] for s in probe} == {"video", "audio"}
    assert [(s["width"], s["height"]) for s in probe if s["codec_type"] == "video"] == [(1080, 1920)]
    assert (tmp_path / "out" / "episode_1" / "scene.json").exists()
    # a second episode avoids the guests the first one used while others remain
    generate.make_episode("orig", topic="again", n_guests=1, seed=6, voice_backend="tone")
    urls = [r["url"] for r in db.rows("SELECT url FROM sources ORDER BY id")]
    assert len(urls) == 2 and urls[0] != urls[1]


def test_wavs_backend_trims_silence_and_keeps_line_order(tmp_path):
    import numpy as np

    from clipper.voice import SAMPLE_RATE, synthesize, write_wav

    def clip(name, seconds):
        tone = 0.3 * np.sin(2 * np.pi * 200 * np.arange(int(SAMPLE_RATE * seconds)) / SAMPLE_RATE).astype(np.float32)
        padded = np.concatenate([np.zeros(SAMPLE_RATE, np.float32), tone, np.zeros(SAMPLE_RATE, np.float32)])
        write_wav(tmp_path / name, padded)
        return str(tmp_path / name)

    chars = {"host": {"id": "host"}, "g1": {"id": "g1"}}
    lines = [{"speaker": "g1", "text": "one two", "wav": clip("01_G.wav", 1.0)},
             {"speaker": "host", "text": "three", "wav": clip("02_T.wav", 2.0)}]
    tl = synthesize(lines, chars, tmp_path / "out.wav", "wavs")
    first, second = tl["lines"]
    assert 1.0 < first["end"] - first["start"] < 1.3      # the padded silence was trimmed away
    assert 2.0 < second["end"] - second["start"] < 2.3 and second["start"] > first["end"]


def test_jaw_drop_moves_pixels_down_only_near_the_mouth():
    import numpy as np

    from clipper.render.stills import _jaw_drop

    img = np.zeros((200, 200, 3), np.uint8)
    img[100:110, 80:120] = 255                      # a bright band at the "jaw"
    out = _jaw_drop(img, [100, 100, 20, 10, 12], 10.0)
    assert img[111, 100, 0] == 0 and out[111, 100, 0] > 100   # the band's lower edge moved down
    assert (out[:40] == 0).all() and (out[170:] == 0).all()
    assert (_jaw_drop(img, [100, 100, 20, 10, 12], 0.1) == img).all()   # near-zero amount is a no-op
