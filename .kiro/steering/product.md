---
inclusion: always
---

# Product: Wayland Aim Layer

Desktop control for AI agents on GNOME Wayland that is accurate and honest about results.
The controlling agent (Muse first; later other models) decides what to do. The layer carries out the action by the most reliable route it can find and reports truthfully whether it worked.

## Scope (owner decision 2026-11-20, replaces the v1 scope)
- Goal: by 2026-12-05 06:00 SGT, a stable, working entry that meets the Kiroween rules.
- Routes are combined and judged by measured stability: AT-SPI actions and state read-back where an app exposes them, keyboard where that is simpler, and the five-step screenshot method as the fallback.
- AT-SPI is used for actions and reading state only, never for click coordinates (on Wayland its coordinates are window-relative; clicking them caused fake successes).
- Keep what already works (screenshot control, five-step loop, harness, Tailscale, gateway and its authentication). No unnecessary refactors.
- Muse runs the full flow first. DeepSeek, GPT, API keys and the demo video are not worked on now.
- Web pages are not this layer's job: Muse reads and drives them through its own browser extension (owner, 2026-11-21). This layer covers desktop apps.
- Not now: two independent mice for human and AI; rewriting the mouse stack.
- The plan is docs/13-开发计划-混合控制.md.

## Public wording
Only measured results, each under the controller that produced it, with the machine and sample size stated. Never say the layer "solves AI computer use".

## Disclosure
The layer builds on the owner's own earlier gateway helper (its region-crop screenshot, ydotool movement and AT-SPI code), copied under base/ (muse-gui-helper.reference.py, crop-fix.patch.py). The README must say so. New work goes in src/; base/ stays an unchanged reference copy.

## Language
All specs, steering, code comments, README and submission text are in English.

## Numbers
Report under the actual controller. Muse figures are only claimed if Muse itself ran the tasks through the gateway with verification evidence. Otherwise the README says "local automated benchmark" and names the controller.
