import io
import unittest

from PIL import Image, ImageDraw

from aimlayer.marks import draw_marks, find_marks


def png(draw):
    im = Image.new("RGB", (320, 220), (40, 40, 48))
    draw(ImageDraw.Draw(im))
    buf = io.BytesIO()
    im.save(buf, "PNG")
    return buf.getvalue()


class MarksTest(unittest.TestCase):
    def test_small_targets_get_centred_marks_nearest_first(self):
        def draw(d):
            d.rectangle((150, 100, 165, 115), fill=(200, 40, 40))     # 16 px
            d.rectangle((20, 20, 31, 31), fill=(200, 40, 40))         # 12 px
        m = find_marks(png(draw))
        self.assertEqual([(x["cx"], x["cy"]) for x in m[:2]], [(158, 108), (26, 26)])
        m = find_marks(png(draw), aim=(30, 30))
        self.assertEqual((m[0]["cx"], m[0]["cy"]), (26, 26))

    def test_flat_image_and_big_panels_give_no_marks(self):
        self.assertEqual(find_marks(png(lambda d: None)), [])
        self.assertEqual(find_marks(png(lambda d: d.rectangle((0, 0, 319, 219), outline=(200, 200, 200)))), [])
        self.assertEqual(find_marks(png(lambda d: d.rectangle((10, 10, 300, 200), fill=(90, 90, 90)))), [])

    def test_draw_keeps_size(self):
        p = png(lambda d: d.rectangle((150, 100, 165, 115), fill=(200, 40, 40)))
        out = draw_marks(p, find_marks(p))
        self.assertEqual(Image.open(io.BytesIO(out)).size, (320, 220))


if __name__ == "__main__":
    unittest.main()


class TestLines(unittest.TestCase):
    def test_border_line_does_not_swallow_buttons(self):
        """Calculator keypad, 2026-11-22: a window border touching the buttons merged them all."""
        import io
        from PIL import Image, ImageDraw
        from aimlayer.marks import find_marks
        im = Image.new("RGB", (320, 220), (40, 40, 40))
        d = ImageDraw.Draw(im)
        d.line((0, 29, 319, 29), fill=(200, 200, 200))           # window top border
        d.line((49, 0, 49, 219), fill=(200, 200, 200))           # window side border
        for x in (61, 129, 197):
            d.rectangle((x, 31, x + 63, 74), fill=(110, 110, 110))   # buttons touching the border
        buf = io.BytesIO()
        im.save(buf, "PNG")
        m = find_marks(buf.getvalue(), aim=(161, 52))
        self.assertEqual((m[0]["cx"], m[0]["w"]), (161, 64))


def _png(im):
    buf = io.BytesIO()
    im.save(buf, "PNG")
    return buf.getvalue()


