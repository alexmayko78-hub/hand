# src
`aimlayer/` is the package:
- `a11y.py`: AT-SPI route (observe, act, verify, typing).
- `zoom.py`: screenshot fallback (zoom, click_in_zoom).
- `core.py` and `coords.py`: five-step aim loop and coordinate maths.
- `local_desktop.py`: local capture and click.
- `harness/`: fixture, Muse rigs, task sets, results tooling.

The live GUI helper loads `a11y.py` and `zoom.py` through `scripts/patch_helper.py`.
