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


class TestFills(unittest.TestCase):
    """Button fills found by colour (Gate 7, 2026-11-25: Calculator and Tecla keys had no marks)."""

    def _keypad(self):
        im = Image.new("RGB", (320, 220), (36, 36, 36))
        d = ImageDraw.Draw(im)
        for row, y in enumerate((20, 70, 120)):
            for col, x in enumerate((20, 90, 160, 230)):
                d.rounded_rectangle((x, y, x + 62, y + 42), radius=5, fill=(58, 58, 58))
                d.text((x + 28, y + 15), "7", fill=(230, 230, 230))
        return im

    def test_soft_keys_get_one_mark_each_at_the_key_centre(self):
        m = find_marks(_png(self._keypad()), aim=(121, 91))
        self.assertEqual((m[0]["x"], m[0]["y"], m[0]["w"], m[0]["h"]), (90, 70, 63, 43))
        self.assertEqual(sum(1 for x in m if (x["w"], x["h"]) == (63, 43)), 12)

    def test_joined_title_bar_buttons_are_split(self):
        im = Image.new("RGB", (320, 220), (30, 30, 30))
        d = ImageDraw.Draw(im)
        for x in (200, 234, 268):
            d.ellipse((x, 40, x + 23, 63), fill=(64, 64, 64))
        d.line((206, 52, 217, 52), fill=(230, 230, 230), width=2)
        d.rectangle((240, 46, 251, 57), outline=(230, 230, 230), width=2)
        d.line((274, 46, 285, 57), fill=(230, 230, 230), width=2)
        d.line((274, 57, 285, 46), fill=(230, 230, 230), width=2)
        d.rectangle((195, 36, 296, 67), outline=(120, 120, 120))   # a frame around all three
        m = find_marks(_png(im), aim=(212, 52))
        boxes = sorted((x["cx"], x["cy"]) for x in m if (x["w"], x["h"]) == (24, 24))
        self.assertEqual(boxes, [(212, 52), (246, 52), (280, 52)])
        self.assertFalse(any(x["w"] > 60 for x in m))

    def test_tile_with_several_labels_is_left_alone(self):
        im = Image.new("RGB", (320, 220), (36, 36, 36))
        d = ImageDraw.Draw(im)
        d.rounded_rectangle((40, 60, 150, 100), radius=8, fill=(70, 70, 70))
        d.rectangle((50, 72, 63, 85), fill=(230, 230, 230))           # icon
        d.text((75, 73), "Night", fill=(230, 230, 230))               # label
        d.text((130, 73), ">", fill=(230, 230, 230))                  # arrow
        m = find_marks(_png(im))
        self.assertFalse(any((x["w"], x["h"]) == (111, 41) for x in m))
        self.assertGreaterEqual(len(m), 2)

    def test_flat_patch_of_a_gradient_is_not_a_button(self):
        im = Image.new("RGB", (320, 220))
        px = im.load()
        for y in range(220):
            for x in range(320):
                px[x, y] = (120 + x // 40, 40 + y // 40, 80)          # steps of 1 level
        self.assertEqual(find_marks(_png(im)), [])


class TestBars(unittest.TestCase):
    def test_three_stacked_hairlines_are_one_menu_button(self):
        """Calculator's "☰" (three 10x1 bars, 4 px apart) had no mark (2026-11-25)."""
        im = Image.new("RGB", (320, 220), (36, 36, 36))
        d = ImageDraw.Draw(im)
        for y in (100, 104, 108):
            d.line((150, y, 159, y), fill=(230, 230, 230))
        m = find_marks(_png(im))
        self.assertEqual(len(m), 1)
        self.assertTrue(m[0]["x"] <= 150 and m[0]["x"] + m[0]["w"] >= 160)
        self.assertTrue(m[0]["y"] <= 100 and m[0]["y"] + m[0]["h"] >= 109)


class TestFillKeepsSmallControls(unittest.TestCase):
    def test_close_x_at_the_end_of_a_chip_keeps_its_own_mark(self):
        """Review 2026-11-26: a fill replaced the only mark inside it, so a click aimed at a chip's
        small "x" went to the chip centre, 40 px away, with no preview."""
        im = Image.new("RGB", (320, 220), (36, 36, 36))
        d = ImageDraw.Draw(im)
        d.rectangle((100, 90, 209, 129), fill=(46, 46, 46))
        d.line((193, 104, 202, 114), fill=(230, 230, 230), width=2)
        d.line((193, 114, 202, 104), fill=(230, 230, 230), width=2)
        m = find_marks(_png(im), aim=(197, 109))
        self.assertLess(m[0]["w"], 20)
        self.assertTrue(abs(m[0]["cx"] - 197) <= 2 and abs(m[0]["cy"] - 109) <= 2)
