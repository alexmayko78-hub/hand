# Grok review of the aim-and-verify core

Review only. No source or test file was changed. This is not an acceptance verdict.

Read: `src/aimlayer/` (`types.py`, `coords.py`, `desktop.py`, `core.py`, `evidence.py`, `fake.py`, `local_desktop.py`), `src/aimlayer/harness/` (`runner.py`, `panorama.py`, `template.py`, `interactive.py`, `to_csv.py`, `__main__.py`, plus `fixture_app.py`, `layout.py`, and `summary.py` where the six checks depend on them), the tests, `.kiro/steering/honesty-and-retry-rules.md`, and `.kiro/specs/*/requirements.md`. Design docs were used only to interpret those requirements.

Checks beyond reading: local Python calls of `coords`, `make_record`, and `to_csv`, and a Pillow simulation of the template size filter. No live desktop session and no model calls. Line numbers refer to the tree that was reviewed.

No blocker. I did not find a path that sets outcome `hit` from the click tool's own reply, and I did not find a path that clicks a third time inside one `aim()` or `panorama_aim()` call. The defects below can still drop trials out of the denominator, click one pixel off, or make `outcome` and the CSV `hit` column disagree.

## 1. Hit without a verification screenshot, or a third click

No defect in the narrow sense.

`aim()` (`core.py` lines 99-122) and `panorama_aim()` (`panorama.py` lines 46-65) click, then take a post-click screenshot, then set outcome `hit` only when `verifier.check` returns `"hit"`. If that capture raises, both return `unverified` before the verifier runs (`core.py` lines 110-115, `panorama.py` lines 56-60). The click return value is ignored. `FakeVerifier` in tests can force a verdict, but the production `ColourVerifier` does read the after image.

A third click does not happen inside one call. Both loops are `for _ in range(MAX_CLICKS)` with `MAX_CLICKS = 2` (`core.py` lines 13 and 68, `panorama.py` line 36). Each iteration spends the budget once. `ClickBudget.spend` raises `AttemptLimitError` on a further spend (`core.py` lines 41-44), and `tests/test_core.py` line 169 covers that direct call. The public loop does not make that third spend: after two misses it returns `failed` (`core.py` line 128, `panorama.py` line 70). The harness uses a new budget for every trial, so the two methods on one target are two separate caps of two, with a reset between them (`runner.py` lines 168-197).

Related defects that are not themselves a third click or an unverified hit:

- A second click is allowed to reuse the first click's coordinates. See finding 6.1.
- `verified_by_screenshot` can be 1 when the post-click capture failed. The outcome in that case is `unverified`, not `hit`. See finding 4.2.
- Nit. `aim()` defaults to `NullEvidence` (`core.py` lines 48-51, `evidence.py` lines 12-18). A caller that omits the store can get outcome `hit` with empty paths. The shot was still passed to the verifier in memory. `run_layout` does pass a real `Evidence` (`runner.py` line 171).

## 2. Coordinate conversion

The main ratio path is right. `coarse_to_physical` uses that shot's `physical_width / width` and `physical_height / height` (`coords.py` lines 14-17), not a hard-coded 0.5. Crops are clamped by the adapter and later math uses `crop.region` (`core.py` lines 87-97, `local_desktop.py` lines 140-143). `tests/test_coords.py` locks the design worked example, half-up rounding, and rejection of points already outside the crop.

### 2.1 A point inside the crop can round to a pixel outside it

- File: `src/aimlayer/coords.py` lines 36-44, used from `src/aimlayer/core.py` line 97.
- Severity: should-fix.
- What is wrong: `point_in_crop` treats the crop as half-open `[0, w) x [0, h)`. `crop_to_physical` rounds with half-up only after that test. A point in `[w - 0.5, w)` is accepted and then rounds to `region.x + w`, which is the first pixel outside the crop. The same happens on the bottom edge.
- Why: local check, region `(100, 50, 240, 240)`, point `(239.5, 10)`. `point_in_crop` is true. `crop_to_physical` returns `(340, 60)`. The crop covers x `[100, 340)`. Pixel 340 is outside. `(239.4, 10)` stays inside at x 339, so this is the half-up boundary, not every edge point. The template centroid of a square that sits fully inside the crop does not land here. An interactive measure answer on the centre of the last pixel does (`w - 0.5`). `tests/test_coords.py` lines 44-50 never pass a point in that last half pixel.

