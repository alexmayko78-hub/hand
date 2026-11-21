# Design: Hybrid control

## Pieces
- `src/aimlayer/a11y.py`: self-contained (stdlib + PyGObject Atspi). `AtspiBackend` wraps Atspi calls. `A11yRoute.observe()` and `act()` contain the logic over any backend. `focus_app()` handles the overview search. Tests use a fake backend (`tests/test_a11y.py`).
- `scripts/patch_helper.py`: copies a11y.py next to the live helper as `aimlayer_a11y.py` and adds the `a11y_observe`, `a11y_act` and `focus_app` input action types. It also fixes `windows_activate` so it verifies activation. It is idempotent and upgradeable. `scripts/helper_backup.sh` takes the rollback copy first.
- `scripts/enable_a11y_apps.sh`: adds `--force-renderer-accessibility` to the LX Music launcher. It is reversible.

## Why these choices
- Gateway untouched: `/v1/gui/input` forwards the actions list unchanged, so new action types need no change to the root-owned gateway and worker.
- No AT-SPI coordinates: on Wayland they are window-relative. GTK4 reports (0,0), and Shell `GetWindows` and `FocusApp` are denied.
- Polling verification: `do_action` returns True before the app reacts. Calculator took 0.36 to 1 s.
- Keyboard typing for Chromium: its entries have no EditableText. AT-SPI gives focus, and focus is confirmed before any key is sent.
- Overview for focus: the only focus path found that needs no mouse and is verifiable. `OverviewActive` can be read and set over D-Bus, so keys go out only while the overview is open.
- Content labels: Chromium list rows are unnamed sections. Joining their descendants' names (small containers only, at most 40 descendants) makes rows matchable. Ancestors of a match are dropped so the innermost row wins.

## Known limits (2026-11-21)
- Telegram (Qt) buttons expose only SetFocus. The chat header title is not in the tree.
- Chrome page content is exposed only sometimes.
- focus_app once read back "o1LX Music" from the search entry: two characters arrived that the layer did not type. The owner was typing at that moment (confirmed 2026-11-21), so they were most likely his keystrokes reaching the overview search. The layer refused to press Enter, and the next call worked.
- Focusing another app takes the keyboard focus from the person at the desk. The two-mice question is deferred by the owner.
