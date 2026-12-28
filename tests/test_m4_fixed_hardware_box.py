"""Public scratch proof for the two established plain hardware component roles."""
import json
import unittest

from drawvoice.board import Board, Rejected
from drawvoice.experiment_d import compile_reply


class FixedHardwareBoxTests(unittest.TestCase):
    def setUp(self):
        self.board = Board()

    def compose(self, request, result):
        return compile_reply(request, json.dumps({"command": result}), self.board)

    def test_plain_component_frames_preserve_source_spelling(self):
        for phrase, proposed, expected in (
            ("Please make a cpu box", "BOX CPU", "cpu"),
            ("Draw a RAM rectangle, please.", "BOX ram", "RAM"),
            ("Can you sketch a Cpu rectangular box?", "BOX CPU", "Cpu"),
            ("I'd like a rAm box.", "BOX RAM", "rAm"),
        ):
            with self.subTest(phrase=phrase):
                _, result = self.compose(phrase, proposed)
                self.assertEqual(len(result["ops"]), 1)
                self.assertEqual(result["ops"][0]["kind"], "box")
                self.assertEqual(result["ops"][0]["instances"], 1)
                self.assertEqual(result["ops"][0]["label"], expected)
        self.assertFalse(self.board.nodes)
        self.assertFalse(self.board.history)

    def test_no_truncation_unsupported_modifiers_or_different_operations(self):
        for phrase, proposed in (
            ("Draw a CPU-GPU box.", "BOX CPU"),
            ("Draw a RAM CPU box.", "BOX CPU"),
            ("Draw a blue CPU box.", "BOX CPU"),
            ("Draw a neat RAM rectangle.", "BOX RAM"),
            ("Draw a little CPU rectangle.", "BOX CPU"),
            ("Draw a RAM stack.", "STACK RAM"),
            ("Draw four CPU boxes.", "BOX CPU"),
            ("Draw a CPU box next to RAM.", "BOX CPU"),
            ("Draw a CPU box add four rectangles.", "BOX CPU"),
            ("Draw a CPU box add four rectangles.", "BOX CPU box add four rectangles"),
            ("Draw a CPU box and a RAM box.", "BOX CPU"),
            ("What should a CPU box be named?", "BOX CPU"),
            ("Draw a GPU box.", "BOX GPU"),
            ("Draw a RAM box.", "BOX CPU"),
            ("Draw a CPU box.", "STACK CPU"),
            ("Draw a CPÜ box.", "BOX CPU"),
            ("Draw a RAM box.", "BOX RΑM"),
        ):
            with self.subTest(phrase=phrase, proposed=proposed), self.assertRaises(Rejected):
                self.compose(phrase, proposed)
        self.assertFalse(self.board.nodes)
        self.assertFalse(self.board.history)

    def test_no_ownership_deictics_or_dropped_false_start_in_new_route(self):
        for phrase in (
            "Draw its own RAM box.",
            "Draw a CPU box here.",
            "Draw a RAM rectangle there.",
            "Box sh- uh- create a CPU box.",
            "Make a draw, draw a RAM box.",
            "To draw a CPU box.",
        ):
            label = "CPU" if "CPU" in phrase else "RAM"
            with self.subTest(phrase=phrase), self.assertRaises(Rejected):
                self.compose(phrase, f"BOX {label}")

    def test_previous_named_and_quoted_modes_are_unchanged(self):
        for phrase, expected in (
            ("Draw a box named GPU.", "GPU"),
            ('Draw a box named "CPU add three boxes".', "CPU add three boxes"),
            ("Draw a box labeled Event Archive.", "Event Archive"),
        ):
            with self.subTest(phrase=phrase):
                _, result = self.compose(phrase, f"BOX {expected}")
                self.assertEqual(result["ops"][0]["label"], expected)
