"""Independent typed and ASR-final behavior with injected model results only."""
import unittest

from drawvoice.controller import Controller
from drawvoice.voice import VoiceEvent


class DInputChannels(unittest.TestCase):
    def test_same_label_and_single_mutation_in_both_channels(self):
        phrase = 'Would you draw a box called "TLS Session Manager"?'
        for channel in ("typed", "final"):
            with self.subTest(channel=channel):
                c = Controller(whole_turn=False)
                if channel == "typed":
                    c.submit(phrase)
                else:
                    c.begin(51)
                    c.receive(VoiceEvent(51, "ready"))
                    c.receive(VoiceEvent(51, "partial", 1, phrase))
                    self.assertIsNone(c.advance())
                    c.receive(VoiceEvent(51, "final", 1, phrase))
                    c.receive(VoiceEvent(51, "final", 1, phrase))
                req = c.route(c.advance(), worker_ready=True)
                self.assertEqual(req.transcript, phrase)
                self.assertTrue(c.model_result(req, '{"command":"BOX TLS Session Manager"}'))
                self.assertFalse(c.board.nodes)
                self.assertTrue(c.ack(c.staged[0]))
                self.assertEqual([n["label"] for n in c.board.nodes.values()], ["TLS Session Manager"])
                self.assertFalse(c.board.edges)
                self.assertEqual(len(c.board.history), 1)
                self.assertIsNone(c.advance())

    def test_none_continues_listening_and_does_not_reach_the_board(self):
        c = Controller(whole_turn=False)
        c.begin(51)
        c.receive(VoiceEvent(51, "ready"))
        c.receive(VoiceEvent(51, "final", 1, "Maybe we could sketch this later"))
        req = c.route(c.advance(), worker_ready=True)
        self.assertIsNotNone(req)
        c.model_result(req, '{"command":"NONE"}')
        self.assertIsNone(c.staged)
        self.assertFalse(c.board.nodes)
        self.assertEqual(c.session, 51)
        c.receive(VoiceEvent(51, "final", 2, "Put a box named Metric Stream"))
        req = c.route(c.advance(), worker_ready=True)
        self.assertIsNotNone(req)
        self.assertTrue(c.model_result(req, '{"command":"BOX Metric Stream"}'))
        self.assertTrue(c.ack(c.staged[0]))
        self.assertEqual(c.board.revision, 1)

    def test_deictic_here_does_not_become_part_of_the_label(self):
        c = Controller(whole_turn=False)
        c.submit("Put a box named Metric Stream here")
        req = c.route(c.advance(), worker_ready=True)
        self.assertTrue(c.model_result(req, '{"command":"BOX Metric Stream"}'))
        self.assertTrue(c.ack(c.staged[0]))
        self.assertEqual([n["label"] for n in c.board.nodes.values()], ["Metric Stream"])
