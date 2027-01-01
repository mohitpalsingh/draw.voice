"""Regression for the spoken phrase 'draw a RAM labeled box' (no model or mic)."""
from copy import deepcopy
import unittest

from drawvoice.baseline import RuleReason, classify
from drawvoice.board import Board
from drawvoice.baseline import interpret
from drawvoice.controller import Controller
from drawvoice.voice import VoiceEvent


def resolve_grammar_fixture(c):
    """Exercise the independent grammar only, not another application route."""
    job = c.advance()
    if job is not None:
        token, text, board = job
        c.resolved(token, interpret(text, board, c._answers)[0])


class LabelFirstBox(unittest.TestCase):
    def test_exact_rule_preserves_literal_case_and_only_adds_a_box(self):
        for command, name in (
            ("Draw a RAM labeled box", "RAM"),
            ("Draw a RAM-labeled box.", "RAM"),
            ("Draw an API-labelled box", "API"),
            ("Draw a producer-Gateway labelled box", "producer-Gateway"),
            ('Draw a "Read Only Memory" labeled box', "Read Only Memory"),
            ('Draw a "Do not erase" labelled box', "Do not erase"),
        ):
            with self.subTest(command=command):
                result = classify(command, Board().context())
                self.assertEqual(result.reason, RuleReason.DIRECT)
                self.assertEqual(result.document["ops"], [
                    {"op": "add", "id": "n1", "kind": "box", "label": name, "instances": 1}
                ])

    def test_ambiguous_extra_words_do_not_become_a_direct_edit(self):
        for command in (
            "Do not draw a RAM labeled box",
            "Draw a RAM labeled box if there is room",
            "Draw a RAM labeled box, actually no",
            "Draw a RAM labeled box near CPU",
            "Draw a RAM labeled box above CPU",
            "Draw a RAM next to CPU labeled box",
            "Draw a Read Only Memory labeled box",
            "Draw a RAM labeled circle",
            "Draw a RAM labeled boxes",
            "Draw a clear labeled box",
            "Draw a RAM labeled box then delete everything",
            "Draw a RAM labeled box; rotate it",
        ):
            with self.subTest(command=command):
                c = Controller(whole_turn=False)
                before = deepcopy(c.board.snapshot())
                c.submit(command)
                self.assertIsNone(resolve_grammar_fixture(c))
                self.assertIsNone(c.staged)
                self.assertEqual(c.board.snapshot(), before)

    def test_continuous_final_reaches_rules_and_acknowledges_once(self):
        c = Controller(whole_turn=False)
        c.begin(41)
        c.receive(VoiceEvent(41, "ready"))
        c.receive(VoiceEvent(41, "final", 1, "I'm not sure what I want"))
        self.assertIsNone(resolve_grammar_fixture(c))
        self.assertIsNone(c.staged)
        c.receive(VoiceEvent(41, "partial", 2, "Draw a RAM"))
        self.assertIsNone(c.advance())
        command = VoiceEvent(41, "final", 2, "Draw a RAM labeled box")
        c.receive(command)
        self.assertIsNone(resolve_grammar_fixture(c))
        token = c.staged[0]
        self.assertFalse(c.board.nodes)
        self.assertTrue(c.ack(token))
        c.receive(command)
        self.assertIsNone(c.advance())
        self.assertFalse(c.ack(token))
        self.assertEqual(c.session, 41)
        self.assertEqual(c.board.revision, 1)
        self.assertEqual(c.board.nodes["n1"]["label"], "RAM")
