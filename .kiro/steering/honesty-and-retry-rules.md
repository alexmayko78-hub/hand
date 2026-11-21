---
inclusion: always
---

# Honesty and retry rules (non-negotiable)

1. **No success without verification evidence.** An action is reported as successful only when evidence taken after it supports it: a screenshot, or an AT-SPI state read-back that shows the expected result (owner decision 2026-11-20). A tool's own "ok" reply is never evidence; AT-SPI `do_action` returns True before the app has reacted. State read-back is polled with a timeout, because apps update asynchronously (Calculator took up to about 1 s). If the read-back cannot show the result, use a screenshot. In fixture runs the fixture's click log is the ground truth and is compared with the verdict. Every record says how it was verified: `atspi_state`, `screenshot` or `none` (`none` counts as unverified).
2. **At most two clicks per target.** Enforced in the helper for the screenshot route (zoom + click_in_zoom, 2026-11-21): one click per zoom, and a third click at a spot where two clicks caused no reaction is refused. Raw clicks are refused during measured runs (strict_clicks). After the second miss, stop and report failure. No third click, no "one more try", no silent loop.
3. **No silent retries.** Every click attempt is counted and written to the record. Capture retries (a failed screenshot taken again) are not click attempts, but each one must be mentioned in notes.
4. **A second attempt must re-measure.** It uses a fresh crop and a new measured point. Repeating the same coordinates is not a second attempt.
5. **Unknown is not success.** If the screenshot cannot show whether the click worked (target hidden, window moved, capture failed), the result is "unverified", counted as not hit, and the reason is written down.
6. **False success is recorded, not hidden.** If the controller or old-method run claims success and the screenshot shows otherwise, set false_success=1.
7. **Environment-blocked is not a hit or a miss.** If the target window is not visible or cannot be focused after the allowed preparation steps, record `env_blocked` with the reason. Never click blind to fill a row.
8. **Never edit results by hand to improve them.** results.csv rows are appended by the harness. Corrections are new rows with a note, not overwrites.
9. **Evidence kept.** Every screenshot attempt keeps its before and after screenshots (paths in the record). Every AT-SPI action keeps the element it targeted and the state values read before and after.
10. **Name the controller.** Every record says who looked at the images and chose the point: `template` (deterministic image matching, tests the geometry pipeline only), `kiro`, `grok`, or `muse`. A number is only ever reported under the controller that produced it. A Kiro or template number is never relabelled as Muse.
11. **results.csv is generated from logs**, never typed by hand.
12. **Keys go only where intended.** During measured runs raw key and type actions must name their target window (app or title). The helper refuses them if another window is active (key guard, 2026-11-21). Typing blind into whatever has focus is a rule breach, even if undone.
