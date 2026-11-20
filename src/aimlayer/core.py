"""The aim-and-verify loop: coarse find, crop, measure, click, verify. At most two clicks."""
from __future__ import annotations

import time
from typing import Callable, Optional, Protocol

from . import coords
from .desktop import Desktop, DesktopError
from .evidence import NullEvidence
from .types import (CAPTURE_FAILED, ENV_BLOCKED, FAILED, HIT, UNVERIFIED,
                    AimResult, Attempt, Shot, Target)

MAX_CLICKS = 2


class AttemptLimitError(Exception):
    """A third click was requested."""


class LocatorError(Exception):
    """The controller could not answer (for example a timeout). Not the same as 'target not visible'."""


class Locator(Protocol):
    controller: str

    def coarse(self, full: Shot, target: Target):
        """Point (x, y) on the full shot where the target is, or None if it is not visible."""

    def measure(self, crop: Shot, target: Target):
        """Point (x, y) inside the crop, or None if the target is not in the crop."""


class Verifier(Protocol):
    def check(self, before: Shot, after_full: Shot, after_crop: Optional[Shot], target: Target) -> str:
        """'hit', 'miss' or 'unknown', decided from the images only."""


class ClickBudget:
    """Hard cap on clicks, enforced in code."""
    def __init__(self, limit: int = MAX_CLICKS):
        self.limit = limit
        self.used = 0

    def spend(self) -> int:
        if self.used >= self.limit:
            raise AttemptLimitError(f"click limit of {self.limit} reached")
        self.used += 1
        return self.used


def ask(fn, *args):
    """Call a locator method. A controller that cannot answer raises LocatorError."""
    try:
        return fn(*args)
    except LocatorError as exc:
        return exc


def aim(target: Target, locator: Locator, verifier: Verifier, desktop: Desktop,
        evidence=None, settle_s: float = 0.3, crop_size: int = 240,
        sleep: Callable[[float], None] = time.sleep) -> AimResult:
    ev = evidence or NullEvidence()
    res = AimResult(target_id=target.id, controller=getattr(locator, "controller", "unknown"),
                    outcome=FAILED)
    budget = ClickBudget()

    def finish(outcome: str) -> AimResult:
        res.outcome = outcome
        res.clicks = budget.used
        ev.log(res)
        return res

    try:
        full = desktop.screenshot(scale=0.5)
    except DesktopError as exc:
        res.notes.append(f"full screenshot failed: {exc}")
        return finish(CAPTURE_FAILED)

    last_click = None
    for _ in range(MAX_CLICKS):
        n = budget.used + 1
        tag = f"{target.id}-a{n}"
        before_path = ev.save(f"{tag}-before", full)

        coarse = ask(locator.coarse, full, target)
        if isinstance(coarse, LocatorError):
            res.notes.append(f"controller gave no answer: {coarse}")
            return finish(UNVERIFIED)
        if coarse is None:
            if n == 1:
                res.notes.append("target not visible before first click")
                return finish(ENV_BLOCKED)
            res.notes.append("target not visible after first miss")
            return finish(UNVERIFIED)
        px, py = coords.coarse_to_physical(coarse[0], coarse[1], full)

        try:
            crop = desktop.screenshot(1.0, coords.centered_region(px, py, crop_size, crop_size))
        except DesktopError as exc:
            res.notes.append(f"crop failed: {exc}")
            return finish(CAPTURE_FAILED)
        region = crop.region
        if region is None:
            res.notes.append("adapter did not report the crop region")
            return finish(CAPTURE_FAILED)
        crop_path = ev.save(f"{tag}-crop", crop)

        pt = ask(locator.measure, crop, target)
        if isinstance(pt, LocatorError):
            res.notes.append(f"controller gave no answer: {pt}")
            return finish(UNVERIFIED)
        if pt is None or not coords.point_in_crop(pt[0], pt[1], region):
            res.notes.append("target not found inside the crop")
            return finish(UNVERIFIED)
        click_xy = coords.crop_to_physical(pt[0], pt[1], region)
        if click_xy == last_click:
            res.notes.append(f"second point {click_xy} is identical to the first click; not clicked again")
            return finish(FAILED)

        budget.spend()
        last_click = click_xy
        att = Attempt(n=n, region=region, crop_point=tuple(pt), click_point=click_xy,
                      verdict="unknown", before_path=before_path, crop_path=crop_path)
        res.attempts.append(att)        # recorded before the click so a failed click still shows up
        try:
            desktop.click(*click_xy)
        except DesktopError as exc:
            res.notes.append(f"click failed: {exc}")
            return finish(UNVERIFIED)
        sleep(settle_s)

        try:
            after_full = desktop.screenshot(scale=0.5)
            after_crop = desktop.screenshot(1.0, region)
        except DesktopError as exc:
            res.notes.append(f"verification capture failed: {exc}")
            return finish(UNVERIFIED)
        att.after_full_path = ev.save(f"{tag}-after-full", after_full)
        att.after_crop_path = ev.save(f"{tag}-after-crop", after_crop)

        att.verdict = verifier.check(full, after_full, after_crop, target)
        if att.verdict == "hit":
            res.first_hit = (n == 1)
            return finish(HIT)
        if att.verdict != "miss":
            res.notes.append("verifier could not decide")
            return finish(UNVERIFIED)
        full = after_full  # fresh view for the second, re-measured attempt

    return finish(FAILED)
