---
inclusion: always
---

# Workflow and budget

- Autonomy (owner decision 2026-11-20): routine work goes ahead without asking: local git commits, read-only probes, code, tests, fixes, docs, and changes to the live GUI helper with a rollback baseline taken first.
- Ask first only for: a change of direction or scope, a major architecture change, a change to safety policy or acceptance criteria, or anything irreversible (destructive, payment, sending sensitive data out). Judge risk by what an action really does, not by a button's name.
- Report after each meaningful feature or test stage: what was done, the measured results, and the open problems. Do not ask about small technical details.
- Plan backwards from 2026-12-05 and keep time for final testing, fixes and submission.
- Model: Claude Sonnet for specs and main development. Switch only when the owner says so.
- Stack: Python 3 standard library, Pillow, and PyGObject/GTK4 (already installed; used for the fixture window and the portal screenshot). Add no other dependency without asking.
- Keep files small and plain. No unrequested refactors or features.
- Tests: stdlib `unittest` (pytest is not installed) for pure logic: coordinate conversion, attempt limit, log and CSV writing. Run with `PYTHONPATH=src python3 -m unittest discover -s tests`.
- Real-desktop runs are automated on this machine's desktop session (local screenshot + ydotool + AT-SPI), see docs/00-当前方向与进度.md. Muse runs through the gateway once a feature works locally.
- Commit messages are short and in English.
- Never add .kiro/ to .gitignore. The Kiroween rules need it tracked at repo root.
- Live helper changes: back up, then patch the live helper directly and test in the real
  environment. No dry runs on copies (owner 2026-11-22: they waste time and tokens).
- Agent hooks stay off unless the owner asks, because each trigger spends credits.

## Division of labour (owner decision 2026-11-14)
- Kiro owns the skeleton: specs, steering, core implementation (coords, aim loop, local adapter, harness core). This keeps the Kiro evidence chain whole.
- Grok works through the owner's `loop` tool (~/Desktop/loop) on side tasks only: fixture window, summary script, target notes, code review. Kiro writes the task file and acceptance criteria and accepts or rejects the result. Grok does not edit src/aimlayer core files.
- Muse runs the measured task sets through the gateway; Kiro writes the prompts, accepts or rejects from the final state and audit, and records results with the harness.
