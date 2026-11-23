import unittest

from aimlayer.harness.gate4 import _alarm_ok, grc_links


class Gate4Checks(unittest.TestCase):
    def test_alarm_for_tomorrow(self):
        one_off = "@aa{sv} [{'name': <'x'>, 'hour': <8>, 'minute': <45>, 'days': <@ai []>}]"
        self.assertTrue(_alarm_ok(one_off, 1)[0])
        monday = "[{'hour': <8>, 'minute': <45>, 'days': <[1]>}]"
        self.assertTrue(_alarm_ok(monday, 1)[0])
        self.assertFalse(_alarm_ok(monday, 2)[0])
        self.assertFalse(_alarm_ok("[{'hour': <8>, 'minute': <46>, 'days': <@ai []>}]", 1)[0])
        self.assertFalse(_alarm_ok("[{'hour': <20>, 'minute': <45>, 'days': <@ai []>}]", 1)[0])

    def test_grc_links(self):
        import tempfile
        from pathlib import Path
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "a.grc"
            p.write_text("connections:\n- [source_ok, '0', blocks_throttle2_0, '0']\n"
                         "- [blocks_throttle2_0, '0', qtgui_time_sink_x_0, '0']\nmetadata: {}\n")
            self.assertEqual(grc_links(p), [("source_ok", "blocks_throttle2_0"),
                                            ("blocks_throttle2_0", "qtgui_time_sink_x_0")])