### 2.2 Panorama rounds with banker's `round`, the crop path rounds half-up

- File: `src/aimlayer/harness/panorama.py` line 45, contrasted with `src/aimlayer/coords.py` lines 9-11.
- Severity: should-fix.
- What is wrong: the five-step click uses `coords._round` (half up). The panorama click uses `int(round(...))`, which is half to even. The two methods can move the same physical coordinate to different pixels. `LocalDesktop.click` uses the same banker's `round` for physical-to-logical (`local_desktop.py` lines 171-172). At monitor scale 1 and an integer physical pixel, that division does not hit a half, so the adapter line is idle on the machine described in the steering notes. The panorama line is not.
- Why: `int(round(20.5))` is 20 and `int(round(308.5))` is 308. `_round` of those values is 21 and 309. `int(round(1.5))` and `_round(1.5)` both return 2, so the split shows up when the integer part is even. It triggers when the physical coordinate is exactly `n + 0.5`. Template centroids on an exact 0.5 shot are often integers (`mean index + 0.5`, times 2), but a LANCZOS centroid whose index mean is `k + 0.25` becomes `n + 0.5` after multiplying by 2, and an interactive coarse answer can do the same. One pixel is enough to miss a 12 px target or to bias panorama against five-step.

### 2.3 Fixture sizes are logical pixels; the template treats them as physical

- File: `src/aimlayer/harness/fixture_app.py` lines 184-190, `src/aimlayer/harness/runner.py` lines 98-99, `src/aimlayer/harness/template.py` lines 91 and 114.
- Severity: should-fix.
- What is wrong: the fixture builds the layout from Gdk monitor geometry and stores monitor `scale` in the layout JSON. Gdk geometry is in application pixels. The harness then drops `scale` and passes each target's logical `size` through `Target`. The template's expected side is `size * shot_width / physical_width` on a full shot, and plain `size` on a crop. That corrects screenshot downscale only. It does not multiply by monitor scale. Screenshot blobs are physical. The steering rule is that physical pixels are the working space and only the desktop adapter converts to logical pixels.
- Why: Pillow simulation of a logical 12 px square drawn as 24 physical pixels, then downscaled 0.5 with Lanczos. The template expects side 6. The blob side is 12. `_size_match` is false, so `coarse()` returns `None`. `core.py` lines 74-77 then record `env_blocked` with zero clicks, and the summary drops that trial from the hit-rate denominator (finding 6.2). At scale 1 the two spaces match, which agrees with the steering note that this machine is 2560x1440 at scale 1.0. The layout file already has the scale and nothing reads it, so a scaled session fails closed into `env_blocked` instead of converting.
- Position chain on that same session is a separate question (section Questions). This finding is the size filter.

### 2.4 Physical-to-logical setup failures are silent

- File: `src/aimlayer/local_desktop.py` lines 116-117, 160-163, and 180-182.
- Severity: should-fix.
- What is wrong: if the Mutter `GetCurrentState` call raises, `monitor_scale_and_origin` returns `(1.0, 0, 0)` and the click continues. If `gsettings set accel-profile flat` fails, the return value is ignored and the relative move still runs. Flat acceleration is what makes those relative moves match pixels (steering, coordinates). If the saved profile could not be read, `close()` writes an empty string back.
- Why: there is no note on the trial when this happens, so the miss looks like a method miss. On the documented scale-1 machine the fallback scale is the right scale. A failed profile change would not be.

### 2.5 Panorama does not clamp the click to the screen

