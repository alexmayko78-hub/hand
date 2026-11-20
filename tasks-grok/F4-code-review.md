# F4: independent code review of the core layer (opinions only)

EXECUTABLE: true

Planner and acceptor: Kiro. Reviewer role for Grok. **You change no source or test file.**

## Why
Kiro wrote the aim-and-verify core. A second reader should look for real defects before the numbers are published.

## Allowed file (create only this)
- `review/grok-core-review.md`

## What to read
`src/aimlayer/` (types, coords, desktop, core, evidence, fake, local_desktop), `src/aimlayer/harness/` (runner, panorama, template, interactive, to_csv, __main__), the tests, and the rules in `.kiro/steering/honesty-and-retry-rules.md` and `.kiro/specs/*/requirements.md`.

## What to look for
1. Any path where a click can be reported as a hit without a verification screenshot, or where a third click can happen.
2. Coordinate conversion mistakes (physical, downscaled, crop, logical) and rounding.
3. Places where ground truth from the fixture could leak to the controller (template locator, interactive requests).
4. Places where the CSV or logs could contradict each other (hit, first_hit, false_success, verdict_mismatch, attempts).
5. Races or timing risks (fixture reset, settle delay, file protocol).
6. Anything in the code that differs from the specs.

## Output format
For each finding: file and line, what is wrong, how to reproduce or why you think so, severity (blocker / should-fix / nit). Put findings you are unsure about under "Questions", not as defects. If you find nothing in a category, say so explicitly. English only.

## Acceptance criteria (Kiro checks)
1. The review file exists and covers all six categories.
2. Every finding names a file and a line that actually exists.
3. No other file is changed.
