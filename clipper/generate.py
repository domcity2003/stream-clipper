"""Original episodes: write, voice and render a dog-podcast video for a campaign, then put it in the review queue.

    campaign (mode: original) + config/characters.yaml
      -> script (brain/script.py) -> voices + timeline (voice.py) -> shot list (render/scene.py)
      -> render (puppet now, Blender later) -> copy -> clip in status 'review'

From there it is the same review, schedule, publish and measure flow as any clipped video.
"""

import json
import logging
import random
import uuid
from pathlib import Path

from . import db
from .brain.copywrite import write_copy
from .brain.script import Script, pick_cast, write_script
from .config import DEFAULT_NICHE, OUT, ROOT, TTS_BACKEND, campaign, characters
from .render import scene as scene_mod
from .voice import synthesize

log = logging.getLogger(__name__)
SHOW = "Talkin' Dogs"


def _recent_guest_ids(campaign_id: str, n: int = 6) -> list[str]:
    """Guests used in the last few episodes of this campaign, so the lineup keeps changing."""
    ids: list[str] = []
    for r in db.rows("SELECT url FROM sources WHERE campaign_id = ? AND kind = 'generated' ORDER BY id DESC LIMIT ?",
                     campaign_id, n):
        ids += r["url"].rsplit(":", 1)[-1].split(",")  # url = generated:<campaign>:<random>:<guest ids>
    return [i for i in ids if i]


def make_episode(campaign_id: str, topic: str = "", n_guests: int | None = None, seed: int | None = None,
                 voice_backend: str | None = None, renderer: str = "puppet", script_only: bool = False,
                 script: Script | None = None, cast_ids: list[str] | None = None, wav_dir: str | None = None,
                 broll: list[dict] | None = None):
    """Returns the Script when `script_only`, else the new clip id.

    A hand-written `script` (with `cast_ids` = host + guests) skips the writer. `wav_dir` holds one pre-made audio
    file per line, named <NN>_*.wav in script order (use with voice_backend="wavs")."""
    db.init()
    camp = campaign(campaign_id)
    if not camp or camp.get("mode") != "original":
        raise ValueError(f"'{campaign_id}' is not an original campaign (set `mode: original` in config/campaigns.yaml)")
    chars = characters()
    rng = random.Random(seed)
    if cast_ids:
        by_id = {c["id"]: c for c in [chars["host"], *chars.get("guests", [])]}
        cast = [by_id[i] for i in cast_ids]
    else:
        cast = pick_cast(chars, n_guests, rng, avoid=_recent_guest_ids(campaign_id))
    if script is None:
        script = write_script(camp, cast, topic, SHOW)
    else:  # a person wrote it: still hold it to the same rules
        from .brain.script import DEFAULT_BANNED, check

        problems = check(script, {c["id"] for c in cast}, DEFAULT_BANNED + list(camp.get("brief", {}).get("banned_claims", [])),
                         camp.get("brand", ""))
        if problems:
            raise ValueError("Script failed checks: " + "; ".join(problems))
    if script_only:
        return script

    guests = ",".join(c["id"] for c in cast[1:])
    key = f"generated:{campaign_id}:{uuid.uuid4().hex[:8]}:{guests}"
    src_id = db.insert("sources", url=key, kind="generated", campaign_id=campaign_id, streamer=camp.get("creator"),
                       title=script.title, status="scored")
    m_id = db.insert("moments", source_id=src_id, start=0.0, end=0.0, score=100, moment_type="original",
                     hook_line=script.hook, reason="generated episode", scorer="script", status="new")
    try:
        ep_dir = OUT / f"episode_{src_id}"
        ep_dir.mkdir(parents=True, exist_ok=True)
        (ep_dir / "script.json").write_text(script.model_dump_json(indent=2))
        lines = [ln.model_dump() for ln in script.lines]
        if wav_dir:
            files = sorted(Path(wav_dir).glob("[0-9][0-9]_*.wav"))
            if len(files) != len(lines):
                raise ValueError(f"{wav_dir} has {len(files)} audio files for {len(lines)} script lines")
            for ln, f in zip(lines, files):
                ln["wav"] = str(f)
        timeline = synthesize(lines, {c["id"]: c for c in cast}, ep_dir / "voice.wav", voice_backend or TTS_BACKEND)
        disclosure = camp.get("brief", {}).get("disclosure", "")
        scene = scene_mod.build_scene(timeline, cast, script.hook, disclosure, str(ep_dir / "voice.wav"), rng,
                                    broll=broll, tag=camp.get("brief", {}).get("tag"))
        if chars.get("master"):
            scene["master"] = str(Path(chars["master"]) if Path(chars["master"]).is_absolute() else ROOT / chars["master"])
        scene_mod.save(scene, ep_dir / "scene.json")

        out = OUT / f"episode_{src_id}.mp4"
        if renderer == "stills":
            from .render.stills import render_scene

            result = render_scene(scene, out)
        elif renderer == "puppet":
            from .render.puppet import render_scene

            result = render_scene(scene, out)
        else:
            raise NotImplementedError(f"renderer '{renderer}' isn't built yet; scene.json is ready for it")

        text = " ".join(ln.text for ln in script.lines)
        copy = write_copy(text, script.title, camp.get("creator", ""), "original", "", script.hook,
                          niche=camp.get("niche", DEFAULT_NICHE), campaign=camp)
        if disclosure and disclosure.lower() not in copy.description.lower():
            copy.description = f"{disclosure}\n{copy.description}"
        db.update("moments", m_id, end=result["duration"], status="rendered")
        db.update("sources", src_id, duration=result["duration"])
        clip_id = db.insert("clips", moment_id=m_id, video_path=str(out), thumb_path=result["thumb"],
                            duration=result["duration"], layout=result["layout"], hook_text=copy.hook_text or script.hook,
                            titles=json.dumps(copy.titles), description=copy.description,
                            hashtags=json.dumps(copy.hashtags), status="review")
        log.info("Episode %s -> clip #%d (%s)", script.title, clip_id, out.name)
        return clip_id
    except Exception as e:
        db.update("moments", m_id, status="failed", error=str(e)[:500])
        raise
