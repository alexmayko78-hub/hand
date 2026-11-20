---
inclusion: always
---

# Review checklist before reporting a run as done

Added 2026-11-19 after the owner found three problems in a local-app run that the reviewer (Kiro) had reported as completed: the task text was narrower than the owner's intent, a task that required searching was done without any typing, and a marker key triggered the owner's input method.

Before telling the owner a run is done or successful:
1. **Intent.** Write the task in the owner's own words next to the task text I gave the controller. If the text I wrote is narrower or looser than what the owner asked, say so first. Do not grade against my own narrowed wording.
2. **Required steps vs the audit log.** For each task list the steps the instructions require (search, type, confirm a title) and check each one in the gateway audit log. A required step with zero matching events is a deviation. Report it.
3. **Everything visible in the screenshots.** Look at every screenshot for popups, banners, menus, wrong windows, changed input method or language, and report each one, even if it looks harmless. Do not skip something because it is not what I was looking for.
4. **Side effects of my own tooling.** Before using a key, command or window setup in a new application, try it there once and look at what happens. A key that is harmless in one application can do something in another.
5. **Quality of the controller's choice.** When the task allows a choice (a group, a song version), judge whether the choice fits the intent, not only whether the chosen item exists.
6. **Say what I did not check.** The report names what could not be verified.
