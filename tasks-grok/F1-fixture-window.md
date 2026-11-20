# F1: fixture window and layout generator

EXECUTABLE: true

Planner and acceptor: Kiro. Implementer: Grok (side task; the core layer in src/aimlayer is not yours to edit).

## Why
We measure click accuracy on a test window whose targets have known size and position, and whose own click log is the ground truth. Read `.kiro/specs/baseline-harness/requirements.md` (R1) and `design.md` (section Fixture) first.

## Allowed files (create only these; change nothing else)
- `src/aimlayer/harness/__init__.py` (empty docstring file)
- `src/aimlayer/harness/layout.py` (pure Python, no GTK import)
- `src/aimlayer/harness/fixture_app.py` (GTK4 via PyGObject)
- `tests/test_layout.py` (stdlib `unittest` only; pytest is not installed)

Do not add dependencies. Python 3 stdlib + PyGObject (Gtk 4.0) only. Comments in English.

## Interfaces

### layout.py
```python
SIZES = (12, 16, 24, 32)
def generate_layout(seed: int, screen_w: int, screen_h: int,
                    per_size: int = 3, margin: int = 100, min_gap: int = 60) -> list[dict]
```
- Returns `per_size` targets for each size in SIZES (12 targets by default), each `{"id": "s12_0", "size": 12, "rect": [x, y, 12, 12]}`; id is `s<size>_<index>`.
- Deterministic: same arguments give identical output (use `random.Random(seed)`).
- All rects lie inside `[margin, screen - margin]`, never overlap, and keep at least `min_gap` px between any two rects (gap measured between rect edges).
- Raise `ValueError` if the layout cannot be placed.

### fixture_app.py (command line)
```
python3 -m aimlayer.harness.fixture_app --layout-seed N --layout-out PATH --click-log PATH [--control PATH] [--screen WxH --layout-only]
```
- Normal mode: one fullscreen GTK4 window on the primary monitor, plain grey background (#808080), each target a flat square of its exact size, colour #c0392b (red). Draw with Gtk.DrawingArea so the squares are exact. No titlebar, no labels, no other widgets.
- Screen size for the layout is the primary monitor's logical size, read at runtime. Write `--layout-out` JSON as `{"seed": N, "screen": [w, h], "scale": monitor_scale, "targets": [...]}` (rects in window = logical pixels) before showing the window, replacing any existing file.
- Click handling: a `Gtk.GestureClick` for the primary button. On each press append one JSON line to `--click-log`: `{"t": time.monotonic(), "x": float, "y": float, "target": "<id>" or null}`. A click is a hit on a target when it lands inside that target's rect. Flush the file after every line.
- A hit target turns green (#27ae60) and stays green. A click that hits nothing changes nothing.
- `--control PATH`: poll the file every 100 ms. If it exists and contains the text `reset`, turn all targets red again, delete the control file, and append `{"t": ..., "event": "reset"}` to the click log.
- `--layout-only`: no window. Requires `--screen WxH`. Only write the layout file and exit 0. This lets tests run without a display.
- Window must not capture the keyboard in any way beyond default; no Escape handling. The process exits when it receives SIGTERM or the window closes.

## Acceptance criteria (Kiro checks each)
1. `PYTHONPATH=src python3 -m unittest discover -s tests` passes, including your new `tests/test_layout.py` with at least: determinism, all rects inside margins, no overlap, min_gap respected for 200 different seeds on 2560x1440, ids and sizes correct, different seeds give different layouts, `ValueError` on an impossible screen (for example 300x300).
2. `PYTHONPATH=src python3 -m aimlayer.harness.fixture_app --layout-seed 7 --screen 2560x1440 --layout-out /tmp/f1-layout.json --click-log /tmp/f1-clicks.jsonl --layout-only` exits 0 and writes valid JSON with 12 targets.
3. Kiro will start the window on the real desktop, click targets with ydotool, and compare the click log and colours. Your code must make that work; you do not need to run it on the desktop yourself.
4. No files outside the allowed list are changed.

## Done means
Report which files you wrote and the output of the test run. Do not claim the window works on the real desktop; Kiro verifies that.
