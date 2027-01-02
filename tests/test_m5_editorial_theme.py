"""Native-only paint and design-token contract. No window, model, microphone, or renderer required."""
import unittest
from drawvoice import geometry as g
from drawvoice import ui_theme as t
from drawvoice.render import _LETTER_INK


def contrast(a, b):
    return t.contrast_ratio(a, b)


class NativeTheme(unittest.TestCase):
    def test_reference_palette(self):
        # Core diagram palette stays invariant across frontend rearchitecture.
        self.assertEqual((t.PAPER, t.INK, t.RUST, t.SLATE, t.FOREST),
                         ("#F8F6F0", "#20241F", "#A13D2D", "#315C82", "#246047"))

    def test_editorial_font_and_fallback_order(self):
        # Claude-like editorial serif + humanist sans + technical mono on macOS Pango.
        for role, expected in (("headline", "Charter"), ("body", "Avenir Next"), ("meta", "Menlo")):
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

    def test_chrome_surfaces_and_variants_meet_wcag_contrast(self):
        # Text on primary chrome surfaces >= 4.5:1 (WCAG 2.1 AA)
        for text in (t.CHROME_INK, t.SECONDARY, t.MUTED, t.RUST, t.PERIOD, t.FOREST, t.SLATE):
            self.assertGreaterEqual(contrast(text, t.CHROME_PAPER), 4.5, (text, t.CHROME_PAPER))
        for text, fill in (
            (t.CONTROL_FILL, t.PRIMARY_FILL),
            (t.CONTROL_FILL, t.PRIMARY_HOVER),
            (t.CONTROL_FILL, t.PRIMARY_PRESSED),
            (t.CONTROL_FILL, t.APPROVE_FILL),
            (t.CONTROL_FILL, t.APPROVE_HOVER),
            (t.CONTROL_FILL, t.APPROVE_PRESSED),
            (t.CHROME_INK, t.CONTROL_FILL),
            (t.CHROME_INK, t.CONTROL_HOVER),
            (t.CHROME_INK, t.CONTROL_PRESSED),
            (t.RUST, t.CONTROL_FILL),
            (t.RUST, t.DANGER_WASH),
            (t.RUST, t.DANGER_HOVER),
            (t.SECONDARY, t.CONTROL_FILL),
            (t.SECONDARY, t.CONTROL_HOVER),
            (t.FOREST, t.MIC_WASH),
            (t.FOREST, t.MIC_HOVER),
            (t.FOREST, t.MIC_PRESSED),
            (t.CHROME_INK, t.FIELD_FILL),
            (t.SECONDARY, t.FIELD_FILL),
            (t.CHROME_INK, t.FIELD_WASH),
            (t.SECONDARY, t.FIELD_WASH),
            (t.CHROME_INK, t.PROPOSAL_WASH),
            (t.FOREST, t.PROPOSAL_WASH),
            (t.CHROME_INK, t.SURFACE_SUBTLE),
            (t.SECONDARY, t.SURFACE_SUBTLE),
            (t.CHROME_INK, t.SURFACE_CARD),
            (t.RUST, t.SURFACE_CARD),
        ):
            self.assertGreaterEqual(contrast(text, fill), 4.5, (text, fill))

        # Every variant x interactive state meets WCAG text contrast >= 4.5:1.
        for variant, states in t.BUTTON_VARIANTS.items():
            for state_name, style in states.items():
                self.assertGreaterEqual(
                    contrast(style.ink, style.fill),
                    4.5,
                    (variant, state_name, style.ink, style.fill),
                )

        # Non-text UI boundaries and focus ring >= 3.0:1 (WCAG 1.4.11).
        for border, backdrop in (
            (t.CONTROL_RULE, t.CHROME_PAPER),
            (t.CONTROL_RULE, t.CONTROL_FILL),
            (t.CONTROL_RULE, t.SURFACE_SUBTLE),
            (t.CONTROL_RULE_HOVER, t.CHROME_PAPER),
            (t.FOCUS_RING, t.CHROME_PAPER),
            (t.FOCUS_RING, t.CONTROL_FILL),
        ):
            self.assertGreaterEqual(contrast(border, backdrop), 3.0, (border, backdrop))

    def test_foreground_contrast_across_node_fills(self):
        for fill in t.FILLS.values():
            for text in (t.INK, t.SLATE, *t.OUTLINES.values()):
                self.assertGreaterEqual(contrast(text, fill), 4.5, (text, fill))
