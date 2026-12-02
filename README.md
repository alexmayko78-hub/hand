# HAND

**Give AI a hand** — a reliable hand for AI agents on GNOME Wayland desktops.

> **AI agents:** read [AGENTS.md](AGENTS.md) first (which way to act, the hard rules, what was tested).
> Measured results: [docs/EVIDENCE.md](docs/EVIDENCE.md).

## What it does

AI writes code well. But some computer jobs still need a mouse: click a button, change a setting.

On new Linux desktops (Wayland), AI is bad at this. It only sees screenshots. It often misses small buttons. And it may say "done" when nothing happened.

This tool fixes that:

- Clicks hit the right button, even small ones
- After each click, it checks the result
- Wrong click? It cleans up its own mess
- Can't do it? It says so. No fake "done"

## How it works

It tries the safest way first:

1. Use the app's own controls, then read the result
2. If not: put the focus on the button, press the key
3. If not: zoom into a screenshot, pick a numbered box, click its centre
4. Or use a keyboard shortcut for that app

## Tested on

One laptop: HP OMEN, Ubuntu Linux, screen 2560×1440. Only this one machine, so far.

## Made with Kiro

Built with Kiro. Its plans and rules are in the `.kiro/` folder. Old code from the owner is in `base/`. New code is in `src/`.

## License

MIT. See the `LICENSE` file.