- File: `src/aimlayer/harness/panorama.py` lines 44-48.
- Severity: should-fix.
- What is wrong: five-step only clicks inside the clamped crop, apart from finding 2.1. Panorama converts the coarse point and clicks it with no screen test. Baseline requirement R8.3 says clicks stay inside the fixture window (or a smoke window the harness opened). The fixture is fullscreen only while that assumption holds.
- Why: coarse point `(10000, 10000)` on a 1920x1080 shot of a 3840x2160 screen becomes physical `(20000, 20000)`. An interactive answer of that shape is enough. The template locator returns centroids inside the image, so the template batch does not hit this. The interactive controller can.

## 3. Ground truth leaking to the controller

No defect found in the data the locator actually receives.

`TemplateLocator` does not read `layout.json` or the click log. It sees `Target.description`, built by `target_description` (`template.py` lines 67-71) from size and a left-to-right ordinal. `runner.target_for` (`runner.py` lines 57-60) computes that ordinal from layout rectangles, but the rectangles themselves are not put on the `Target`. With `sigma == 0` the layout seed only constructs an unused `random.Random`. With `sigma > 0` it seeds noise, not positions.

`FileLocator._ask` (`interactive.py` lines 33-36) writes kind, the same description, image file name, and image size. `tests/test_interactive.py` line 28 asserts the request JSON has no `"rect"`. The crop's physical origin is not in the request. The core adds it later with `crop_to_physical`.

The colour verifier is not a controller. It does not receive rectangles either.

I did not find a code path that copies fixture rectangles or click-log coordinates into the template calls or the interactive request files.

## 4. CSV and logs that can contradict each other

`hit`, `first_hit`, `false_success`, and `verdict_mismatch` inside one harness record follow one rule, and the unit tests lock it (`tests/test_runner.py`). `claimed` is `outcome == "hit"`. When the click log was passed in, `hit` is `claimed and truth_hit`, and `false_success` is `claimed and truth_hit is False` (`runner.py` lines 31-45). Those three booleans do not contradict each other. `env_blocked` rows are forced to attempts 0, hit 0, first_hit 0, false_success 0, verified 0 (`to_csv.py` lines 35-43), which matches baseline R6.4's numeric columns.

The contradictions are `outcome` versus `hit`, the verified flag versus missing after images, the attempt count versus the attempt list, and the second log file.

### 4.1 `outcome` stays `hit` when the scored `hit` is 0

- File: `src/aimlayer/harness/runner.py` lines 31-52 and `src/aimlayer/harness/to_csv.py` lines 18-31 and 36-43.
- Severity: should-fix.
- What is wrong: the record keeps `outcome` from the aim result (the screenshot verdict) and separately sets `hit` to false when the fixture log disagrees. `to_csv` writes the boolean `hit` into the hit column and copies `outcome=hit` into notes. Core requirement R7.3 says the layer shall not turn a miss into a hit in any field. A reader of `outcome`, or of the notes, counts a hit that the hit column denies. `summary.py` rates use the boolean `hit` (`summary.py` lines 134-138), so the summary text follows the stricter flag. The CSV notes do not.
- Why: `make_record` on a result with outcome `hit`, `first_hit` true, and click-log targets `["s16_0"]` for intended id `s12_0` produces `hit` false, `first_hit` false, `false_success` true, `verdict_mismatch` true, `outcome` still `hit`. Appended CSV notes from that row:
  `controller=template; run=run1; seed=1; size=12; outcome=hit; claimed=1; verdict_mismatch=1; evidence=ev`
  with hit column `0` and false_success column `1`.
- The AND itself matches honesty rule 1 and `tests/test_runner.py` lines 27-32 and 46-50: a real click-log hit that the verifier called a miss stays `hit` false and `verdict_mismatch` true. That part is consistent. The field that overstates the result is `outcome` (and the notes copy of it).

### 4.2 `verified_by_screenshot` is 1 when the verification capture failed

