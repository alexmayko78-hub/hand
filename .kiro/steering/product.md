---
inclusion: always
---

# Product: Wayland Aim Layer

Desktop control for AI agents on GNOME Wayland that is accurate and honest about results.
The controlling agent (Muse first; later other models) decides what to do. The layer carries out the action by the most reliable route it can find and reports truthfully whether it worked.

## Scope (owner decisions 2026-11-20 and 2026-11-21; current state in docs/00-当前方向与进度.md)
- Goal: AI agents (Muse first) operate desktop apps with mouse and keyboard accurately and reliably, like a person. By 2026-12-05 06:00 SGT, a stable, working entry that meets the Kiroween rules.
- This project is only about mouse and keyboard control, the part that does not work well yet. The command line is out of scope: Muse already handles it well. Measured runs may forbid it, because they measure mouse and keyboard ability.
- Web pages are out of scope too: Muse drives them through its own browser extension.
- Route order inside that scope: (1) AT-SPI actions and state read-back, never AT-SPI coordinates, because they are window-relative on Wayland and caused fake successes; (2) AT-SPI focus plus a key for controls that only expose SetFocus; (3) screenshot fallback with zoom + click_in_zoom, rules enforced in code; app shortcuts only with the key guard.
- Work order, agreed 2026-11-21: Gate 1 accuracy of the basic actions (acceptance: one-shot hit rate >= 90% on 16 px fixture targets); Gate 2 automatic route choice and recovery; Gate 3 unseen apps and tasks written by someone else, plus a long run. Then submission material.
- Keep what already works (gateway, its authentication, Tailscale, harness). No unnecessary refactors.
- Not now: two independent mice (GNOME has a single seat; decided 2026-11-21), a separate AI desktop, DeepSeek/GPT, API keys.

## Public wording
Only measured results, each under the controller that produced it, with the machine and sample size stated. Never say the layer "solves AI computer use".

## Disclosure
The layer builds on the owner's own earlier gateway helper (its region-crop screenshot, ydotool movement and AT-SPI code), copied under base/ (muse-gui-helper.reference.py, crop-fix.patch.py). The README must say so. New work goes in src/; base/ stays an unchanged reference copy.

## Language
All specs, steering, code comments, README and submission text are in English.

## Numbers
Report under the actual controller. Muse figures are only claimed if Muse itself ran the tasks through the gateway with verification evidence. Otherwise the README says "local automated benchmark" and names the controller.
