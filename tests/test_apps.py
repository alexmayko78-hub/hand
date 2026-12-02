import unittest

from aimlayer.apps import desktop_names, desktop_title, running_windows

CALC = "[Desktop Entry]\nName=Calculator\nExec=gnome-calculator\n"
CHROME = ("[Desktop Entry]\nName=Google Chrome\nExec=env ACCESSIBILITY_ENABLED=1 /usr/bin/google-chrome-stable "
          "--force-renderer-accessibility %U\nStartupWMClass=google-chrome\n"
          "[Desktop Action new-window]\nName=New Window\nExec=/usr/bin/google-chrome-stable\n")
TERM = "[Desktop Entry]\nName=Terminal\nExec=ptyxis\n[Desktop Action new-window]\nName=New Window\n"

# app names as AT-SPI listed them on this machine (2026-12-02)
WINDOWS = [{"app": "gnome-shell", "title": "Main stage"}, {"app": "gjs", "title": "Desktop Icons 1"},
           {"app": "Google Chrome", "title": "Muse"}, {"app": "ptyxis", "title": "alex@..."},
           {"app": "Codex", "title": "ChatGPT"}, {"app": "code", "title": "bash.md"}]


class AppsTest(unittest.TestCase):
    def test_names_from_desktop_files(self):
        self.assertIn("gnome-calculator", desktop_names(CALC, "org.gnome.Calculator.desktop"))
        n = desktop_names(CHROME, "google-chrome.desktop")
        self.assertIn("google-chrome", n)
        self.assertNotIn("new window", n)                      # action sections are ignored

    def test_running_apps_are_found_and_others_are_not(self):
        apps = lambda text, did: [w["app"] for w in running_windows(WINDOWS, desktop_names(text, did))]
        self.assertEqual(apps(CHROME, "google-chrome.desktop"), ["Google Chrome"])
        self.assertEqual(apps(TERM, "org.gnome.Ptyxis.desktop"), ["ptyxis"])
        self.assertEqual(apps(CALC, "org.gnome.Calculator.desktop"), [])
        calc_open = WINDOWS + [{"app": "gnome-calculator", "title": "Calculator"}]
        self.assertEqual([w["app"] for w in running_windows(calc_open, desktop_names(
            CALC, "org.gnome.Calculator.desktop"))], ["gnome-calculator"])

    def test_title_is_the_entry_name_not_an_action(self):
        self.assertEqual(desktop_title(TERM), "Terminal")
        self.assertIsNone(desktop_title(""))

    def test_no_substring_matches(self):
        self.assertEqual(running_windows([{"app": "Codex"}], {"code"}), [])        # VS Code is not Codex
        self.assertEqual(running_windows([{"app": "Google Chrome"}], {"google-chrome"}),
                         [{"app": "Google Chrome"}])


if __name__ == "__main__":
    unittest.main()
