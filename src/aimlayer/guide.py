"""guide: HAND explains itself to a new controller (v26).

A second Muse account, told only that HAND exists, used it clumsily: the how-to lived in prompts
written for the first Muse over two weeks and in docs/15, which no controller reads. Following
the progressive-disclosure idea of Agent Skills, a controller gets one short core page on request
({"type": "guide"}), and a topic page only when it needs one ({"type": "guide", "topic": "..."}).
Sizes are capped by tests, so the page cannot grow with every new feature: a new rule must
replace an old line. Self-contained so the GUI helper can load it as is.
"""
from __future__ import annotations

CORE_MAX_CHARS = 3200     # about 800 tokens
TOPIC_MAX_CHARS = 1600

CORE = """HAND: mouse and keyboard for desktop apps (GNOME Wayland), with checks on every click.
Send actions as POST /v1/gui/input {"actions": [ ... ]}. Read this once per task; it is all you
need (no file to read). A batch stops at the first action that is not plainly done; "not_run"
and "stop_reason" say so. Look, then send the rest.

0. If the task can be done from a command line, that is usually faster (advice only; measured
   runs forbid the command line). HAND is for what needs the mouse and keyboard.
1. Look: POST /v1/gui/screenshot {"scale": 0.5} gives a 1280x720 image. Measure points on it.
   Open an app: click its Dock icon or POST /v1/gui/launch {"desktop": "org.gnome.Calculator.desktop"};
   if it is already running, launch brings its window to the front instead of a second copy.
2. Pick the way to act, best first:
   a. {"type": "do", "app": "<app>", "name": "<button name>", "expect": {...}}:
      presses a control by name and reads its state back. Topic "do".
   b. Screenshot clicks, when a control has no name or "do" falls back:
      {"type": "zoom_click", "x": .., "y": .., "shot_width": 1280, "shot_height": 720,
       "app": "<app>", "target": "<what you click>", "shot": true}
      It zooms on your point, finds numbered boxes and clicks the box your point is in.
      If it does not click, it returns the zoom ("zoom_only") or a preview ("needs_confirm"):
      go on with click_in_zoom on that zoom. Topics "zoom", "preview".
   c. Several targets visible on the same screenshot (keypad, checkboxes): one
      click_series call clicks them in order and stops at the first doubt. Topic "series".
   d. Keys: {"type": "key", "keys": "...", "app": "<app>"}; refused if another window is in
      front. Topic "keys".
3. After acting, look at the result: "shot": true on the click returns a half-size screenshot
   with a "shot_id". "changed" only means the window reacted, not that it was the right thing.
4. Report each task with claim, not in words only:
   {"type": "claim", "task": "<id>", "status": "done|failed|unverified",
    "evidence": [{"zoom": "z..", "reads": "<text exactly as shown>"}], "limitation": "..."}
   "done" is refused unless an evidence image (zoom id or shot_id) was taken after your last
   action. Send claim on its own, after you have looked at that image. Copy what the screen shows; never write what you expect. Cannot see it: unverified.
   Topic "claim".

Rules the helper enforces:
- At most two clicks per target. After a miss, zoom again (an older zoom is refused) and
  measure again; the second try is previewed first. After two misses on the same "target" (or
  the same spot) a third click is refused: stop and report it as failed. Always name the target.
  A double click counts as one try.
- Each zoom allows one click. Zooms expire after 5 minutes; only the last 4 are kept.
- A refusal is not an error to work around: read its "reason" and "detail", they say what to
  do next. Never click blind into a window you have not seen.
Topics: do, zoom, preview, series, claim, keys."""

