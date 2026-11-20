"""Desktop adapter interface. The aim layer touches the screen only through this."""
from __future__ import annotations

from typing import Optional, Protocol

from .types import Region, Shot


class DesktopError(Exception):
    """Screenshot or input failed."""


class Desktop(Protocol):
    def screenshot(self, scale: float = 1.0, region: Optional[Region] = None) -> Shot:
        """Capture the screen. With a region (physical pixels), return a full-resolution crop
        whose Shot.region is the region actually returned (it may be clamped)."""

    def click(self, x: int, y: int) -> None:
        """Move to physical pixel (x, y) and left-click."""
