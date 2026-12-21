"""Cutaway cards shown over the dimmed dog shot while the dog's audio keeps playing: an animated line chart, a
screenshot card, or a big-number stat card. A card spec is a plain dict so it can live in scene.json:

  {"kind": "chart", "title": "S&P 500 daily close", "points": [["Mon", 7000.0], ...],
   "marks": [{"i": 3, "label": "Tue 6,893"}], "stat": "+5.9% in 3 days", "source": "FMP"}
  {"kind": "image", "path": "assets/broll/entropy_card.png", "caption": "Entropy on Whop"}
  {"kind": "stat", "big": "5-4", "small": "Bank of England holds at 4.00%", "source": "Babypips"}

`card(spec, p)` returns a BGRA Overlay for reveal progress p in 0..1.
"""

from pathlib import Path

import cv2
import numpy as np
from PIL import Image, ImageDraw

from .captions import Overlay
from .puppet import _font

CARD_W, CARD_H = 960, 700
CARD_X, CARD_Y = 60, 250
BG, INK, MUTED = (16, 20, 28), (240, 244, 250), (150, 160, 175)
UP, DOWN, LINE = (60, 210, 130), (240, 90, 90), (90, 170, 255)


def _base(h: int = CARD_H) -> tuple[Image.Image, ImageDraw.ImageDraw]:
    img = Image.new("RGBA", (CARD_W, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    d.rounded_rectangle([0, 0, CARD_W - 1, h - 1], 28, fill=(*BG, 240), outline=(60, 70, 90, 255), width=2)
    return img, d


def _source(d: ImageDraw.ImageDraw, spec: dict) -> None:
    if spec.get("source"):
        d.text((CARD_W - 190, CARD_H - 48), f"Source: {spec['source']}", font=_font(26), fill=MUTED)


def _chart(spec: dict, p: float) -> Image.Image:
    img, d = _base()
    d.text((40, 30), spec.get("title", ""), font=_font(40), fill=INK)
    pts = [float(v) for _, v in spec["points"]]
    n = len(pts)
    x0, x1, y0, y1 = 70, CARD_W - 50, 140, CARD_H - 150
    lo, hi = min(pts), max(pts)
    pad = (hi - lo) * 0.12
    lo, hi = lo - pad, hi + pad
    X = lambda i: x0 + (x1 - x0) * i / (n - 1)
    Y = lambda v: y1 - (y1 - y0) * (v - lo) / (hi - lo)
    for g in range(5):
        gy = y0 + (y1 - y0) * g / 4
        d.line([(x0, gy), (x1, gy)], fill=(40, 48, 62, 255), width=1)
    reveal = min(1.0, p / 0.7) * (n - 1)
    xy = [(X(i), Y(v)) for i, v in enumerate(pts)]
    shown = [xy[i] for i in range(int(reveal) + 1)]
    if int(reveal) < n - 1:
        f = reveal - int(reveal)
        a, b = xy[int(reveal)], xy[int(reveal) + 1]
        shown.append((a[0] + (b[0] - a[0]) * f, a[1] + (b[1] - a[1]) * f))
    if len(shown) > 1:
        d.line(shown, fill=LINE, width=7, joint="curve")
    d.ellipse([shown[-1][0] - 10, shown[-1][1] - 10, shown[-1][0] + 10, shown[-1][1] + 10], fill=INK)
    for m in spec.get("marks", []):
        if m["i"] <= reveal:
            mx, my = xy[m["i"]]
            col = DOWN if m.get("down") else UP
            d.ellipse([mx - 12, my - 12, mx + 12, my + 12], fill=col, outline=INK, width=3)
            f = _font(30)
            tw = d.textlength(m["label"], font=f)
            tx = min(max(mx - tw / 2, 20), CARD_W - tw - 20)
            ty = my + 22 if m.get("down") else my - 56
            d.text((tx, ty), m["label"], font=f, fill=col)
    for i, (lab, _) in enumerate(spec["points"]):
        f = _font(24)
        d.text((X(i) - d.textlength(lab, font=f) / 2, y1 + 14), lab, font=f, fill=MUTED)
    if spec.get("stat") and p > 0.7:
        a = int(255 * min(1.0, (p - 0.7) / 0.15))
        f = _font(64)
        d.text((40, CARD_H - 135), spec["stat"], font=f, fill=(*UP, a))
    _source(d, spec)
    return img


def _stat(spec: dict, p: float) -> Image.Image:
    img, d = _base()
    f = _font(190)
    big = spec["big"]
    d.text(((CARD_W - d.textlength(big, font=f)) / 2, 150), big, font=f, fill=(*LINE, int(255 * min(1, p * 4))))
    f2 = _font(48)
    for k, line in enumerate(spec["small"].split("\n")):
        d.text(((CARD_W - d.textlength(line, font=f2)) / 2, 420 + 66 * k), line, font=f2, fill=INK)
    _source(d, spec)
    return img


def _image(spec: dict, p: float) -> Image.Image:
    src = Image.open(spec["path"]).convert("RGB")
    w = CARD_W - 80
    src = src.resize((w, int(src.height * w / src.width)), Image.LANCZOS)
    img, d = _base(src.height + 130)
    img.paste(src, (40, 40))
    if spec.get("caption"):
        d.text((40, src.height + 66), spec["caption"], font=_font(34), fill=INK)
    return img


def card(spec: dict, p: float) -> Overlay:
    img = {"chart": _chart, "stat": _stat, "image": _image}[spec["kind"]](spec, max(0.0, min(1.0, p)))
    arr = np.array(img)
    bgra = cv2.cvtColor(arr, cv2.COLOR_RGBA2BGRA)
    return Overlay(bgra, CARD_X, CARD_Y + (CARD_H - bgra.shape[0]) // 2)


def active(scene: dict, t: float) -> tuple[dict, float] | None:
    for b in scene.get("broll", []):
        if b["start"] <= t < b["end"]:
            return b, (t - b["start"]) / max(b["end"] - b["start"], 0.1)
    return None
