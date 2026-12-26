"""Continuous capture must stay usable across optional worker results. No devices."""
import unittest

from drawvoice.controller import Controller
from drawvoice.voice import VoiceEvent


class ContinuousHybridTests(unittest.TestCase):
    def setUp(self):
        self.now = 0.
        self.c = Controller(clock=lambda: self.now)
        self.c.begin(7)
        self.c.receive(VoiceEvent(7, "ready"))
        self.turn = 0
        self.direct("Draw a box labeled RAM")
        self.direct("Draw a box labeled CPU")

    def voice(self, text):
        self.turn += 1
        self.c.receive(VoiceEvent(7, "final", self.turn, text))
        return self.c.route(self.c.advance(), mode="preview", worker_ready=True)

    def direct(self, text):
        self.assertIsNone(self.voice(text))
        self.assertIsNotNone(self.c.staged)
        self.assertTrue(self.c.ack(self.c.staged[0]))

    def test_planner_failure_abstention_and_timeout_allow_the_next_direct_command(self):
        for index, outcome in enumerate(("error", "invalid", "abstain", "expired")):
            with self.subTest(outcome=outcome):
                rev = self.c.board.revision
                req = self.voice("Please link RAM to CPU")
                self.assertIsNotNone(req)
                if outcome == "expired":
                    self.now += 2.
                    self.assertTrue(self.c.expire_model())
                elif outcome == "error":
                    self.assertFalse(self.c.model_result(req, error="simulated timeout"))
                else:
                    raw = 'not valid json' if outcome == "invalid" else '{"v":1,"status":"abstain"}'
                    self.assertFalse(self.c.model_result(req, raw))
                self.assertEqual(self.c.session, 7)
                self.assertFalse(self.c.speech_paused)
                self.assertIsNone(self.c.proposal)
                self.assertIsNone(self.c.model_request)
                self.assertEqual(self.c.board.revision, rev)
                self.direct(f'Draw a box labeled "Cache {index}"')
                self.assertEqual(self.c.board.revision, rev + 1)

    def test_dropped_turn_fences_already_computed_suggestion_without_disarming_capture(self):
        req = self.voice("Please link RAM to CPU")
        self.assertIsNotNone(req)
        self.turn += 1
        self.c.receive(VoiceEvent(7, "turn_dropped", self.turn))
        self.assertIsNone(self.c.model_request)
        late = '{"v":1,"status":"proposal","ops":[{"op":"connect","from":"n1","to":"n2"}]}'
        self.assertFalse(self.c.model_result(req, late))
        self.assertIsNone(self.c.proposal)
        self.assertEqual(self.c.session, 7)
        self.assertFalse(self.c.board.edges)
        self.direct("Connect CPU to RAM")
        self.assertEqual(len(self.c.board.edges), 1)
        edge = next(iter(self.c.board.edges.values()))
        self.assertEqual((edge["from"], edge["to"]), ("n2", "n1"))
