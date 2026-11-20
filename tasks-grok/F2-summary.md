# F2: summary script for trial logs

EXECUTABLE: true

Planner and acceptor: Kiro. Implementer: Grok (side task; do not edit anything under src/aimlayer except the one new file below).

## Why
After a measurement run we print the three headline numbers per controller and method. Read `.kiro/specs/baseline-harness/requirements.md` (R7) and the section "Trial log schema" in `design.md`.

## Allowed files (create only these)
- `src/aimlayer/harness/summary.py`
- `tests/test_summary.py` (stdlib `unittest` only)
- If `src/aimlayer/harness/__init__.py` does not exist, create it as an empty file with a one-line docstring.

Python 3 stdlib only. Comments in English.

## Interface
```python
def load_rows(paths: list[str]) -> list[dict]      # each path is a trials.jsonl file or a directory searched recursively for trials.jsonl; skip blank lines
def summarize(rows: list[dict]) -> dict
def format_report(summary: dict) -> str
# CLI: python3 -m aimlayer.harness.summary PATH [PATH ...]   (prints the report)
```
Rules:
- Group rows by `(controller, method)`.
- A row is *testable* unless `outcome == "env_blocked"`. Rates use testable rows only. Count env_blocked rows separately per group.
- first-click hit rate = testable rows with `first_hit` true / testable rows.
- two-click hit rate = testable rows with `hit` true / testable rows (a hit within at most two clicks).
- false-success rate = testable rows with `false_success` true / testable rows.
- Also break each group down by `size` (rows whose size is null go under key `None`, printed as `n/a`).
- Collect rows with `verdict_mismatch` true into a list of `(controller, method, target_id, seed)`.
- Every rate prints as `k/n (xx.x%)`; when n is 0 print `0/0 (n/a)`.
- If a group has fewer than 20 testable rows, add the text `(small sample)` after its header line.
- Output must never print a rate without its k/n.
- Ignore nothing silently: rows missing a required field (`controller`, `method`, `outcome`) are skipped and counted; print `skipped N malformed rows` when N > 0.

## Fixed test data (must be in your test, exactly)
All rows have controller `template`. Columns: method, target_id, size, outcome, attempts, hit, first_hit, false_success, verdict_mismatch.
```
panorama,  s12_0, 12, failed,      2, false, false, false, false
panorama,  s12_1, 12, hit,         2, true,  false, false, false
panorama,  s16_0, 16, hit,         1, true,  true,  false, false
panorama,  s16_1, 16, env_blocked, 0, false, false, false, false
five_step, s12_0, 12, hit,         1, true,  true,  false, false
five_step, s12_1, 12, hit,         1, true,  true,  false, false
five_step, s16_0, 16, hit,         2, true,  false, false, false
five_step, s16_1, 16, failed,      2, false, false, true,  true
```
Expected results (assert these):
- panorama: testable 3, env_blocked 1, first 1/3, two-click 2/3, false-success 0/3. By size: 12 -> n 2, first 0/2, two-click 1/2; 16 -> n 1, first 1/1, two-click 1/1.
- five_step: testable 4, env_blocked 0, first 2/4, two-click 3/4, false-success 1/4. By size: 12 -> n 2, first 2/2, two-click 2/2; 16 -> n 2, first 0/2, two-click 1/2.
- mismatch list: exactly one entry for five_step s16_1.
- both groups carry the `(small sample)` note.
Additional tests: empty input; a row with missing `outcome` is skipped and counted; `load_rows` reads a directory recursively (use `tempfile`).

## Acceptance criteria (Kiro checks)
1. `PYTHONPATH=src python3 -m unittest discover -s tests` passes.
2. `PYTHONPATH=src python3 -m aimlayer.harness.summary <dir with a trials.jsonl built from the fixed data>` prints the expected numbers.
3. No other files changed.

Report the files you wrote and the test output. Do not run anything on the desktop.
