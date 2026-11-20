"""Pure coordinate conversions. Working space is physical screen pixels."""
from __future__ import annotations

import math

from .types import Region, Shot


def round_half_up(v: float) -> int:
    """Round half up (Python's round() is banker's rounding). Every click coordinate uses this."""
    return int(math.floor(v + 0.5))


_round = round_half_up


def coarse_to_physical(x: float, y: float, shot: Shot) -> tuple:
    """Point on a (possibly downscaled) full shot -> physical pixels, using the shot's real sizes."""
    return (x * shot.physical_width / shot.width,
            y * shot.physical_height / shot.height)


def centered_region(px: float, py: float, w: int, h: int) -> Region:
    """Requested crop region centred on a physical point. May extend off screen; the adapter clamps."""
    return Region(_round(px - w / 2), _round(py - h / 2), w, h)


def clamp_region(r: Region, physical_w: int, physical_h: int) -> Region:
    """Keep the region on screen. Shifts it first so the size is kept when possible, then shrinks."""
    if r.w <= 0 or r.h <= 0:
        raise ValueError("region w/h must be positive")
    w = min(r.w, physical_w)
    h = min(r.h, physical_h)
    x = min(max(r.x, 0), physical_w - w)
    y = min(max(r.y, 0), physical_h - h)
    return Region(x, y, w, h)


def point_in_crop(cx: float, cy: float, region: Region) -> bool:
    return 0 <= cx < region.w and 0 <= cy < region.h


def crop_to_physical(cx: float, cy: float, region: Region) -> tuple:
    """Point measured inside a crop -> integer physical screen pixels. Rejects points outside the crop."""
    if not point_in_crop(cx, cy, region):
        raise ValueError(f"point ({cx}, {cy}) is outside the crop {region.w}x{region.h}")
    # a point in the last half pixel would round to the first pixel outside the crop: keep it inside
    x = min(_round(region.x + cx), region.x + region.w - 1)
    y = min(_round(region.y + cy), region.y + region.h - 1)
    return (x, y)
