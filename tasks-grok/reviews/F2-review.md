# Kiro review of F2 (summary script)

Verdict: ACCEPT

Checked by Kiro, independently of the implementer:
1. Unit tests in the isolated copy: 36 tests pass (28 core + 8 new).
2. Built a trials.jsonl from the fixed data in the task by a separate script and ran
   `python3 -m aimlayer.harness.summary`. Output matches every expected number in the task:
   panorama testable 3, env_blocked 1, first 1/3, two-click 2/3, false-success 0/3, size 12 first 0/2 two-click 1/2,
   size 16 1/1 and 1/1; five_step testable 4, first 2/4, two-click 3/4, false-success 1/4, size 12 2/2 and 2/2,
   size 16 0/2 and 1/2; one verdict_mismatch entry (five_step s16_1); both groups marked small sample.
3. Scope: only `summary.py` and `test_summary.py` are new. `harness/__init__.py` differs from the repo copy and
   is not delivered (Kiro owns it). No other file was changed.
4. Code read: malformed lines are counted, not dropped silently; every rate prints k/n; env_blocked is excluded
   from denominators.

Not checked: behaviour on logs with other field types than the schema in design.md. Not needed for v1.
