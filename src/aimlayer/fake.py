"""FakeDesktop for tests: a screen with one rectangular target, no real pixels."""
from __future__ import annotations

from typing import Optional

from . import coords
from .desktop import DesktopError
from .types import Region, Shot


class FakeDesktop:
    def __init__(self, physical=(3840, 2160), target: Optional[Region] = None):
        self.pw, self.ph = physical
        self.target = target          # physical-pixel rectangle that counts as a hit
        self.clicks = []              # every click, physical pixels
        self.target_hit = False
        self.fail_next_screenshots = 0
        self.fail_clicks = False
        self.shots = []               # (scale, region) of every screenshot request

    def screenshot(self, scale: float = 1.0, region: Optional[Region] = None) -> Shot:
        self.shots.append((scale, region))
        if self.fail_next_screenshots > 0:
            self.fail_next_screenshots -= 1
            raise DesktopError("fake capture failure")
        if region is not None:
            r = coords.clamp_region(region, self.pw, self.ph)
            return Shot(b"crop", r.w, r.h, self.pw, self.ph, region=r)
        return Shot(b"full", round(self.pw * scale), round(self.ph * scale), self.pw, self.ph)

    def click(self, x: int, y: int) -> None:
        if self.fail_clicks:
            raise DesktopError("fake click failure")
        self.clicks.append((x, y))
        t = self.target
        if t and t.x <= x < t.x + t.w and t.y <= y < t.y + t.h:
            self.target_hit = True
