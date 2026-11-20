# Kiro review of F1 (fixture window and layout generator)

Verdict: ACCEPT

Checked by Kiro, independently of the implementer:
1. Unit tests: the full suite (core, harness and the new test_layout.py) passes.
2. `fixture_app --layout-only` writes a layout file with 12 targets and exits 0.
3. Real desktop (GNOME Wayland, 2560x1440, scale 1.0): the fixture opens fullscreen, the template controller sees
   all red squares in a screenshot, clicks made through the layer's own LocalDesktop (ydotool) were logged by the
   fixture at the intended targets (12 px and 32 px squares, both methods, `truth_hit=True` in all four trials),
   the clicked square turned green in the next screenshot, and the control-file reset turned all squares red again.
   The fixture process ends on SIGTERM (the runner starts and stops it per layout).
4. Scope: only `layout.py`, `fixture_app.py`, `test_layout.py` and `harness/__init__.py` changed. `__init__.py` is
   not delivered (Kiro owns it).
5. Code read: layout is deterministic from `random.Random(seed)`, edge gap measured between rect edges,
   hit testing is half-open and matches the drawn pixels, click log is flushed per line, the layout file is
   written atomically before the window shows.

Not checked: more than one monitor, scale other than 1.0. Both are out of scope for v1.
