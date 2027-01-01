"""Native-only paint contract. No window, model, microphone, or renderer required."""
import unittest
from drawvoice import ui_theme as t
from drawvoice import geometry as g
from drawvoice.render import _LETTER_INK


def contrast(a, b):
    def luminance(color):
        values = [int(color[i:i + 2], 16) / 255 for i in (1, 3, 5)]
        return sum(w * (v / 12.92 if v <= .04045 else ((v + .055) / 1.055) ** 2.4)
                   for v, w in zip(values, (.2126, .7152, .0722)))
    lo, hi = sorted((luminance(a), luminance(b)))
    return (hi + .05) / (lo + .05)


class NativeTheme(unittest.TestCase):
    def test_reference_palette(self):
        self.assertEqual((t.PAPER, t.INK, t.RUST, t.SLATE, t.FOREST),
                         ("#F8F6F0", "#20241F", "#A13D2D", "#315C82", "#246047"))

    def test_chart_font_and_fallback_order(self):
        for role, expected in (("headline", "Helvetica Neue"), ("body", "Arial"), ("meta", "Menlo")):
            choices = t.FAMILIES[role]
            self.assertEqual(t.choose_font(role, set(choices)), expected)
            self.assertEqual(t.choose_font(role, {choices[1]}), choices[1])
            self.assertEqual(t.choose_font(role, set()), choices[-1])

    def test_all_semantic_colors_preserved(self):
        self.assertEqual(set(t.OUTLINES), set(g.STROKE))
        self.assertEqual(set(t.FILLS), set(g.FILL))
        self.assertEqual(len(set(t.OUTLINES.values())), len(g.STROKE))
        self.assertEqual(len(set(t.FILLS.values())), len(g.FILL))
        self.assertEqual(_LETTER_INK[g.INK], t.INK)
        for name in g.STROKE:
            self.assertEqual(_LETTER_INK[g.STROKE[name]], t.OUTLINES[name])

    def test_chrome_and_mic_state_contrast(self):
        for text in (t.CHROME_INK, t.SECONDARY, t.RUST, t.PERIOD):
            self.assertGreaterEqual(contrast(text, t.CHROME_PAPER), 4.5)
        for text, fill in ((t.CONTROL_FILL, t.PRIMARY_FILL), (t.CONTROL_FILL, t.FOREST),
                           (t.CHROME_INK, t.CONTROL_FILL), (t.RUST, t.CONTROL_FILL),
                           (t.SECONDARY, t.CONTROL_FILL), (t.FOREST, t.MIC_WASH),
                           (t.CHROME_INK, t.FIELD_WASH), (t.SECONDARY, t.FIELD_WASH)):
            self.assertGreaterEqual(contrast(text, fill), 4.5, (text, fill))
        self.assertGreaterEqual(contrast(t.CONTROL_RULE, t.CHROME_PAPER), 3)

    def test_foreground_contrast_across_node_fills(self):
        for fill in t.FILLS.values():
            for text in (t.INK, t.SLATE, *t.OUTLINES.values()):
                self.assertGreaterEqual(contrast(text, fill), 4.5, (text, fill))
