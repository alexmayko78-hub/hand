# Requirements: Aim-and-Verify Core Loop

## Introduction
When an agent sees the desktop only through screenshots and clicks through a virtual mouse, small targets (about 12 to 36 px) are often missed by a few pixels, and the agent often cannot tell it missed. This feature is a library that, given a target, locates it coarsely on a downscaled screenshot, measures a precise point inside a full-resolution crop, clicks, and decides from a verification screenshot whether the click worked. It stops after two clicks and reports honestly.

The layer does not decide what to click. A **Locator** (whoever looks at the images: a template matcher, Kiro, Grok or Muse) supplies points. A **Verifier** decides hit or miss from images. The layer supplies the procedure, the conversions, the attempt limit and the record. It runs on the local desktop session (GNOME Wayland): local screenshot and ydotool, no gateway.

## Requirements

### R1. Coarse location from a downscaled screenshot
Acceptance criteria:
1. WHEN an aim starts, THE layer SHALL take a full screenshot at scale 0.5 and keep its width, height, physical_width and physical_height.
2. WHEN the Locator returns a coarse point, THE layer SHALL convert it to physical pixels with `physical_width / width` from that shot, not a hard-coded 0.5.
3. IF the screenshot fails, THEN THE layer SHALL stop with outcome `capture_failed` and zero clicks.

### R2. Region crop at full resolution
Acceptance criteria:
1. THE layer SHALL capture a crop centred on the coarse point in physical pixels, default 240 x 240, clamped to the screen.
2. THE layer SHALL use the region actually returned (it may be clamped) in all later conversions.
3. IF the Locator says the target is not inside the crop, THEN THE layer SHALL NOT click and SHALL return `unverified` with a note. (Re-cropping is deferred beyond v1.)

### R3. Measure in the crop and convert to a click point
Acceptance criteria:
1. THE layer SHALL accept a measured point in crop pixels and reject points outside the crop.
2. THE layer SHALL compute `physical = region.origin + crop point` and click in physical pixels.
3. THE conversion SHALL be pure functions with unit tests (scale 0.5, scale 1.0, clamped region, rounding, rejection).

### R4. Click followed by a verification screenshot
Acceptance criteria:
1. THE layer SHALL click through the `Desktop` adapter, wait a settle delay (default 300 ms), then capture a full screenshot and a full-resolution crop of the same region.
2. THE layer SHALL keep before and after images for every attempt and record their paths.

### R5. Verification from screenshots only
Acceptance criteria:
1. THE layer SHALL set outcome `hit` only when the Verifier returns `hit` for the post-click images.
2. The click tool's own success reply SHALL NOT be used as evidence.
3. IF the Verifier cannot decide, THEN the outcome SHALL be `unverified`, which counts as not hit.
4. IF the target is not visible before the first click, THEN the outcome SHALL be `env_blocked` with zero clicks.

### R6. At most two clicks, then stop
Acceptance criteria:
1. THE layer SHALL perform at most 2 clicks per target per aim call, enforced in code.
2. A second click SHALL only follow a miss, and SHALL use a fresh crop and a newly measured point. If the new point equals the first click's coordinates, THE layer SHALL NOT click and SHALL return `failed` with a note.
3. AFTER the second miss, THE layer SHALL return outcome `failed` with both attempts' evidence.
4. A caller requesting a third click SHALL receive an error.

### R7. Structured result and log
Acceptance criteria:
1. THE result SHALL contain: outcome (`hit`, `failed`, `unverified`, `capture_failed`, `env_blocked`), click count, `first_hit`, `controller`, and per attempt the region, measured crop point, click point, and image paths.
2. THE layer SHALL write each result as one JSON line to a run log file. results.csv is generated from these logs (see baseline-harness).
3. THE layer SHALL NOT turn a miss into a hit in any field.

### R8. Desktop adapter
Acceptance criteria:
1. THE layer SHALL reach the desktop only through an adapter with `screenshot(scale, region)` and `click(x, y)` in physical pixels.
2. A real adapter SHALL capture via the GNOME Shell screenshot D-Bus call with the portal as fallback, and move the pointer with ydotool, following the approach in base/muse-gui-helper.reference.py. The adapter owns the physical-to-logical conversion.
3. A fake adapter SHALL exist for tests and SHALL simulate hit, miss, capture failure and a clamped region.
4. THE layer SHALL NOT modify base/.

## Out of scope
Choosing what to click, task planning, clicking by accessibility name, other desktops, the Muse gateway.
