# Tasks: Hybrid control

Owner: Kiro. Requirements in brackets.

- [x] 1. Git baseline and rollback copy of the live helper. [R6.2]
- [x] 2. Read-only AT-SPI probe of the owner's apps. Action tests on a fresh Calculator. (docs/14) [R1, R3]
- [x] 3. `a11y.py`: observe, act (press, menu, set_text, type), polling verification, fallback reasons; unit tests with a fake tree. [R1 to R4]
- [x] 4. `focus_app` through the overview; real test on Calculator, Telegram, LX Music and back to the owner's window. [R5.1]
- [x] 5. Helper patch script; trial on a separate socket; live deploy; old operations rechecked (screenshot, key). [R4.1, R5.2, R6, R7]
- [x] 6. LX Music launcher flag (reversible); search, row menu and add-to dialog reachable through AT-SPI. [R2]
- [x] 7. Muse usage notes (docs/15). [R4]
- [x] 8. (superseded by task sets C-G) Muse runs a fixed task set (LX favorite, Telegram Saved Messages, Telegram group search) through the gateway; verdicts from the audit log and the final state.
- [x] 9. Results tooling counts AT-SPI actions, zoom clicks, refusals and gateway exec calls. (hybrid_rig)
- [x] 10. Task set E with fixed start state and automatic checks (desk_tasks), run by Muse.
- [x] 11. Screenshot fallback as zoom + click_in_zoom: helper converts coordinates, one click per zoom, two quiet clicks per spot, reaction check by AT-SPI tree, local pixels and whole screen; strict_clicks switch refuses raw clicks. Real test on Calculator. [R3.4, R4]
- [x] 12. Muse run of the task set again with strict_clicks on (run F): 7/7, 0 exec calls, no click-rule breach.
- [x] 14. Key guard: raw key/type name their target window and are refused on a mismatch; required under strict_clicks. Start marker moved to F16 (F13 opened Settings). Real test on Calculator.
- [x] 15. Gate 1.1: a click that raises an already-open window of another app counts as a miss; the same point after a miss is refused. Run G pattern is stopped after 1 click (test).
- [x] 16. Gate 1.2: Set-of-Mark candidates on zoom images (marks.py), click_in_zoom by mark. Real test: Telegram paperclip mark 1 hit and opened Choose Files.
- [x] 17. Gate 1.3: focus-only (Qt) buttons pressed by AT-SPI focus plus Enter/Space; expect on window title checks the real foreground. Real test: 3 of 6 presses opened the chooser (first Enter after a closed chooser is swallowed); verified matched reality in 6 of 6.
- [x] 18. Gate 1.4 (kiro): fixture one-shot hit rate with zoom + marks. Before fixes 22/24 (16 px 5/6); after patch v9 (pointer re-home, near-click reaction, retry rule) 36/36, landing 0 px. Acceptance met for kiro.
- [x] 19. Gate 1.4 (muse): same fixture run by Muse through the gateway (zoom_external): 36/36.
- [ ] 13. README and write-up.
