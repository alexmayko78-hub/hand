"""The old method: look at the 0.5 panorama, guess one point, click, check the panorama again.

No crop, no re-measure. A second click is allowed only after a miss, again from a fresh panorama.
"""
from __future__ import annotations

import time
from typing import Callable

from .. import coords
from ..core import ClickBudget, LocatorError, MAX_CLICKS, ask
from ..desktop import Desktop, DesktopError
from ..evidence import NullEvidence
from ..types import (CAPTURE_FAILED, ENV_BLOCKED, FAILED, HIT, UNVERIFIED,
                     AimResult, Attempt, Region, Target)


def panorama_aim(target: Target, locator, verifier, desktop: Desktop, evidence=None,
                 settle_s: float = 0.3, sleep: Callable[[float], None] = time.sleep) -> AimResult:
    ev = evidence or NullEvidence()
    res = AimResult(target_id=target.id, controller=getattr(locator, "controller", "unknown"), outcome=FAILED)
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
        tag = f"{target.id}-p{n}"
        before_path = ev.save(f"{tag}-before", full)
        guess = ask(locator.coarse, full, target)
        if isinstance(guess, LocatorError):
            res.notes.append(f"controller gave no answer: {guess}")
            return finish(UNVERIFIED)
        if guess is None:
            res.notes.append("target not visible" + (" before first click" if n == 1 else " after first miss"))
            return finish(ENV_BLOCKED if n == 1 else UNVERIFIED)
        px, py = coords.coarse_to_physical(guess[0], guess[1], full)
        click_xy = (coords.round_half_up(px), coords.round_half_up(py))
        if not (0 <= click_xy[0] < full.physical_width and 0 <= click_xy[1] < full.physical_height):
            res.notes.append(f"guess {click_xy} is outside the screen; not clicked")
            return finish(UNVERIFIED)
        if click_xy == last_click:
            res.notes.append(f"second guess {click_xy} is identical to the first click; not clicked again")
            return finish(FAILED)
        budget.spend()
        last_click = click_xy
        att = Attempt(n=n, region=Region(0, 0, full.physical_width, full.physical_height),
                      crop_point=tuple(guess), click_point=click_xy, verdict="unknown", before_path=before_path)
        res.attempts.append(att)
        try:
            desktop.click(*click_xy)
        except DesktopError as exc:
            res.notes.append(f"click failed: {exc}")
            return finish(UNVERIFIED)
        sleep(settle_s)
        try:
            after_full = desktop.screenshot(scale=0.5)
        except DesktopError as exc:
            res.notes.append(f"verification capture failed: {exc}")
            return finish(UNVERIFIED)
        att.after_full_path = ev.save(f"{tag}-after-full", after_full)
        att.verdict = verifier.check(full, after_full, None, target)
        if att.verdict == "hit":
            res.first_hit = (n == 1)
            return finish(HIT)
        if att.verdict != "miss":
            res.notes.append("verifier could not decide")
            return finish(UNVERIFIED)
        full = after_full
    return finish(FAILED)
