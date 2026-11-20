"""Plain data types shared by the aim layer."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Optional

# Outcomes of one aim call.
HIT = "hit"
FAILED = "failed"
UNVERIFIED = "unverified"
CAPTURE_FAILED = "capture_failed"
ENV_BLOCKED = "env_blocked"


@dataclass(frozen=True)
class Region:
    """A rectangle in physical screen pixels."""
    x: int
    y: int
    w: int
    h: int


@dataclass(frozen=True)
class Shot:
    """A screenshot. width/height are the image size; physical_* the real screen size."""
    png: bytes
    width: int
    height: int
    physical_width: int
    physical_height: int
    region: Optional[Region] = None  # set for crops: the region actually returned


@dataclass(frozen=True)
class Target:
    id: str
    description: str
    size_px: Optional[int] = None


@dataclass
class Attempt:
    n: int
    region: Region
    crop_point: tuple
    click_point: tuple
    verdict: str  # "hit" | "miss" | "unknown"
    before_path: str = ""
    crop_path: str = ""
    after_full_path: str = ""
    after_crop_path: str = ""


@dataclass
class AimResult:
    target_id: str
    controller: str
    outcome: str
    clicks: int = 0
    first_hit: bool = False
    attempts: list = field(default_factory=list)
    notes: list = field(default_factory=list)

    @property
    def hit(self) -> bool:
        return self.outcome == HIT
