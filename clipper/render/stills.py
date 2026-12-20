"""No-GPU renderer: cuts between crops of a master still, with slow push-ins, a jaw-drop effect driven by the
voice loudness, captions, hook banner and disclosure.

The master still is a photoreal two-shot (Dom's reference image). Each character has a 9:16 `crop` window around
them and a `mouth` ellipse [cx, cy, rx, ry, drop_px] in master-image pixels. While someone talks, pixels in their
mouth ellipse are pushed down by up to `drop_px`, so the jaw opens and closes with the voice. It is a cheap
stand-in for real lip-sync (InfiniteTalk needs a strong NVIDIA GPU); better close-up stills will improve it.

characters.yaml needs, per character:  stills: {crop: [x0, y0, x1, y1], mouth: [cx, cy, rx, ry, drop_px]}
and the scene needs  scene["master"] = path to the master still.
"""

import logging
import subprocess
from pathlib import Path

import cv2
import numpy as np

from ..voice import envelope
from . import broll as broll_mod
from .captions import CaptionTrack, blend, hook_banner
from .encode import video_encoder_args
from .puppet import _text_overlay

log = logging.getLogger(__name__)
W, H = 1080, 1920
PUSH = 0.07      # slow push-in over a shot: 7% zoom
PULSE = 0.008    # tiny zoom pulse with loudness while talking


def _jaw_drop(img: np.ndarray, mouth: list[float], amount: float) -> np.ndarray:
    """Push the pixels inside the mouth ellipse down by `amount` px (soft falloff), in master-image coordinates."""
    if amount < 0.4:
        return img
    cx, cy, rx, ry = mouth[:4]
    x0, x1 = int(max(cx - 2.5 * rx, 0)), int(min(cx + 2.5 * rx, img.shape[1]))
    y0, y1 = int(max(cy - 2.5 * ry, 0)), int(min(cy + 3.5 * ry + amount, img.shape[0]))
    ys, xs = np.mgrid[y0:y1, x0:x1].astype(np.float32)
    w = np.exp(-(((xs - cx) / rx) ** 2 + ((ys - cy) / ry) ** 2))
    out = img.copy()
    out[y0:y1, x0:x1] = cv2.remap(img[y0:y1, x0:x1], xs - x0, ys - amount * w - y0, cv2.INTER_LINEAR,
                                  borderMode=cv2.BORDER_REPLICATE)
    return out


def _window(crop: list[float], zoom: float) -> tuple[float, float, float, float]:
    x0, y0, x1, y1 = crop
    cx, cy, w, h = (x0 + x1) / 2, (y0 + y1) / 2, x1 - x0, y1 - y0
    return cx - w / zoom / 2, cy - h / zoom / 2, w / zoom, h / zoom


def _view(img: np.ndarray, crop: list[float], zoom: float, t: float = 0.0) -> np.ndarray:
    # handheld-camera feel: slow breathing zoom and a few pixels of sway (not real animation)
    zoom *= 1.0 + 0.004 * np.sin(2 * np.pi * t / 3.1)
    x, y, w, h = _window(crop, zoom)
    x += 5 * np.sin(2 * np.pi * t / 4.3) * w / W
    y += 4 * np.sin(2 * np.pi * t / 3.7 + 1.0) * h / H
    m = np.array([[W / w, 0, -x * W / w], [0, H / h, -y * H / h]], np.float32)
    return cv2.warpAffine(img, m, (W, H), flags=cv2.INTER_CUBIC, borderMode=cv2.BORDER_REPLICATE)


def render_scene(scene: dict, out_path: Path) -> dict:
    fps, dur = scene["fps"], scene["duration"]
    master = cv2.imread(scene["master"])
    if master is None:
        raise FileNotFoundError(f"master still not found: {scene['master']}")
    mh, mw = master.shape[:2]
    cast = {c["id"]: c for c in scene["cast"]}
    for cid, c in cast.items():
        if "stills" not in c:
            raise ValueError(f"character '{cid}' has no `stills: {{crop, mouth}}` in characters.yaml")
    wide = [0, 0, mw, mh]
    env = envelope(Path(scene["audio"]), fps)
    words = [w for line in scene["timeline"]["lines"] for w in line["words"]]
    captions = CaptionTrack(words, W, int(H * 0.72))
    hook = hook_banner(scene["hook"], W, int(H * 0.065)) if scene.get("hook") else None
    tag = scene.get("tag", scene.get("disclosure"))
    disclosure = _text_overlay(tag, 30, int(H * 0.935)) if tag else None
    lines = scene["timeline"]["lines"]

    out_path.parent.mkdir(parents=True, exist_ok=True)
    tmp = out_path.with_suffix(".tmp.mp4")
    enc = subprocess.Popen(
        ["ffmpeg", "-y", "-v", "error", "-f", "rawvideo", "-pix_fmt", "bgr24", "-s", f"{W}x{H}", "-r", str(fps),
         "-i", "-", "-i", scene["audio"], "-map", "0:v", "-map", "1:a", "-af", "loudnorm=I=-14:TP=-1.5:LRA=11",
         *video_encoder_args(), "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "160k", "-ar", "48000",
         "-movflags", "+faststart", "-shortest", str(tmp)], stdin=subprocess.PIPE)
    n, thumb = int(dur * fps), None
    for i in range(n):
        t = i / fps
        shot = next((s for s in scene["shots"] if s["start"] <= t < s["end"]), scene["shots"][-1])
        talker = next((ln["speaker"] for ln in lines if ln["start"] <= t < ln["end"]), None)
        amp = float(env[min(i, len(env) - 1)]) if talker else 0.0
        frame_src = master
        if talker and talker in cast:
            frame_src = _jaw_drop(master, cast[talker]["stills"]["mouth"], amp * cast[talker]["stills"]["mouth"][4])
        progress = (t - shot["start"]) / max(shot["end"] - shot["start"], 0.1)
        if shot["type"] == "wide":
            frame = _view(frame_src, wide, 1.0 + 0.03 * progress, t)
        else:
            focus = shot["focus"]
            pulse = PULSE * amp if focus == talker else 0.0
            frame = _view(frame_src, cast[focus]["stills"]["crop"], 1.0 + PUSH * progress + pulse, t)
        live = broll_mod.active(scene, t)
        if live:
            spec, bp = live
            ramp = min(1.0, (t - spec["start"]) / 0.2, (spec["end"] - t) / 0.2)
            frame = (frame.astype(np.float32) * (1 - 0.72 * ramp)).astype(np.uint8)
            if ramp > 0.3:
                blend(frame, broll_mod.card(spec, bp))
        if hook and t < 3.0:
            blend(frame, hook)
        if disclosure:
            blend(frame, disclosure)
        cap = captions.at(t)
        if cap:
            blend(frame, cap)
        if thumb is None and t >= min(1.0, dur / 2):
            thumb = frame.copy()
        enc.stdin.write(frame.tobytes())
    enc.stdin.close()
    if enc.wait() != 0:
        tmp.unlink(missing_ok=True)
        raise RuntimeError("stills render failed (ffmpeg error)")
    tmp.replace(out_path)
    thumb_path = out_path.with_suffix(".jpg")
    if thumb is not None:
        cv2.imwrite(str(thumb_path), thumb, [cv2.IMWRITE_JPEG_QUALITY, 88])
    log.info("Rendered %s (stills, %.1fs, %d frames)", out_path.name, dur, n)
    return {"layout": "stills", "duration": n / fps, "thumb": str(thumb_path) if thumb is not None else None}
