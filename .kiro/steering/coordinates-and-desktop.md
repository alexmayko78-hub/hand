---
inclusion: always
---

# Coordinates and local desktop access

Runs happen on this machine's own desktop session (GNOME Wayland, Ubuntu): Kiro locally, Muse through the gateway, which uses the patched live helper (scripts/patch_helper.py). The old helper (base/muse-gui-helper.reference.py, 1449 lines, copied 2026-11-14) is the reference for how capture and ydotool movement work here. Re-check it before porting anything.

## Coordinate spaces
1. **Physical pixels**: the real screenshot size. This is the layer's single working space. Every region, measured point and click target is expressed in physical pixels.
2. **Downscaled shot pixels**: a 0.5-scale panorama is smaller than physical. Convert with `physical = shot * (physical_width / shot_width)`, using the real sizes of that shot, never a hard-coded 0.5.
3. **Logical pixels**: what ydotool absolute moves use (Mutter scaling). Only the local desktop adapter converts physical to logical. Nothing else computes logical pixels.

## Lessons from the old helper (why this matters)
- Its region screenshot is a crop of the physical image at scale 1.0, clamped to the screen.
- Its click mapping (`map_xy`) used the size of the *last full screenshot* kept as hidden state, and region shots did not update it. A caller that assumed 0.5 could be off by a factor. The local adapter has no hidden state: click coordinates are always physical pixels.
- Conversion chain for a point measured in a crop: `physical = region.origin + crop point`. For a coarse point on a downscaled shot: `physical = shot point * (physical_width / shot_width)`.
- Never estimate coordinates by eye on a large image. Measure inside the crop.

## Rules for this code
- The layer reaches the desktop only through the `Desktop` adapter interface (screenshot, click). Tests use a fake.
- Pure conversion functions have unit tests with fixed numbers.
- Do not modify base/. The live GUI helper (~/.local/lib/muse-gui/muse-gui-helper.py) may be changed only after a rollback copy is taken (owner decision 2026-11-20). Root-owned gateway files in /opt stay unchanged unless the owner agrees. Do not touch windows the user already has open.
- Real-app smoke tests open new instances only. Never click Wi-Fi toggles, real browser tabs, or any irreversible target.
- Launching an app does not guarantee a fresh window. GNOME Text Editor restores its session and showed the owner's open bash.md (2026-11-20). Check the window title and content before acting, and never write into a document the test did not create.

## AT-SPI (probed 2026-11-20, docs/14)
- Never click AT-SPI coordinates. GTK4 apps report screen extents as (0,0); only window-relative extents are right, and GNOME refuses `Shell.Introspect.GetWindows`. Use AT-SPI for actions (`do_action`), text (`EditableText`) and state read-back only.
- `do_action` returns True immediately. Verify by polling state with a timeout.
- `EditableText.set_text_contents` replaces the whole content. Use it only on single-line fields the task targets.
- If a target window is not visible or cannot be focused, record `env_blocked` with the reason. Never click blind.

## Port notes (checked 2026-11-14 against base/muse-gui-helper.reference.py and this machine)
- GNOME Shell's screenshot D-Bus call returns "Screenshot is not allowed" on GNOME 50.1 here. The xdg-desktop-portal call works with no prompt and returns physical pixels (2560x1440, scale 1.0).
- ydotool absolute moves are not used. The old helper drives the pointer to the top-left corner with a large negative relative move, then moves relative to it. This needs the flat acceleration profile (`org.gnome.desktop.peripherals.mouse accel-profile`). LocalDesktop sets it for the session and restores the saved value in `close()`.
- Calibration test (2026-11-14, fullscreen GTK window logging press positions): clicks at (100,100), (1280,720), (2400,60), (2540,1420), (37,1301) landed exactly on those pixels.
- Physical to logical: `logical = physical / monitor_scale + monitor_origin`, with scale and origin from Mutter DisplayConfig (primary monitor). v1 assumes a single monitor.
