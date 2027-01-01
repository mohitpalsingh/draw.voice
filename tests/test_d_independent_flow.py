"""Experiment D contract checks with injected replies; these are not inference scores."""
import json
import unittest
from unittest.mock import patch

from drawvoice.controller import Controller
from drawvoice.voice import VoiceEvent


class DFlow(unittest.TestCase):
    phrases = ("draw a labeled box CPU", "draw a CPU labeled box",
               "create a CPU labeled box", "create box with label CPU",
               "create a box named CPU", "box sh- uh- create box with label CPU")

    def test_equivalent_final_transcripts_require_model_and_one_frame_ack(self):
        for text in self.phrases:
            with self.subTest(text=text):
                c = Controller(whole_turn=False)
                c.begin(7)
                c.receive(VoiceEvent(7, "ready"))
                c.receive(VoiceEvent(7, "partial", 1, text))
                self.assertIsNone(c.advance())
                c.receive(VoiceEvent(7, "final", 1, text))
                with patch("drawvoice.controller.classify", side_effect=AssertionError("raw input parsed")):
                    req = c.route(c.advance(), worker_ready=True)
                self.assertEqual(req.kind, "gemma_command")
                self.assertFalse(c.board.nodes)
                self.assertTrue(c.model_result(req, json.dumps({"command":"BOX CPU"})))
                self.assertFalse(c.board.nodes)
                frame = c.staged[0]
                self.assertTrue(c.ack(frame))
                self.assertFalse(c.ack(frame))
                self.assertEqual([(n["kind"], n["label"], n["instances"]) for n in c.board.nodes.values()],
                                 [("box", "CPU", 1)])
                self.assertEqual((len(c.board.edges), len(c.board.history), c.board.revision), (0,1,1))
                self.assertFalse(c.model_result(req, '{"command":"BOX CPU"}'))

    def test_stop_discards_late_reply(self):
        c = Controller(whole_turn=False)
        c.submit("draw a CPU labeled box")
        req = c.route(c.advance(),worker_ready=True)
        self.assertIsNotNone(req)
        c.cancel("Stopped")
        self.assertFalse(c.model_result(req, '{"command":"BOX CPU"}'))
        self.assertIsNone(c.staged)
        self.assertFalse(c.board.nodes)

    def test_wrong_model_reply_is_not_an_edit(self):
        for text, command in (("Draw a stack labeled CPU", "BOX CPU"),
                              ("Draw a plain box labeled CPU", "STACK CPU"),
                              ("Do not draw a box called CPU", "BOX CPU"),
                              ('Create a box named "CPU Core"', "BOX CPU"),
                              ("Draw a box labeled CPU", "BOX GPU"),
                              ("Draw a box labeled CPU or RAM", "BOX CPU")):
            with self.subTest(text=text):
                c = Controller(whole_turn=False)
                c.submit(text)
                req = c.route(c.advance(), worker_ready=True)
                self.assertIsNotNone(req)
                c.model_result(req, json.dumps({"command":command}))
                self.assertIsNone(c.staged)
                self.assertEqual((len(c.board.nodes), len(c.board.history),c.board.revision), (0,0,0))
