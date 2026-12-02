**Verdict: NEEDS_CHANGES.**

Reviewed `8afdaa7..437b39c97653c3faaecdb178bbf3974a46cce353` for `src`, `scripts`, and `tests`, the prior review, the honesty rules, and the installed helper source. All repository line references below refer to that committed HEAD.

I changed no files and generated no desktop input. Concurrent edits appeared in `zoom.py` and `test_zoom.py` during the review; I excluded them and repeated the focused tests using the committed versions loaded entirely in memory.

1. **High — A click can disappear from both the audit and the reported attempt count.**  
   Locations: [zoom.py:621](/home/alex/Desktop/hand/src/aimlayer/zoom.py:621), [zoom.py:443](/home/alex/Desktop/hand/src/aimlayer/zoom.py:443), [helper:955](/home/alex/.local/lib/muse-gui/muse-gui-helper.py:955).

   The physical click happens before after-capture, comparison, parking, optional screenshot generation, and helper auditing. Any exception during those later operations can prevent the click record from reaching the audit. Inside `click_series`, the exception handler records an error step without preserving whether that step already clicked.

   **Reproduction:** A fake screen accepted one click and then raised during after-capture. The series returned `clicks_made=0` and an empty `_details` list. Running the ordinary click through the extracted helper dispatcher produced **one physical click and zero audit rows**. Failure in the final series `_shot` can also discard all accumulated details.

   **Suggested fix:** Persist an attempt record before injection, then append its outcome, including capture failure or uncertain injection. Reserve the attempt budget before injection and preserve completed and partially completed steps through exceptions.

2. **High — The route lock does not prevent another request from moving the pointer before injection.**  
   Locations: [zoom.py:614](/home/alex/Desktop/hand/src/aimlayer/zoom.py:614), [helper:57](/home/alex/.local/lib/muse-gui/muse-gui-helper.py:57), [helper:66](/home/alex/.local/lib/muse-gui/muse-gui-helper.py:66), [helper:1044](/home/alex/.local/lib/muse-gui/muse-gui-helper.py:1044).

   A zoom click moves onto its target and caches that coordinate in `_ZOOM_AT`. Raw movement and other input paths do not acquire the zoom lock. If another request moves the pointer during hover or capture, `_zoom_click` still finds its cached coordinate and skips repositioning. It clicks wherever the pointer actually is while reporting the measured coordinate.

   **Reproduction:** With `_ZOOM_AT=(1432,822)` and a fake actual pointer at `(999,999)`, `_zoom_click(1432,822,"left")` injected the click at `(999,999)` without moving.

   The separate sections in `zoom_click` also permit other requests to evict its newly created zoom before `_zooms[zid]` is accessed, causing `KeyError`.

   **Suggested fix:** Serialize desktop operations across all helper entry points. Keep target positioning and injection within that shared operation boundary; invalidate pointer-position caches on every movement.

3. **High — Claim freshness is not checked atomically against actions or capture.**  
   Locations: [claim.py:49](/home/alex/Desktop/hand/src/aimlayer/claim.py:49), [zoom.py:732](/home/alex/Desktop/hand/src/aimlayer/zoom.py:732), [zoom.py:749](/home/alex/Desktop/hand/src/aimlayer/zoom.py:749), [patch_helper.py:864](/home/alex/Desktop/hand/scripts/patch_helper.py:864).

   `claim` reads `last_click_at` outside the route lock, then separately retrieves evidence. An intervening action leaves the claim comparing against the old timestamp. Also, `note_act()` marks non-route actions **before** execution: another request can capture evidence while a key/type/do action is still pending, and that evidence remains acceptable after the action finishes.

   Series `_shot` runs outside the lock and timestamps the image after capture and processing. An action between image capture and timestamp assignment can make an old image appear newer.

   **Reproductions:** An evidence lookup that triggered `note_act()` accepted a time-1 image despite the last action being time 2. A fake `_shot` capture that obtained its image before an intervening action also produced evidence accepted as fresh.

   **Suggested fix:** Use action generations and an explicit action-in-progress state. Bind evidence to the generation at capture, and validate claims atomically against the completed generation.

