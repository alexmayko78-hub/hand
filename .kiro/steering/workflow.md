---
inclusion: always
---

# Workflow and budget

- Spec first. Do not write implementation code until the owner approves the specs.
- Work one task at a time from tasks.md, then stop and report. Do not chain tasks to burn credits.
- Model: Claude Sonnet for specs and main development. Switch only when the owner says so.
- Stack: Python 3 standard library, Pillow, and PyGObject/GTK4 (already installed; used for the fixture window and the portal screenshot). Add no other dependency without asking.
- Keep files small and plain. No unrequested refactors or features.
- Tests: stdlib `unittest` (pytest is not installed) for pure logic: coordinate conversion, attempt limit, log and CSV writing. Run with `PYTHONPATH=src python3 -m unittest discover -s tests`.
- Real-desktop runs are automated on this machine's desktop session (local screenshot + ydotool), see docs/07-测试交接.md. Gateway and Muse are not used for iteration.
- Commit messages are short and in English.
- Never add .kiro/ to .gitignore. The Kiroween rules need it tracked at repo root.
- Agent hooks stay off unless the owner asks, because each trigger spends credits.

## Division of labour (owner decision 2026-11-14)
- Kiro owns the skeleton: specs, steering, core implementation (coords, aim loop, local adapter, harness core). This keeps the Kiro evidence chain whole.
- Grok works through the owner's `loop` tool (~/Desktop/loop) on side tasks only: fixture window, summary script, target notes, code review. Kiro writes the task file and acceptance criteria and accepts or rejects the result. Grok does not edit src/aimlayer core files.
- Muse only spot-checks and confirms any public number. Iteration never waits for Muse.
