"""Flat 2D test renderer for a scene.json. NOT the final look: the show is meant to be real 3D (Blender).

It exists so the whole generate path (script, voices, shots, captions, review, posting) can be run and
checked on any machine with no models and no GPU. Dogs are drawn from simple shapes using each
character's `color` and `accessories`; mouths open with the loudness of the voice.
"""

import logging
import math
import random
import subprocess
from functools import lru_cache
from pathlib import Path

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont

from ..config import CAPTION_FONT
from ..voice import envelope
from .captions import CaptionTrack, Overlay, blend, hook_banner, _to_bgra

log = logging.getLogger(__name__)
W, H = 1080, 1920


@lru_cache(maxsize=8)
def _font(size: int) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    try:
        return ImageFont.truetype(CAPTION_FONT, size)
    except OSError:
        return ImageFont.load_default(size)


@lru_cache(maxsize=1)
def _encoder() -> list[str]:
    """Hardware H.264 on a Mac (what the rest of the repo uses), software x264 everywhere else."""
    out = subprocess.run(["ffmpeg", "-hide_banner", "-encoders"], capture_output=True, text=True).stdout
    if "h264_videotoolbox" in out:
        return ["-c:v", "h264_videotoolbox", "-b:v", "9M", "-profile:v", "high"]
    return ["-c:v", "libx264", "-crf", "20", "-preset", "veryfast", "-profile:v", "high"]


def _rgb(hex_color: str) -> tuple[int, int, int]:
    h = hex_color.lstrip("#")
    return int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)


def _shade(c: tuple[int, int, int], k: float) -> tuple[int, int, int]:
    return tuple(max(0, min(255, int(v * k))) for v in c)