4. **High — Acting helper endpoints bypass the new freshness hook.**  
   Locations: [patch_helper.py:860](/home/alex/Desktop/hand/scripts/patch_helper.py:860), [helper:1751](/home/alex/.local/lib/muse-gui/muse-gui-helper.py:1751), [helper:1756](/home/alex/.local/lib/muse-gui/muse-gui-helper.py:1756).

   The v27 hook covers actions inside `do_input`. Direct `windows_activate` and `launch` requests do not call `note_act()`. They can change the active window or desktop while previously obtained evidence remains fresh according to `claim`.

   **Code path:** Obtain a zoom, activate another window through the direct endpoint, then claim `done` using the old zoom. Neither the freshness timestamp nor the claim’s request-local batch flag sees the activation.

   **Suggested fix:** Put action accounting around every acting helper operation, including direct endpoints and internally generated keys.

5. **High — A confirmation is bound to a zoom, not to the preview the requester saw.**  
   Locations: [zoom.py:511](/home/alex/Desktop/hand/src/aimlayer/zoom.py:511), [zoom.py:579](/home/alex/Desktop/hand/src/aimlayer/zoom.py:579).

   Each zoom has one mutable `pending` entry. A second requester can replace it after the first requester sees a preview. The first requester’s `confirm:true` then confirms the replacement point.

   **Reproduction:** Request A previewed physical `(1300,730)`. Request B previewed `(1390,780)` on the same zoom. A’s confirmation containing only the zoom ID clicked **`(1390,780)`**.

   **Suggested fix:** Return an immutable preview ID and require that ID for confirmation. Bind it to the point, button, target, and relevant action generation. Reject replaced or stale previews.

6. **High — The `do` screenshot fallback bypasses required previews.**  
   Locations: [zoom.py:575](/home/alex/Desktop/hand/src/aimlayer/zoom.py:575), [doit.py:197](/home/alex/Desktop/hand/src/aimlayer/doit.py:197).

   `DoRoute` passes `confirmed=True` whenever its near point lies inside mark 1. That suppresses all `_why_confirm` checks, including small targets, look-alike neighbours, and second attempts. Being inside a mark is not evidence that the controller saw the required preview.

   **Reproduction:** A fake 12-pixel target received two unsuccessful `do` screenshot clicks without either preview being returned for confirmation.

   This path also lacks the ordinary per-click `click_detail` audit entry: it is represented by `do` records instead, so click-detail statistics omit these clicks.

   **Suggested fix:** Route `do` through the same preview protocol and click-audit callback as public screenshot clicks. Return a pending preview when confirmation is required.

7. **High — The advertised two-click budget is a spatial miss heuristic, and double-clicks exceed its physical-click accounting.**  
   Locations: [zoom.py:564](/home/alex/Desktop/hand/src/aimlayer/zoom.py:564), [zoom.py:828](/home/alex/Desktop/hand/src/aimlayer/zoom.py:828), [zoom.py:838](/home/alex/Desktop/hand/src/aimlayer/zoom.py:838), [helper:72](/home/alex/.local/lib/muse-gui/muse-gui-helper.py:72).

   Committed HEAD tracks misses within 15 pixels, ignoring the supplied target identity. Changing the point by more than 15 pixels permits further attempts on the same named target. Any detected reaction clears the spatial count, even though the code explicitly says reaction does not prove success.

   Separately, `button="double"` injects two physical clicks but consumes one route attempt and produces one click-detail record.

   **Reproductions:** Frozen HEAD accepted three failed clicks on the same named target at points 20 pixels apart. Two allowed double-click attempts produced **four physical clicks**.

   **Suggested fix:** Define and enforce a shared target/task budget, separate from reaction detection. Count physical injections or explicitly reconcile a documented gesture budget with the stated click rule. Preserve button and injection count in audit records.

