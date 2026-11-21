# Tasks: Hybrid control

Owner: Kiro. Requirements in brackets.

- [x] 1. Git baseline and rollback copy of the live helper. [R6.2]
- [x] 2. Read-only AT-SPI probe of the owner's apps. Action tests on a fresh Calculator. (docs/14) [R1, R3]
- [x] 3. `a11y.py`: observe, act (press, menu, set_text, type), polling verification, fallback reasons; unit tests with a fake tree. [R1 to R4]
- [x] 4. `focus_app` through the overview; real test on Calculator, Telegram, LX Music and back to the owner's window. [R5.1]
- [x] 5. Helper patch script; trial on a separate socket; live deploy; old operations rechecked (screenshot, key). [R4.1, R5.2, R6, R7]
- [x] 6. LX Music launcher flag (reversible); search, row menu and add-to dialog reachable through AT-SPI. [R2]
- [x] 7. Muse usage notes (docs/15). [R4]
- [ ] 8. Muse runs a fixed task set (LX favorite, Telegram Saved Messages, Telegram group search) through the gateway; verdicts from the audit log and the final state.
- [ ] 9. Results tooling counts AT-SPI actions next to clicks; README and write-up.