- File: `src/aimlayer/harness/runner.py` line 46 and `src/aimlayer/core.py` lines 107-115. The panorama twin is `src/aimlayer/harness/panorama.py` lines 53-60.
- Severity: should-fix.
- What is wrong: the flag is true whenever the trial is not `env_blocked`, the outcome is not `capture_failed`, and `res.attempts` is non-empty. The attempt is appended before the post-click screenshots. If those screenshots raise, the outcome is `unverified`, the after paths stay empty, and the flag is still true.
- Why: an `AimResult` with outcome `unverified`, `clicks` 1, one attempt, verdict `"unknown"`, and note `verification capture failed` goes through `make_record` to `verified_by_screenshot` true, `hit` false, attempts 1. The CSV would say the row was verified by a screenshot. The after files were not saved. This does not mark the row a hit. It does contradict the note and honesty rule 9 (before and after shots kept for every attempt).

### 4.3 A failed click increments the count and records no attempt

- File: `src/aimlayer/core.py` lines 99-104 and `src/aimlayer/harness/panorama.py` lines 46-51. The harness copies the count at `src/aimlayer/harness/runner.py` line 51.
- Severity: should-fix.
- What is wrong: `budget.spend()` runs before `desktop.click`. On `DesktopError` the function returns `unverified` without appending an `Attempt`. Core R7.1 asks for the region, measured point, click point, and image paths of each attempt. The evidence line then has `clicks` 1 and `attempts` `[]`. The harness row has `attempts` 1, `verified_by_screenshot` 0, and no click point.
- Why: local `make_record` on that shape prints attempts 1, verified false, attempt list length 0. `tests/test_core.py` lines 148-152 only assert outcome and that `hit` is false.

### 4.4 Two `trials.jsonl` files record different hit stories

- File: `src/aimlayer/evidence.py` lines 32-36 and `src/aimlayer/harness/runner.py` lines 171-187.
- Severity: should-fix.
- What is wrong: `aim()` and `panorama_aim()` append `dataclasses.asdict` of `AimResult` under `testset/evidence/<run-id>/<trial>/trials.jsonl` before the harness sees the click log. That object has the verifier's `outcome` and `first_hit`, a `clicks` count, and an `attempts` list. It has no `hit`, `false_success`, `truth_hit`, or `verdict_mismatch` (`hit` is a property and is not in `asdict`). The harness then writes a second `trials.jsonl` under `testset/runs/<run-id>/` with the reconciled booleans. After finding 4.1, the evidence file can say `outcome: hit`, `first_hit: true` while the run file says `hit: false`, `false_success: true`. `__main__.py` builds `results.csv` from the in-memory harness records (`__main__.py` lines 43-46), not from the evidence file. `summary.py` skips evidence rows because they have no `method` (`summary.py` lines 15 and 41). A direct read of the evidence log, or a later tool that globs every `trials.jsonl`, does not match the CSV.
- The click-count note is also only on the harness record. `runner.py` lines 181-182 append it after `aim()` has already logged.

### 4.5 Dedup can keep a stale CSV row

- File: `src/aimlayer/harness/to_csv.py` lines 47-70.
- Severity: nit.
- What is wrong: the duplicate key is method, target id, run, seed, and controller parsed back out of notes. Outcome and hit are not part of the key. Generating the same log twice does not duplicate rows, which is what baseline R6.6 asks. A later log for the same identity with a corrected hit is dropped, and the old CSV row remains. Honesty rule 8 says corrections are new rows with a note, not silent drops.

## 5. Races and timing

The post-click settle is the specified 300 ms and it runs after the click returns (`core.py` line 105, `panorama.py` line 52, default `settle_s` 0.3). `LocalDesktop.click` sleeps 50 ms after the move and before the button (`local_desktop.py` lines 177-178), which is pointer settle, not a substitute for the verification delay. The click log is flushed per line in the fixture (`fixture_app.py` lines 146-149). Reset lines are excluded from the ground-truth slice (`runner.py` lines 104-111). I did not find a third click from `ydotool click 0xC0` (one left press and release) plus the corner moves (moves only).

