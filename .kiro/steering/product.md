---
inclusion: always
---

# Product: Wayland Aim Layer

A thin aim-and-verify layer for screenshot-based mouse control on GNOME Wayland.
It is not a computer-use agent. The controlling agent (whoever looks at the screenshots: Kiro, Grok or Muse) decides what to click. This layer only makes the click land accurately and reports truthfully whether it did.

## v1 scope
In scope:
- The five-step aim-and-verify loop (see specs/aim-and-verify-core).
- A baseline harness that measures the old method against the five-step method: first on a fixture window with known targets and ground-truth click logs, then as a smoke test on freshly opened real apps (see specs/baseline-harness).

Out of scope for v1 (do not add, do not suggest as part of v1):
- A full computer-operating agent.
- Rewriting the desktop mouse stack.
- Clicking controls by accessibility name (proved unreliable on Wayland, disabled in the live system).
- Browser DOM/CDP control.
- Claims of generality. v1 is measured on one machine (the owner's OMEN, Ubuntu, GNOME Wayland).

## Public wording
Say only: "on GNOME Wayland, one-shot hit rate of screenshot clicking went from X% to Y%", with X and Y taken from testset/results.csv. Never say the layer "solves AI computer use".

## Disclosure
The layer builds on the owner's own earlier gateway helper (its region-crop screenshot and ydotool movement ideas), copied under base/ (muse-gui-helper.reference.py, crop-fix.patch.py). The README must say so. New work goes in src/, never in base/.

## Language
All specs, steering, code comments, README and submission text are in English.

## Numbers
Report under the actual controller. Muse figures are only claimed if Muse itself ran the full fixed set through the gateway with screenshot evidence. Otherwise the README says "local automated benchmark" and names the controller.
