"""Seeded, non-overlapping target layouts for the fixture window.

Positions come only from ``random.Random(seed)``, so the same arguments always
produce the same rectangles. The gap between two rectangles is the Euclidean
distance between their edges (negative when the areas overlap).
"""
from __future__ import annotations

import math
import random

SIZES = (12, 16, 24, 32)

# Enough darts for a 1440p screen, where a dozen squares block well under half
# the usable area. Small screens fall through to an exhaustive scan.
_RANDOM_ATTEMPTS = 4000
_EXHAUSTIVE_CELL_LIMIT = 400_000


def generate_layout(seed: int, screen_w: int, screen_h: int,
                    per_size: int = 3, margin: int = 100, min_gap: int = 60) -> list[dict]:
    """Place ``per_size`` squares of each size in ``SIZES``.

    Every rectangle lies inside ``[margin, screen - margin]``, rectangles do not
    overlap, and the edge-to-edge gap is at least ``min_gap`` pixels. Raises
    ``ValueError`` when no such layout exists.
    """
    if per_size < 0 or margin < 0 or min_gap < 0:
        raise ValueError("per_size, margin and min_gap must be non-negative")
    if screen_w <= 0 or screen_h <= 0:
        raise ValueError(f"screen size must be positive, got {screen_w}x{screen_h}")

    rng = random.Random(seed)
    placed: list[dict] = []
    for size in SIZES:
        x0, x1, y0, y1 = _corner_bounds(screen_w, screen_h, margin, size)
        if x1 < x0 or y1 < y0:
            raise ValueError(
                f"cannot place a {size}px target on {screen_w}x{screen_h} with margin {margin}"
            )
        for index in range(per_size):
            rect = _place_rect(rng, size, x0, x1, y0, y1, placed, min_gap)
            placed.append({"id": f"s{size}_{index}", "size": size, "rect": rect})
    return placed


def _corner_bounds(screen_w: int, screen_h: int, margin: int, size: int) -> tuple[int, int, int, int]:
    """Inclusive range of legal top-left corners for a square of ``size``."""
    return margin, screen_w - margin - size, margin, screen_h - margin - size


def _place_rect(rng: random.Random, size: int, x0: int, x1: int, y0: int, y1: int,
                placed: list[dict], min_gap: int) -> list[int]:
    for _ in range(_RANDOM_ATTEMPTS):
        rect = [rng.randint(x0, x1), rng.randint(y0, y1), size, size]
        if _clears(rect, placed, min_gap):
            return rect
    width = x1 - x0 + 1
    height = y1 - y0 + 1
    if width * height <= _EXHAUSTIVE_CELL_LIMIT:
        found = _exhaustive(rng, size, x0, x1, y0, y1, placed, min_gap)
        if found is not None:
            return found
    raise ValueError(
        f"cannot place a {size}px target with min_gap {min_gap} "
        f"({len(placed)} already placed)"
    )


def _exhaustive(rng: random.Random, size: int, x0: int, x1: int, y0: int, y1: int,
                placed: list[dict], min_gap: int) -> list[int] | None:
    xs = list(range(x0, x1 + 1))
    ys = list(range(y0, y1 + 1))
    rng.shuffle(xs)
    rng.shuffle(ys)
    for y in ys:
        for x in xs:
            rect = [x, y, size, size]
            if _clears(rect, placed, min_gap):
                return rect
    return None


def _clears(rect: list[int], placed: list[dict], min_gap: int) -> bool:
    for other in placed:
        if _edge_gap(rect, other["rect"]) < min_gap:
            return False
    return True


def _edge_gap(a: list[int], b: list[int]) -> float:
    """Distance between rectangle edges. Negative when the areas overlap."""
    dx = _axis_gap(a[0], a[2], b[0], b[2])
    dy = _axis_gap(a[1], a[3], b[1], b[3])
    if dx < 0 and dy < 0:
        return float(max(dx, dy))
    if dx < 0:
        return float(dy)
    if dy < 0:
        return float(dx)
    return math.hypot(dx, dy)


def _axis_gap(origin_a: int, length_a: int, origin_b: int, length_b: int) -> int:
    end_a = origin_a + length_a
    end_b = origin_b + length_b
    if end_a <= origin_b:
        return origin_b - end_a
    if end_b <= origin_a:
        return origin_a - end_b
    return -(min(end_a, end_b) - max(origin_a, origin_b))