8. **High — Key exceptions permit unintended recipients and stale claims.**  
   Locations: [patch_helper.py:828](/home/alex/Desktop/hand/scripts/patch_helper.py:828), [patch_helper.py:860](/home/alex/Desktop/hand/scripts/patch_helper.py:860), [helper:179](/home/alex/.local/lib/muse-gui/muse-gui-helper.py:179), [helper:1027](/home/alex/.local/lib/muse-gui/muse-gui-helper.py:1027).

   Marker keys bypass the target guard, mouse-only prohibition, action timestamp, and batch action flag. They are actual injected keys, not log-only markers. They can affect the focused application and then be followed by a claim using older evidence.

   **Reproduction:** The extracted helper loop, with fake injection, sent a marker key while mouse-only was enabled, never called `note_act`, and proceeded to the claim.

   Automatic Shell Escape is now blocked in mouse-only mode, which fixes that specific earlier issue. However, the Shell-state check and global key injection remain separate. If the menu disappears between them, Escape reaches another window. A fake state transition reproduced this, and the helper still returned successful closure.

   **Suggested fix:** Make markers internal audit events. Account for all injected keys and serialize helper-generated keys with other input. Treat uncertain Shell ownership conservatively; a post-key “menu closed” check cannot establish which window received Escape.

9. **Medium — A retry need not use evidence captured after the first attempt.**  
   Locations: [zoom.py:546](/home/alex/Desktop/hand/src/aimlayer/zoom.py:546), [zoom.py:569](/home/alex/Desktop/hand/src/aimlayer/zoom.py:569), [zoom.py:800](/home/alex/Desktop/hand/src/aimlayer/zoom.py:800).

   An unused zoom is accepted based on its age, without checking whether it predates the previous failed attempt. Its retry preview is drawn from that old image. The installed route also enables `resyncs=True`, permitting the identical measured point again.

   **Reproduction:** Create two zooms at time 0, miss using the first at time 1, then confirm a retry using the second at time 2. Both clicks execute although the retry image predates the miss.

   **Suggested fix:** Invalidate pre-attempt zooms for retries, or require their capture generation to follow the prior attempt. Reconcile the same-point resync exception explicitly with the mandatory re-measure rule.

10. **Medium — Evidence IDs have only 16 random bits, weakening the “already seen” guarantee.**  
    Locations: [zoom.py:339](/home/alex/Desktop/hand/src/aimlayer/zoom.py:339), [zoom.py:741](/home/alex/Desktop/hand/src/aimlayer/zoom.py:741), [patch_helper.py:852](/home/alex/Desktop/hand/scripts/patch_helper.py:852).

    The sequence portion is predictable; only four hexadecimal characters are random. The batch gate allows `zoom` followed by `claim`, because zoom is classified as non-acting. A correctly guessed new ID therefore permits a claim before the request returns its image. Four evidence guesses cover four of 65,536 suffixes.

    Restart clears the caches, so ordinary old IDs are refused. However, counters restart too, and the small suffix permits accidental old/new ID collisions.

    **Suggested fix:** Use substantially larger opaque IDs with a helper-instance nonce. Reject evidence created within the current request when claiming it, and bind evidence exposure to the intended controller/session.

11. **Medium — The watcher still assigns unknown claims to unrelated tasks.**  
    Location: [gate6.py:293](/home/alex/Desktop/hand/src/aimlayer/harness/gate6.py:293).

    Known task IDs are now respected, but an unknown claim ID silently falls back to `IDS[n]`. A typo can therefore complete the next task and advance the watcher. Mixed out-of-order named claims and marker keys also use a count rather than the next unclaimed task.

    Additionally, two repeat claims within one second use the same `-again-HHMMSS` filename and overwrite each other. A trailing marker or unknown claim in the same fetched batch can index beyond `IDS` after the final task completes.

    **Suggested fix:** Reject or separately retain unknown task IDs. Track completed IDs explicitly, select the next unclaimed marker task, use unique repeat filenames, and stop processing safely once complete.

