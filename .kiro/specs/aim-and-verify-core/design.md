# Design: Aim-and-Verify Core Loop

## Overview
A Python package `src/aimlayer/`. One entry point `aim(target, locator, verifier, desktop, log)` runs the five steps and returns an `AimResult`. All desktop access goes through `Desktop`. All judgement goes through `Locator` and `Verifier`. Core logic is testable with fakes.

```
src/aimlayer/
  types.py     dataclasses: Region, Shot, Target, Attempt, AimResult
  coords.py    pure conversion functions
  desktop.py   Desktop protocol + LocalDesktop (D-Bus screenshot, ydotool)
  fake.py      FakeDesktop for tests
  core.py      aim() and the two-click cap
  evidence.py  save PNGs, append JSONL log
tests/         unittest: test_coords.py, test_core.py, test_evidence.py
```

## Interfaces
```python
class Desktop(Protocol):
    def screenshot(self, scale: float = 1.0, region: Region | None = None) -> Shot: ...
    def click(self, x: int, y: int) -> None:   # physical pixels, left button

class Locator(Protocol):
    controller: str                                   # "template" | "kiro" | "grok" | "muse"
    def coarse(self, full: Shot, target: Target) -> tuple[float, float] | None  # None = not visible
    def measure(self, crop: Shot, target: Target) -> tuple[float, float] | None # None = not in crop

class Verifier(Protocol):
    def check(self, before: Shot, after_full: Shot, after_crop: Shot, target: Target) -> Literal["hit","miss","unknown"]
```
`Shot` = PNG bytes, `width`, `height`, `physical_width`, `physical_height`, and for crops the `region` returned.

## Flow
```
aim():
  full = desktop.screenshot(scale=0.5)                          # R1
  for n in 1..2:                                                # R6 hard cap
      p = locator.coarse(full, target)                          # None -> env_blocked (n==1) 
      phys = coarse_to_physical(p, full)
      crop = desktop.screenshot(1.0, centered_region(phys))     # R2, keep crop.region
      pt = locator.measure(crop, target)                        # None -> unverified
      click = crop_to_physical(pt, crop.region)                 # R3
      desktop.click(*click); sleep(settle)                      # R4
      after_full = desktop.screenshot(0.5); after_crop = desktop.screenshot(1.0, crop.region)
      verdict = verifier.check(before_full, after_full, after_crop, target)   # R5
      record attempt; hit -> done; unknown -> unverified; miss -> full = after_full, loop
  return failed
```

## Conversions (coords.py)
- `coarse_to_physical(x, y, shot)` = `(x * shot.physical_width / shot.width, y * shot.physical_height / shot.height)`
- `centered_region(px, py, w, h)` = requested region; the adapter clamps and reports the real one.
- `crop_to_physical(cx, cy, region)` = `(region.x + cx, region.y + cy)`, rounded to int.

Worked example: physical 3840x2160, panorama 1920x1080. Coarse point (1905, 20) gives physical (3810, 40). Crop region (3690, 0, 150, 160) after clamping. Measured point (124, 11) gives click (3814, 11).

## LocalDesktop
Screenshot: GNOME Shell D-Bus call to a temp file, portal fallback, crop and downscale with Pillow. Pointer: ydotool, with the same relative-movement-from-corner approach as the old helper, converting physical pixels to Mutter logical pixels internally. Details are checked against base/ in task 2.

## Error handling
| Situation | Result |
|---|---|
| Full screenshot fails | `capture_failed`, 0 clicks |
| Locator says target not visible, first attempt | `env_blocked`, 0 clicks |
| Crop capture fails | `capture_failed` (0 clicks if first attempt) |
| Measured point outside crop, or none | rejected, no click, `unverified` (v1 does not re-crop) |
| Post-click capture fails | `unverified`, click counted |
| Verifier unknown | `unverified` |
| Two misses | `failed` |
| Third click requested | `AttemptLimitError` |

## Testing
unittest with FakeDesktop: first-click hit; miss then hit; two misses means exactly 2 clicks; unknown means unverified; capture failure; second click uses new coordinates; click reply alone never gives `hit`; conversion cases from the worked example.
