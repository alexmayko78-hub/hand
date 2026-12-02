# Codex review (2026-11-27, run 2026-12-02) and what was done in helper v28

Reviewer: Codex CLI 0.172.0, read-only sandbox, task in review/codex-task-2026-11-27.md, report in
review/2026-11-27-codex-review.md. Verdict NEEDS_CHANGES, 14 findings.

| # | Finding | Done |
|---|---|---|
| 1 | a click could vanish from audit and attempt count if the after-check failed | the click is always returned (acted, counted as miss, check_failed); shot/park errors no longer drop the result; test |
| 2 | another request could move the pointer between hover and click; zoom evicted mid-call | helper v28: one desktop lock around every request except status; live: a guide request waited 13.2 s for a running series |
| 3 | claim freshness not atomic; shot timestamped after capture | covered by the desktop lock; shot time taken before the capture |
| 4 | windows_activate, launch, click_element, act_and_screenshot did not count as actions | they call note_act() |
| 5 | a confirm could hit a preview another request replaced | covered by the desktop lock (one request at a time) |
| 6 | do's screenshot fallback skipped required previews | do now hands back needs_confirm with the preview; test |
| 7 | the two-click cap was per spot, not per target; double click = 2 injections | per-target cap (app + target name, 2 misses, 10 min); double click documented as one try; click_detail records the button (not yet in series rows) |
| 8 | marker keys are real keys and skip guards; Escape race | claim replaces marker keys for new runs; Escape only after a fresh state read, never in mouse-only runs; the residual race (menu closing by itself between read and key) is accepted and documented |
| 9 | a retry could use a zoom taken before the miss | refused (zoom_before_miss); test |
| 10 | 16-bit random part in ids | 64-bit; test checks two ids differ |
| 11 | watcher: unknown task ids, repeats, rows after the last task | _claim_target: unknown ids kept apart, markers go to the next unclaimed task, unique repeat names, extra rows kept; test |
| 12 | gate8 restore wrote defaults, not the saved state | restores base.json incl. the mouse_only flag; reports failures |
| 13 | tests that would pass with the bug | id test now compares two ids; new tests for the fixes above. Helper-dispatcher tests with fakes not written (the helper is one big file outside the repo) |
| 14 | guide overstated cleanup and "already seen"; zoom_click dropped preview:true | guide reworded; preview and closeup forwarded; test |

Not fixed: series click_detail rows lack the button field; helper-level dispatcher tests.