### 5.1 A stale or partial response file is treated as this question's answer

- File: `src/aimlayer/harness/interactive.py` lines 37-52.
- Severity: should-fix.
- What is wrong: the request is published by rename, then the loop returns as soon as `resp-<n>.json` parses. It does not check that the response was written after the request. `FileLocator.n` starts at 0 for every process. Reusing `--run-id`, or restarting inside the same second with the default id (`__main__.py` line 21), leaves `resp-0001.json` in place. The next coarse call consumes it immediately. A timeout and an explicit `{"none": true}` both return `None` (line 52 versus lines 48-49), so the core cannot tell them apart (finding 6.2).
- A response that parses as JSON but has no `y`, or a non-numeric `x`, raises `KeyError` or `ValueError`. Only `JSONDecodeError` is retried. That exception leaves `run_layout`, skips the rest of the seed, and skips the CSV append in `__main__.py` lines 43-46. Trials already written stay in the run `trials.jsonl` only.
- Why: create `resp-0001.json` with `{"x": 1, "y": 2}` before `coarse()`. `_ask` returns `(1.0, 2.0)` without waiting. Create `{"x": 1}` and `_ask` raises `KeyError`.

### 5.2 One reset screenshot failure aborts the run

- File: `src/aimlayer/harness/runner.py` lines 113-122, compared with lines 125-135.
- Severity: should-fix.
- What is wrong: `wait_visible` swallows screenshot errors and keeps polling. `Fixture.reset` does not. `desktop.screenshot` raising inside the reset loop escapes `run_layout`. The `finally` block still stops the fixture. `__main__` does not catch the exception, so `to_csv.append_rows` never runs for trials already finished in this process. The three-capture-failure stop (`runner.py` lines 191-194) never sees this failure because it is not turned into a trial outcome.
- Why: any `DesktopError` from the "is the green gone" shot. No extra timing window required.

### 5.3 The fixture stderr pipe is never drained while it runs

