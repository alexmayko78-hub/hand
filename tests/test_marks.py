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
