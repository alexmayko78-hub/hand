# HAND for AI agents: start here

HAND lets an AI agent use desktop apps with the mouse and keyboard on GNOME Wayland, and tells
the truth about whether each action worked. You decide what to do; HAND carries it out and checks it.

## Which way to do a task (best first)
0. **Command line, if the task can be done there.** Day-to-day advice only: a file, a setting
   or a service is usually faster and safer from a shell. HAND itself does not do this.
   **In measured runs the command line is forbidden**, because they measure mouse and keyboard.
1. **A named control** (AT-SPI): `{"type": "do", "app": "...", "name": "<button>", "expect": {...}}`.
   HAND presses it and reads its state back. Never click AT-SPI coordinates; on Wayland they are
   window-relative.
2. **Focus plus a key**, for controls that only take focus (HAND does this inside `do`).
3. **Screenshot click**, when the control has no name: `zoom_click` on a point you measured on a
   screenshot. HAND zooms, numbers the candidate boxes, and clicks the box your point is in, or
   shows you a preview first.
4. **Keyboard shortcuts**, always naming the app that must receive them.

## Hard rules (enforced in code, not only asked for)
- **Look after acting.** "changed" only means the window reacted. Look at the new picture.
- **No "done" without fresh evidence.** Report with `claim`; a done claim is refused unless it
  names a zoom or click screenshot taken after your last action, with the text you read on it.
- **Two clicks per target, then stop.** A second try must be measured on a new zoom. After two
  misses on the same target (or spot) a third click is refused: report it as failed.
- **Keys go only where named.** A key or typing is refused if another window is in front.
- **Unknown is not success.** If you cannot see the result, claim `unverified`.

## How to call it
`POST /v1/gui/input {"actions": [...]}` through the gateway. Send `{"type": "guide"}` first: one page
(about 600 tokens) with the actions and their rules; `{"type": "guide", "topic": "..."}` for details.

## Tested on (only this)
One laptop (HP OMEN 16), Ubuntu 26.04.1 LTS, GNOME Shell 50.1, Wayland, one screen 2560x1440 at
scale 1.0. Input through ydotool, screenshots through xdg-desktop-portal. Not tested: other
desktops (KDE, Hyprland ...), X11, fractional scaling, several monitors, other machines.

## Where things are
`src/aimlayer/` the code (copied into the GUI helper by `scripts/patch_helper.py`); `docs/EVIDENCE.md`
the measured results; `.kiro/` the specs and rules this was built with; `base/` the owner's earlier
helper this builds on (unchanged reference copy).
