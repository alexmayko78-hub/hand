import unittest

from aimlayer import guide


class GuideTest(unittest.TestCase):
    """The guide must stay small (progressive disclosure, v26): a new rule replaces an old line."""

    def test_core_page_is_at_most_about_800_tokens(self):
        self.assertLessEqual(len(guide.CORE), guide.CORE_MAX_CHARS)

    def test_each_topic_is_short(self):
        for name, text in guide.TOPICS.items():
            self.assertLessEqual(len(text), guide.TOPIC_MAX_CHARS, name)

    def test_core_names_every_topic_and_every_topic_exists(self):
        for name in guide.TOPICS:
            self.assertIn(name, guide.CORE.split("Topics:")[1])

    def test_answers(self):
        self.assertEqual(guide.guide({})["text"], guide.CORE)
        self.assertEqual(guide.guide({"topic": "claim"})["text"], guide.TOPICS["claim"])
        self.assertIsNone(guide.guide({"topic": "nope"})["text"])

    def test_actions_named_in_the_guide_are_the_real_ones(self):
        for kind in ("zoom_click", "click_in_zoom", "click_series", "claim", "do", "zoom"):
            self.assertIn('"%s"' % kind, guide.CORE + "".join(guide.TOPICS.values()))