- File: `src/aimlayer/harness/runner.py` lines 85-88 and 156.
- Severity: should-fix.
- What is wrong: `stderr=PIPE` and `stdout=DEVNULL`. The pipe is read only if the process has already exited and the layout file never appeared. While the fixture runs, nothing reads stderr. If GTK or GLib writes more than the pipe buffer (usually 64KB), the fixture blocks on write, the click log stops, and reset times out. The harness then treats later screenshot verdicts against a short click log (finding 4.1's disagreement path, plus the note at `runner.py` lines 181-182).
- Why: this is the usual unread-pipe stall. I did not run the fixture, so I cannot say this GTK build actually fills the buffer. The pipe is unread either way. `stdout=DEVNULL` does not have this problem.

### 5.4 Visibility is checked once per layout, then clicks proceed

- File: `src/aimlayer/harness/runner.py` lines 160-179.
- Severity: should-fix.
- What is wrong: `wait_visible` looks for any red blob once. If that is true, every later trial clicks, including after the fixture is covered or unfocused. `ydotool` is global. Baseline R5.1 says the target is confirmed visible before the first click, and R8.3 says not to click other windows. There is no second screenshot check and no test that the click point lies in the fixture.
- Why: pass the initial wait, then cover the window before the next target. The loop still calls `aim` or `panorama_aim`.

## 6. Differences from the specs

Findings 2.3, 2.5, 4.1, 4.2, and 4.3 are also spec misses (physical working space, R8.3, R7.3, R4.2 and honesty rule 9, R7.1). The ones below are not repeated in full.

### 6.1 The second click may reuse the first coordinates

- File: `src/aimlayer/core.py` lines 68-128 and `src/aimlayer/harness/panorama.py` lines 36-70.
- Severity: should-fix.
- What is wrong: both loops do take a fresh screenshot and call the locator again, which is the part of core R6.2 and honesty rule 4 that is implemented. Neither compares the new point with the previous click. The same coordinates are a counted second attempt. Honesty rule 4 says repeating the same coordinates is not a second attempt. Core R6.2 says reusing the first click's coordinates is not allowed. Harness R2.2 only requires the panorama's second guess to come from a fresh 0.5 shot, so the panorama case is a steering-rule miss more than a harness-requirement miss. The five-step case misses both.
- Why: `tests/test_core.py` lines 85-90 call `aim` with the same coarse point and the same measure point twice, force verdict `miss`, and expect `failed` after the clicks have happened. The test shows the duplicate point is accepted. A locator that returns the same pixel on the fresh crop (the target did not move; the click missed by a hair that the measurement does not change) uses up the second attempt on that pixel.

### 6.2 First-attempt `None` is `env_blocked`, including a timeout

- File: `src/aimlayer/core.py` lines 73-79 and `src/aimlayer/harness/interactive.py` lines 48-52.
- Severity: should-fix.
- What is wrong: the locator protocol uses `None` for "not visible", and the first coarse `None` becomes `env_blocked` with zero clicks. That matches core R5.4 when the target really is not on screen. `FileLocator` also returns `None` on timeout. The baseline design says timeouts yield `unknown`. Honesty rule 7 reserves `env_blocked` for a window that is not visible or cannot be focused. A timeout, a malformed-but-handled miss, or a template size miss (finding 2.3) is stored as `env_blocked`. `summary.py` lines 54-58 exclude `env_blocked` from the rate denominator, so those trials disappear instead of counting as not-hit. Measure-step `None` is `unverified` (`core.py` lines 93-96), which does stay in the denominator. The two `None`s are treated differently.
- Why: `FileLocator` with `timeout_s` already elapsed returns `None` from `coarse`. `aim` on a first `None` returns `env_blocked` (`tests/test_core.py` lines 130-134 and `tests/test_template_panorama.py` lines 110-114). The template path is the same branch when `find_blobs` returns fewer squares than the ordinal.

### 6.3 The interactive protocol never asks for a verdict

- File: `src/aimlayer/harness/interactive.py` lines 28-58 and `src/aimlayer/harness/__main__.py` line 40.
- Severity: should-fix.
- What is wrong: baseline R3.2 says the harness writes the images and waits for a point and a verdict from Kiro, Grok, or Muse. The design's request kinds are coarse, measure, and verify. `FileLocator` only sends `coarse` and `measure`, and the answer format is a point or `{"none": true}`. Every controller, including `kiro`, `grok`, and `muse`, is paired with `ColourVerifier`. Fixture hit/miss is the colour matcher, not the named controller. The controller label on the row is who was asked for points, which matches the "name the controller" rule for the point, and does not match R3.2's verdict.
- Why: read `_ask` and the `run_layout(..., T.ColourVerifier(), ...)` call. There is no `kind: verify` request anywhere in `src/`.

### 6.4 The verifier checks for a green square, not a colour change

- File: `src/aimlayer/harness/template.py` lines 109-116.
- Severity: should-fix.
- What is wrong: baseline R4.1 says the verifier decides from a target colour change on the post-click screenshot. `check` ignores `before`. It returns `hit` if any green blob of about the right size is present: anywhere in the after crop for five-step, anywhere on the 0.5 screen for panorama (`after_crop is None`, line 113). A neighbour of the same size, or a square that was already green, satisfies it. The pre-click full-resolution crop is saved on the attempt (`core.py` line 91) and is not passed into `check`, so a same-region before/after compare is not possible with the arguments the verifier receives.
- Why: `tests/test_template_panorama.py` lines 67-73 call `check(None, None, hit, target)` and expect `hit`. The `before` argument is unused. The harness click log stops this from becoming `hit: true` in the CSV when the log says the intended id was not clicked (finding 4.1). It does not stop `outcome` from staying `hit`. If the log and the stray green agree by coincidence (the click did land, and some other green square is what the verifier saw), the scored hit is still what the log says, which is the right ground truth for "did the click land" and the wrong story for "the verifier saw this target change".

### 6.5 `env_blocked` is not the item immediately after `controller`

- File: `src/aimlayer/harness/to_csv.py` lines 18-23.
- Severity: nit.
- What is wrong: baseline R6.4 says the notes contain `env_blocked:` and the reason right after the controller item. The code emits `controller=...; run=...; env_blocked: ...`. The reason text itself is present, attempts and hit are 0, and `tests/test_to_csv.py` lines 45-50 expect the `run=` item in between. The requirement's order and the test do not match.

### 6.6 Smoke runs are specified and not present

- File: `.kiro/specs/baseline-harness/requirements.md` line 46, and `.kiro/specs/baseline-harness/tasks.md` line 15. The CLI that would have to call it is `src/aimlayer/harness/__main__.py` lines 32-42, which only starts the fixture.
- Severity: nit.
- What is wrong: the spec says smoke runs open a new Calculator, Files, or Text Editor instance and close only that instance, and that dangerous targets are never clicked. There is no smoke module and `__main__.py` only runs the fixture. This is unfinished scoped work, not a wrong branch in the fixture loop. I am noting it so the category is explicit.

Things in the specs that the code does match, so they are not findings: at most two spends per aim call; hit only after a verifier `hit` on a captured after shot; capture failure before any click returns `capture_failed` and zero clicks; outside-crop measure points do not click; `results.csv` is appended by `to_csv.py` with the required header and `controller=` first; the same log appended twice does not duplicate rows; `--controller` is required; `--go` is required before any trial click; three trial `capture_failed` outcomes stop the layout; the template label is `template` when sigma is 0 and `template-sim...` otherwise (`template.py` lines 81-84).

## Questions

These are not filed as defects.

1. Layout files sit beside the request directory (`testset/runs/<run-id>/fixture-seed<seed>/layout.json` and `clicks.jsonl`, requests in `.../requests/`). The protocol does not attach them. A controller that can read the run directory can open them anyway. I did not treat that as a leak in the locator interface. Should the run directory be considered "passed to the Locator" under baseline R1.5?

2. `LocalDesktop.click` implements `logical = physical / scale + monitor_origin` (`local_desktop.py` lines 170-172). If the portal image already includes the monitor's origin in its pixel coordinates, adding `ox` and `oy` again shifts the click by the monitor position. With one monitor at the origin this is zero. I do not know whether the portal image origin is the virtual desktop origin. The steering note says v1 assumes one monitor.

3. I did not run the live fixture, so I cannot say whether 300 ms plus portal latency is always enough for the green repaint to be in the verification shot. If a first click hits and the after shot is still red, the verifier returns miss, the target then turns green, and the second coarse search only sees red squares (`template.py` lines 89-97). The hit square drops out of the ordinal list, so the second attempt can aim at a different square of that size. A crisp 12 px green square still matched after a 0.5 Lanczos resize in a local Pillow simulation (36 green pixels, side 6), so I am not claiming the verifier misses a clean square. The ordinal shift needs that miss, or a green square the tolerance rejects.

4. `Fixture.reset` (`runner.py` lines 113-122) treats "control file gone, and a 0.5 shot has no green blob" as the repaint having finished. The same Pillow check still saw a crisp 12 px green square, so I am not filing a false "already reset". A colour-managed or partially presented frame could still hide the green and let the next trial start early. I have not seen that frame.

5. Honesty rule 6 says false_success when a claimed success disagrees with the screenshot. Baseline R4.3 says false_success when the claim disagrees with fixture ground truth. The code implements R4.3 (`runner.py` line 45): the screenshot verdict is the claim, and the click log is the truth. I followed R4.3 as the fixture rule and did not file the wording difference as a defect.