def _background() -> Image.Image:
    img = Image.new("RGB", (W, H))
    d = ImageDraw.Draw(img)
    for y in range(H):  # vertical gradient: dark purple studio wall
        k = y / H
        d.line([(0, y), (W, y)], fill=(int(40 + 30 * k), int(24 + 16 * k), int(70 + 40 * k)))
    d.rounded_rectangle([140, 200, 940, 300], 30, outline=(255, 90, 200), width=8)  # neon sign frame
    d.text((W // 2, 250), "TALKIN' DOGS", font=_font(64), fill=(255, 140, 220), anchor="mm")
    d.rectangle([0, int(H * 0.66), W, H], fill=(86, 52, 36))  # desk
    d.rectangle([0, int(H * 0.66), W, int(H * 0.66) + 14], fill=(130, 84, 58))
    return img


def draw_dog(img: Image.Image, char: dict, cx: int, cy: int, size: int, mouth: float, blink: bool, bob: float):
    """One placeholder dog. `size` is the head width in pixels; `mouth` 0 (closed) to 1 (wide open)."""
    d = ImageDraw.Draw(img)
    col = _rgb(char.get("color", "#b98b5e"))
    dark = _shade(col, 0.7)
    cy = int(cy + bob)
    hw, hh = size // 2, int(size * 0.46)
    body_col = _rgb("#2c2c3a") if "vest" in char.get("accessories", []) else dark
    d.rounded_rectangle([cx - int(hw * 1.1), cy + hh - 20, cx + int(hw * 1.1), cy + hh + int(size * 0.75)],
                        int(size * 0.2), fill=body_col)
    for sx in (-1, 1):  # floppy ears
        d.ellipse([cx + sx * hw - int(size * 0.14), cy - hh + 10, cx + sx * hw + int(size * 0.14), cy + int(hh * 0.9)],
                  fill=dark)
    d.ellipse([cx - hw, cy - hh, cx + hw, cy + hh], fill=col)
    ey = cy - int(hh * 0.25)
    for sx in (-1, 1):
        ex = cx + sx * int(hw * 0.42)
        if blink:
            d.line([ex - 16, ey, ex + 16, ey], fill=(20, 20, 20), width=6)
        else:
            d.ellipse([ex - 20, ey - 20, ex + 20, ey + 20], fill=(255, 255, 255))
            d.ellipse([ex - 9, ey - 9, ex + 9, ey + 9], fill=(20, 20, 20))
    sw, sh = int(hw * 0.7), int(hh * 0.42)  # snout
    sy = cy + int(hh * 0.28)
    d.ellipse([cx - sw, sy - sh, cx + sw, sy + sh], fill=_shade(col, 1.15))
    d.ellipse([cx - 22, sy - sh + 6, cx + 22, sy - sh + 34], fill=(25, 25, 25))  # nose
    open_px = int(mouth * sh * 1.1)
    d.rounded_rectangle([cx - int(sw * 0.6), sy + 6, cx + int(sw * 0.6), sy + 12 + open_px], 14,
                        fill=(120, 20, 40) if open_px > 4 else (50, 20, 20))
    acc = char.get("accessories", [])
    if "glasses" in acc:
        for sx in (-1, 1):
            d.rounded_rectangle([cx + sx * int(hw * 0.42) - 40, ey - 32, cx + sx * int(hw * 0.42) + 40, ey + 32],
                                14, outline=(180, 230, 255), width=5)
        d.line([cx - int(hw * 0.42) + 40, ey, cx + int(hw * 0.42) - 40, ey], fill=(180, 230, 255), width=5)
    if "cap" in acc or "hat" in acc:
        d.rounded_rectangle([cx - hw, cy - hh - 40, cx + hw, cy - hh + 36], 30, fill=(60, 60, 80))
    if "monocle" in acc:
        d.ellipse([cx + int(hw * 0.42) - 34, ey - 34, cx + int(hw * 0.42) + 34, ey + 34], outline=(230, 200, 80), width=5)
    if "chain" in acc:
        d.arc([cx - hw // 2, cy + hh - 40, cx + hw // 2, cy + hh + 60], 0, 180, fill=(240, 200, 70), width=8)


def _text_overlay(text: str, size: int, y: int) -> Overlay:
    font = _font(size)
    box = ImageDraw.Draw(Image.new("RGBA", (1, 1))).textbbox((0, 0), text, font=font)
    img = Image.new("RGBA", (box[2] - box[0] + 40, box[3] - box[1] + 24), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    d.rounded_rectangle([0, 0, img.width - 1, img.height - 1], 16, fill=(0, 0, 0, 150))
    d.text((20, 12 - box[1]), text, font=font, fill=(255, 255, 255, 255))
    return Overlay(_to_bgra(img), (W - img.width) // 2, y)


def render_scene(scene: dict, out_path: Path) -> dict:
    """Render scene.json to a 1080x1920 mp4 with the voice track. Returns {"duration", "thumb", "layout"}."""
    fps, dur = scene["fps"], scene["duration"]
    cast = {c["id"]: c for c in scene["cast"]}
    order = [c["id"] for c in scene["cast"]]
    wav = Path(scene["audio"])
    env = envelope(wav, fps)
    rng = random.Random(7)
    blinks = sorted(rng.uniform(1.0, dur) for _ in range(int(dur / 3.2)))
    words = [w for line in scene["timeline"]["lines"] for w in line["words"]]
    captions = CaptionTrack(words, W, int(H * 0.74))
    hook = hook_banner(scene["hook"], W, int(H * 0.065)) if scene.get("hook") else None
    disclosure = _text_overlay(scene["disclosure"], 34, int(H * 0.93)) if scene.get("disclosure") else None
    bg = _background()

    out_path.parent.mkdir(parents=True, exist_ok=True)
    tmp = out_path.with_suffix(".tmp.mp4")
    enc = subprocess.Popen(
        ["ffmpeg", "-y", "-v", "error", "-f", "rawvideo", "-pix_fmt", "bgr24", "-s", f"{W}x{H}", "-r", str(fps),
         "-i", "-", "-i", str(wav), "-map", "0:v", "-map", "1:a", "-af", "loudnorm=I=-14:TP=-1.5:LRA=11",
         *_encoder(), "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "160k", "-ar", "48000",
         "-movflags", "+faststart", "-shortest", str(tmp)],
        stdin=subprocess.PIPE)
    speaking = scene["timeline"]["lines"]
    n_frames = int(dur * fps)
    thumb = None
    for i in range(n_frames):
        t = i / fps
        shot = next((s for s in scene["shots"] if s["start"] <= t < s["end"]), scene["shots"][-1])
        talker = next((ln["speaker"] for ln in speaking if ln["start"] <= t < ln["end"]), None)
        amp = float(env[min(i, len(env) - 1)]) if talker else 0.0
        img = bg.copy()
        blink = any(0 <= t - b < 0.14 for b in blinks)
        if shot["type"] == "wide":
            size = min(300, int(W / len(order) * 0.82))
            for k, cid in enumerate(order):
                cx = int(W * (k + 0.5) / len(order))
                m = amp if cid == talker else 0.0
                draw_dog(img, cast[cid], cx, int(H * 0.5), size, m, blink, -6 * m)
        else:
            cid = shot["focus"]
            m = amp if cid == talker else 0.0
            zoom = 1.0 + 0.04 * ((t - shot["start"]) / max(shot["end"] - shot["start"], 0.1))
            draw_dog(img, cast[cid], W // 2, int(H * 0.46), int(640 * zoom), m, blink,
                     -10 * m + 4 * math.sin(t * 2.2))
        frame = cv2.cvtColor(np.asarray(img), cv2.COLOR_RGB2BGR)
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
        raise RuntimeError("puppet render failed (ffmpeg error)")
    tmp.replace(out_path)
    thumb_path = out_path.with_suffix(".jpg")
    if thumb is not None:
        cv2.imwrite(str(thumb_path), thumb, [cv2.IMWRITE_JPEG_QUALITY, 88])
    log.info("Rendered %s (puppet, %.1fs, %d frames)", out_path.name, dur, n_frames)
    return {"layout": "puppet", "duration": n_frames / fps, "thumb": str(thumb_path) if thumb is not None else None}
