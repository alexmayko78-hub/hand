"""Deterministic Locator and Verifier for the fixture window (red squares on grey, green when hit).

`controller` honesty: with sigma == 0 this is the label "template": it finds square centres by
colour, so it tests the geometry pipeline (scaling, crop, conversion, click) and nothing about
visual judgement. With sigma > 0 it adds Gaussian noise (in the pixels of the image it is given)
to imitate an imprecise looker, and is labelled "template-sim<sigma>". That is a simulation, and
every report must say so.
"""
from __future__ import annotations

import io
import random
import re
from typing import List, Optional

from PIL import Image

from ..types import Shot, Target

RED = (0xC0, 0x39, 0x2B)
GREEN = (0x27, 0xAE, 0x60)
TOL = 40


def _mask_points(img: Image.Image, color, tol: int = TOL) -> set:
    rgb = img.convert("RGB")
    w, h = rgb.size
    data = rgb.tobytes()
    pts = set()
    cr, cg, cb = color
    for i in range(0, len(data), 3):
        if abs(data[i] - cr) <= tol and abs(data[i + 1] - cg) <= tol and abs(data[i + 2] - cb) <= tol:
            p = i // 3
            pts.add((p % w, p // w))
    return pts


def find_blobs(png: bytes, color) -> List[dict]:
    """Connected blobs of a colour: {'cx','cy','w','h','n'} in image pixels (centroid of mask pixels)."""
    img = Image.open(io.BytesIO(png))
    todo = _mask_points(img, color)
    blobs = []
    while todo:
        start = todo.pop()
        stack, pix = [start], [start]
        while stack:
            x, y = stack.pop()
            for nb in ((x + 1, y), (x - 1, y), (x, y + 1), (x, y - 1)):
                if nb in todo:
                    todo.remove(nb)
                    stack.append(nb)
                    pix.append(nb)
        xs = [p[0] for p in pix]
        ys = [p[1] for p in pix]
        if len(pix) < 4:
            continue  # speckle
        blobs.append({"cx": sum(xs) / len(xs) + 0.5, "cy": sum(ys) / len(ys) + 0.5,
                      "w": max(xs) - min(xs) + 1, "h": max(ys) - min(ys) + 1, "n": len(pix)})
    return blobs


def _size_match(blob: dict, expected: float) -> bool:
    side = blob["n"] ** 0.5          # area-based, so blended edge pixels do not inflate it
    return abs(side - expected) <= max(0.9, expected * 0.12)


def target_description(size: int, ordinal: int) -> str:
    """Instruction a controller gets. Ordinal counts the red squares of that size from the left, from 1."""
    return (f"the {size}px red square number {ordinal}, counting from the left "
            f"among the red {size}px squares; size={size};ordinal={ordinal}")


def _parse(target: Target):
    m = re.search(r"size=(\d+);ordinal=(\d+)", target.description)
    if not m:
        raise ValueError("target description lacks size/ordinal")
    return int(m.group(1)), int(m.group(2))


class TemplateLocator:
    def __init__(self, sigma: float = 0.0, seed: int = 0):
        self.sigma = sigma
        self.rng = random.Random(seed)
        self.controller = "template" if sigma == 0 else f"template-sim{sigma:g}"

    def _noise(self) -> float:
        return self.rng.gauss(0.0, self.sigma) if self.sigma else 0.0

    def coarse(self, full: Shot, target: Target):
        size, ordinal = _parse(target)
        expected = size * full.width / full.physical_width
        blobs = [b for b in find_blobs(full.png, RED) if _size_match(b, expected)]
        blobs.sort(key=lambda b: b["cx"])
        if len(blobs) < ordinal:
            return None
        b = blobs[ordinal - 1]
        return (b["cx"] + self._noise(), b["cy"] + self._noise())

    def measure(self, crop: Shot, target: Target):
        size, _ = _parse(target)
        blobs = [b for b in find_blobs(crop.png, RED) if _size_match(b, size)]
        if not blobs:
            return None
        cx, cy = crop.width / 2, crop.height / 2
        b = min(blobs, key=lambda b: (b["cx"] - cx) ** 2 + (b["cy"] - cy) ** 2)
        return (b["cx"] + self._noise(), b["cy"] + self._noise())


class ColourVerifier:
    """Hit = a green square of the target's size appeared between the before and after panoramas.

    Both images are 0.5-scale full shots, so the comparison is the same for every method and a
    square that was already green before the click cannot count as this click's hit."""
    def _greens(self, shot: Shot, size: int) -> int:
        expected = size * shot.width / shot.physical_width
        return len([b for b in find_blobs(shot.png, GREEN) if _size_match(b, expected)])

    def check(self, before: Shot, after_full: Shot, after_crop: Optional[Shot], target: Target) -> str:
        size, _ = _parse(target)
        return "hit" if self._greens(after_full, size) > self._greens(before, size) else "miss"