class TestRealAppShapes(unittest.TestCase):
    """Shapes from the real-app probe of 2026-11-23 (VLC, GNU Radio Companion, GTK file chooser)."""

    def test_joined_toolbar_buttons_get_one_mark_each(self):
        # VLC: three 24 px buttons sharing borders inside one group frame -> was one mark
        im = Image.new("RGB", (320, 220), (240, 240, 240))
        d = ImageDraw.Draw(im)
        d.rectangle((94, 186, 173, 213), outline=(150, 150, 150))
        for i, x in enumerate((96, 122, 148)):
            d.rectangle((x, 188, x + 23, 211), outline=(180, 180, 180))
            d.rectangle((x + 6, 194, x + 17, 205), fill=(60, 60, 60))
        m = find_marks(_png(im), aim=(160, 200))
        self.assertLessEqual(abs(m[0]["cx"] - 159) + abs(m[0]["cy"] - 199), 2)
        self.assertEqual(len(m), 3)
        for got, want in zip(sorted(x["cx"] for x in m), (107, 133, 159)):
            self.assertLessEqual(abs(got - want), 1)


    def test_dialog_frame_does_not_swallow_its_close_button(self):
        im = Image.new("RGB", (320, 220), (0, 0, 0))
        d = ImageDraw.Draw(im)
        d.rectangle((0, 96, 178, 219), outline=(200, 200, 200), fill=(230, 230, 230))
        d.line((155, 105, 165, 115), fill=(20, 20, 20), width=2)
        d.line((155, 115, 165, 105), fill=(20, 20, 20), width=2)
        m = find_marks(_png(im), aim=(160, 110))
        self.assertLess(abs(m[0]["cx"] - 160) + abs(m[0]["cy"] - 110), 4)
        self.assertLess(m[0]["w"], 20)

    def test_broken_border_line_does_not_chain_list_rows(self):
        # guard only: this synthetic picture does not reproduce the real GRC failure on the old code
        im = Image.new("RGB", (320, 220), (50, 50, 50))
        d = ImageDraw.Draw(im)
        for r in range(6):
            y = 30 + 24 * r
            d.rectangle((150, y, 211, y + 9), fill=(220, 220, 220))  # label clipped by the pane edge
            d.line((213, y + 12, 213, y + 21), fill=(200, 200, 200))  # edge visible only between labels
        m = find_marks(_png(im), aim=(180, 30 + 24 * 2 + 5))
        self.assertLessEqual(m[0]["h"], 14)
        self.assertLessEqual(abs(m[0]["cy"] - (30 + 24 * 2 + 5)), 2)

    def test_letters_of_a_word_become_one_mark(self):
        im = Image.new("RGB", (320, 220), (40, 40, 40))
        d = ImageDraw.Draw(im)
        for x in (140, 148, 156, 164):                                # letters 3 px apart
            d.rectangle((x, 105, x + 4, 114), fill=(230, 230, 230))
        m = find_marks(_png(im), aim=(160, 110))
        self.assertEqual(len([x for x in m if 100 < x["cy"] < 120]), 1)
        self.assertGreaterEqual(m[0]["w"], 28)


class TestDots(unittest.TestCase):
    """Papers' "⋮" menu button (2026-11-23): three 2 px dots, each dropped as a speck."""

    def _img(self, dots):
        im = Image.new("RGB", (320, 220), (48, 48, 48))
        d = ImageDraw.Draw(im)
        for x, y in dots:
            d.rectangle((x, y, x + 1, y + 1), fill=(230, 230, 230))
        return _png(im)

    def test_vertical_ellipsis_gets_one_mark(self):
        m = find_marks(self._img([(159, 105), (159, 109), (159, 113)]), aim=(160, 110))
        self.assertTrue(m)
        self.assertLessEqual(abs(m[0]["cx"] - 160) + abs(m[0]["cy"] - 110), 2)

    def test_horizontal_ellipsis_gets_one_mark(self):
        m = find_marks(self._img([(150, 110), (155, 110), (160, 110)]), aim=(156, 111))
        self.assertTrue(m)
        self.assertLessEqual(abs(m[0]["cx"] - 156) + abs(m[0]["cy"] - 111), 2)

    def test_two_dots_or_scattered_dots_stay_unmarked(self):
        self.assertEqual(find_marks(self._img([(159, 105), (159, 109)])), [])          # a colon
        self.assertEqual(find_marks(self._img([(100, 100), (140, 60), (200, 150)])), [])


class TestMenuRows(unittest.TestCase):
    """Papers' context menu (2026-11-24): one box per menu line, and the line under the aim first."""

    def test_menu_line_is_one_box_and_the_aimed_line_is_mark_one(self):
        im = Image.new("RGB", (320, 220), (50, 50, 50))
        d = ImageDraw.Draw(im)
        for x0, x1 in ((80, 152), (158, 240)):                     # "Annotation" "Properties…"
            d.rectangle((x0, 103, x1, 114), fill=(220, 220, 220))
        for x0, x1 in ((80, 131), (137, 209)):                     # "Remove" "Annotation"
            d.rectangle((x0, 135, x1, 145), fill=(220, 220, 220))
        m = find_marks(_png(im), aim=(160, 110))
        self.assertLessEqual(abs(m[0]["x"] - 80) + abs(m[0]["y"] - 103), 2)
        self.assertGreater(m[0]["w"], 150)
        self.assertGreater(m[1]["w"], 120)

    def test_square_icons_next_to_each_other_stay_apart(self):
        im = Image.new("RGB", (320, 220), (50, 50, 50))
        d = ImageDraw.Draw(im)
        for x in (100, 122, 144):                                  # 16 px icons, 6 px apart
            d.rectangle((x, 100, x + 15, 115), fill=(220, 220, 220))
        self.assertEqual(len(find_marks(_png(im))), 3)