12. **Medium — Gate 8 “restore” does not restore the saved settings.**  
    Location: [gate8.py:65](/home/alex/Desktop/hand/src/aimlayer/harness/gate8.py:65).

    Setup saves the original Calculator settings in `base.json`, but restore ignores that file and writes the test defaults: Basic mode and not maximized. It also removes `mouse_only` without restoring its original presence.

    **Code path:** An original scientific/maximized configuration is saved during setup and replaced permanently with Basic/not-maximized during restore.

    **Suggested fix:** Restore the recorded baseline, including the original mouse-only state, and check command outcomes.

13. **Low — Several test names claim guarantees their assertions do not establish.**  
    Locations: [test_claim.py:74](/home/alex/Desktop/hand/tests/test_claim.py:74), [test_zoom.py:907](/home/alex/Desktop/hand/tests/test_zoom.py:907), [test_guide.py:25](/home/alex/Desktop/hand/tests/test_guide.py:25).

    These tests would pass with the corresponding bug present:

    | Test | Missing assertion |
    |---|---|
    | `test_ids_are_not_guessable` | Checks a regex; a constant suffix such as `0000` passes. |
    | `test_a_key_after_the_evidence_makes_it_stale` | Calls `note_act()` manually; passes if actual helper key dispatch never calls it. |
    | `test_stop_sets_result_so_the_rest_of_the_batch_is_not_run` | Tests the route result; passes if the helper ignores it and executes later actions. |
    | `test_every_action_type_in_the_guide_is_dispatched_by_the_helper` | Reads a patch string; passes if live dispatch branches are absent or broken. |
    | `test_point_outside_marks_and_second_attempt_need_a_preview` | Exercises only the outside-marks case, not a second attempt. |

    **Suggested fix:** Test the helper dispatcher with fake dependencies and observable later actions. Add failure-after-injection and coordinated concurrent-request cases. Rename tests where their intentionally narrower assertions are sufficient.

14. **Low — The guide overstates enforcement and automatic recovery.**  
    Locations: [guide.py:37](/home/alex/Desktop/hand/src/aimlayer/guide.py:37), [guide.py:42](/home/alex/Desktop/hand/src/aimlayer/guide.py:42), [guide.py:60](/home/alex/Desktop/hand/src/aimlayer/guide.py:60).

    “Already seen,” “at most two clicks per target,” and “a second try is always previewed” exceed the guarantees described above. The unconditional statement that a wrong window or menu opened by `do` “is closed” also exceeds implementation: cleanup can fail, and `doit.py:215` deliberately leaves newly opened UI alone when no expectation was supplied.

    `zoom_click` also silently drops `preview:true` when constructing its internal request at `zoom.py:398`. A fake large button was clicked despite that explicit preview request; the guide’s preview topic does not explain this limitation.

    **Suggested fix:** Describe evidence registration rather than verified viewing, report cleanup as attempted with an outcome, and forward or explicitly reject preview options instead of silently ignoring them.

The earlier chip-edge fill regression and measured-point snapping regression are fixed in the inspected code. Serial `click_in_zoom` confirmation uses the displayed pending coordinate, and its locked `used` check prevents two ordinary clicks on one zoom. Series prevalidation, ordinary stop propagation, miss/refusal labels, and successful-step audit emission are improved. Shell detection now selects “Main stage.” Claim text is intentionally left for a judge to verify against saved images; I found no reason to treat that design choice itself as a defect.

Validation: the full suite ran **315 tests with 30 errors**, caused by unavailable writable temporary directories in this read-only environment. The focused committed-HEAD suite—zoom, claim, marks, accessibility, and guide—passed **150 tests**. Reproductions used fake captures, fake injection, and selected helper functions compiled without executing helper module initialization.

What I could not check: actual GNOME grab/focus behaviour, physical pointer landing, live audit persistence, running-helper module state, service restarts, and real controller image viewing. I did not contact the helper socket, run desktop actions, execute setup/restore, or review the concurrently appearing uncommitted changes as part of the requested commit range.