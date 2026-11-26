import unittest

from aimlayer import guide


class GuideTest(unittest.TestCase):
    """The guide must stay small (progressive disclosure, v26): a new rule replaces an old line."""

    def test_core_page_is_at_most_about_800_tokens(self):
        self.assertLessEqual(len(guide.CORE), guide.CORE_MAX_CHARS)

    def test_each_topic_is_short(self):
        for name, text in guide.TOPICS.items():
            self.assertLessEqual(len(text), guide.TOPIC_MAX_CHARS, name)

    def test_topics_line_matches_the_topics_both_ways(self):
        listed = [t.strip(" .") for t in guide.CORE.split("Topics:")[1].split(",")]
        self.assertEqual(sorted(listed), sorted(guide.TOPICS))

    def test_answers(self):
        self.assertEqual(guide.guide({})["text"], guide.CORE)
        self.assertEqual(guide.guide({"topic": "claim"})["text"], guide.TOPICS["claim"])
        self.assertIsNone(guide.guide({"topic": "nope"})["text"])

    def test_every_action_type_in_the_guide_is_dispatched_by_the_helper(self):
        """The "type" values the guide shows must be in the helper's dispatch list (patch v26)."""
        import re
        from pathlib import Path
        patch = (Path(__file__).resolve().parent.parent / "scripts/patch_helper.py").read_text()
        kinds = set(re.findall(r'"(\w+)"', patch.split("V26_KINDS_NEW = ")[1].split("\n")[0]))
        kinds |= {"key", "type"}                     # handled by the helper's own key path
        shown = set(re.findall(r'"type": "(\w+)"', guide.CORE + "".join(guide.TOPICS.values())))
        self.assertTrue(shown)
        self.assertEqual(shown - kinds, set())
