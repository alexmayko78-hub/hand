# F3: target notes for the 20 real-app targets

EXECUTABLE: true

Planner and acceptor: Kiro. Implementer: Grok (side task, text only).

## Why
`testset/targets.csv` lists 20 small controls in real GNOME apps. For the smoke tests and for human reviewers we need a short note per target: what the window looks like once opened and where the control is. This is reference text. It is not a measurement and must not claim any click result.

## Allowed file (create only this)
- `testset/target-notes.md`

## Content rules
- One section per target, in the same order as targets.csv, headed `## T01 Files - window close X (top-right)` using the csv fields.
- Each section has: **Window**: how the app window looks right after a new instance opens on GNOME 50 / Ubuntu (headerbar layout, which side the window buttons are on); **Control**: where the control is inside the window (for example "top-right corner of the headerbar, rightmost of three window buttons"), its approximate size from the csv, and what it looks like (icon shape); **Visible change after a successful click**: what a screenshot would show; **Safety**: one of `safe on a fresh instance`, `skip in automated runs (reason)`.
- Mark as `skip in automated runs` any target that touches real user state: real Chrome tabs and bookmarks (T04, T11, T12, T17, T05), the Wi-Fi toggle (T10), and apps that may hold user data (Software T15, Calendar T16). Safe candidates are Calculator, Files, Text Editor opened as new instances. Terminal (T06) and Settings (T03, T18) are `safe on a fresh instance` only if the click closes or minimises that new window.
- If you are not sure what an app looks like on this version, say "unverified, check on the machine" instead of guessing. Do not invent pixel coordinates.
- End the file with a table: target_id, app, safety class, in one line each.
- English only. Do not edit targets.csv.

## Acceptance criteria (Kiro checks)
1. The file has exactly 20 target sections in csv order, each with all four labelled parts.
2. Safety classes follow the content rules above (Kiro checks the listed ids).
3. No pixel coordinates, no click success claims.
4. No other file is changed.