TOPICS = {
    "do": """do: press a named control and check the result in one call.
{"type": "do", "app": "calculator", "search": "Calculator", "name": "9",
 "expect": {"role": "text", "text": "9"}}
- name (or name_contains, or a ref from an earlier answer) is the control's name as the app
  exposes it. expect describes what must show afterwards: role, name_contains, text, state,
  or {"window_title_contains": ".."}. search lets the helper bring the app to the front.
  Result keys: expect the new display text, e.g. "=" in Calculator after 125×8−37:
  {"role": "text", "text": "963"}. Without expect you get not_verified and a diff to read.
- "verified": "atspi_state" means the read-back shows the result. "verified": "none" proves
  nothing: look at a screenshot.
- "route": "fallback" with a "reason" (not_found, ambiguous, no_press_action ...): use the
  screenshot route for that control, or call do again with "near": {"x": .., "y": ..,
  "shot_width": 1280, "shot_height": 720} (a point on your screenshot). "ambiguous" lists refs
  ("e12"); when you cannot tell which is which, use a screenshot click instead.
- Many apps leave menu items and symbol keys unnamed (Calculator: menu rows, xʸ): use
  zoom_click on the screenshot for those.
- When do opens a wrong window or menu, the helper tries to close it and reports whether it
  could ("cleanup"); check the shot. With a screenshot fallback it may return a preview
  ("needs_confirm") like click_in_zoom.""",
    "zoom": """zoom: a full-resolution crop around your point with numbered candidate boxes.
{"type": "zoom", "x": .., "y": .., "shot_width": 1280, "shot_height": 720}
- Answer: "zoom" id, the image, "marks" [{n, cx, cy, w, h}] in image pixels, "your_point".
- Click with {"type": "click_in_zoom", "zoom": "z..", "mark": n, "app": "..", "target": ".."}
  or with "x", "y" measured in the zoom image when no box fits.
- Near the screen edge the crop shifts ("shifted": true): measure in the image, not by offset.
- Boxes can cover text you need to read: add "clean": true to the zoom for the same image
  without boxes. A zoom is 320x220 px; ask "w", "h" (up to 800) for a wider line.
- Boxes are candidates, not answers: check the number is on your target. Boxes nearest your
  point come first.
- A miss is a click after which nothing on screen changed, or focus went to another app.
  "counted_as_miss": false only means something changed (a menu closing counts): check that
  the right thing happened before the next step. A miss comes with an "after" image.""",
    "preview": """preview: the helper shows where it would click before clicking.
Answer "result": "needs_confirm", a "reason" and "preview_png_base64" (red cross = the point).
Reasons: small_target, point_not_in_a_mark, mark_away_from_your_point, lookalike_neighbours
(rows or buttons that look the same), second_attempt, snapped_to_mark (your point was just
outside a box and the cross was moved to its centre), asked ("preview": true).
- Cross on the target: {"type": "click_in_zoom", "zoom": "z..", "confirm": true}.
- Cross off it: send a corrected "mark" or "x", "y" for the same zoom.
- "snap": {"between_marks": [a, b]}: your point is between two boxes; pick one.""",
    "series": """series: several clicks measured on one screenshot, done in one call.
{"type": "click_series", "shot_width": 1280, "shot_height": 720, "app": "calculator",
 "steps": [{"x": .., "y": .., "target": "4"}, {"x": .., "y": .., "target": "7"}], "shot": true}
- Up to 16 steps. Each step is a full zoom_click with all its rules.
- It stops at the first step that needs a preview, misses, warns, or brings another window to
  the front. "stopped_at", "stop_reason" and that step's zoom or preview come back; later steps
  are not clicked. Finish that step with click_in_zoom, then send the rest from a new shot.
  Later actions in the same batch are not run after a stop.
- Use it only when every target is visible now and the screen stays put between clicks. Not
  for menus or dialogs whose next target appears only after a click.""",
    "claim": """claim: the end-of-task report, checked and kept.
{"type": "claim", "task": "R1", "status": "done",
 "evidence": [{"zoom": "z12", "reads": "47×38−296 = 1490"}], "limitation": "..."}
- status: done, failed, unverified. evidence: up to 4 items, each {"zoom": "<zoom id>"} or
  {"shot": "<shot_id from a click>"} plus "reads", the text on that image copied as shown.
- done is refused (no_evidence, evidence_before_last_click, evidence_not_found) unless one
  image was taken after your last action (click, key, typing, do). Zoom on the result, read
  it, claim again. A claim in the same batch as an action is refused (claim_with_actions).
- The helper does not read the text; it saves the images so a judge compares them with your
  words. A reading that changes by itself (CPU, clock): say so in limitation.""",
    "keys": """keys: keyboard input that goes only where intended.
{"type": "key", "keys": "ctrl+s", "app": "<app>"} or {"type": "type", "text": "...", "app": ".."}
- "app" (and optionally "window", a title) must name the window in front; otherwise the key is refused
  (wrong_window, key_target_missing). Bring the app to the front first (a Dock click or do).
- Some keys act differently per app (Esc leaves a Telegram chat; F-keys may open settings or
  wake the input method). Try a key once and look before relying on it.
- Some measured runs are mouse only: then keys, typing and do are refused.""",
}


def guide(req):
    topic = req.get("topic")
    if topic is None:
        return {"op": "guide", "route": "guide", "topic": None, "text": CORE, "topics": sorted(TOPICS)}
    if topic not in TOPICS:
        return {"op": "guide", "route": "guide", "topic": topic, "text": None, "topics": sorted(TOPICS),
                "detail": "no such topic; pick one of the listed topics"}
    return {"op": "guide", "route": "guide", "topic": topic, "text": TOPICS[topic]}
