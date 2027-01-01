"""Evaluate the same frozen ten-turn script through the real controller, no device.

These checks inject synthetic final transcripts or typed input and acknowledge a
controllable frame. They do not measure microphone accuracy or GPU presentation.
"""
import copy
import unittest

from drawvoice.baseline import propose
from drawvoice.board import Rejected
from drawvoice.controller import Controller
from drawvoice.voice import VoiceEvent
from test_m1_transcripts import CASES, check_edits


def pump(c, tc, *, fail_frame=False):
    request = c.advance()
    if request:
        token, original, ctx = request
        try:
            decision = propose(original, ctx)
        except Rejected as exc:
            c.resolved(token, error=str(exc))
        else:
            c.resolved(token, decision)
    if c.staged is not None:
        token = c.staged[0]
        tc.assertEqual(c.ack(token, error="synthetic frame failure" if fail_frame else None), not fail_frame)
        tc.assertFalse(c.ack(token), "a frame acknowledgement must not publish twice")
    return request


class TranscriptDelivery(unittest.TestCase):
    def exercise(self, voice):
        c = Controller(whole_turn=False)
        if voice:
            c.begin(7)
            c.receive(VoiceEvent(7, "ready"))
        snapshots = []
        for idx, (cmd, edits) in enumerate(CASES["ten_turn"], 1):
            before = c.board.snapshot()
            hist = copy.deepcopy(c.board.history)
            with self.subTest(adapter="final" if voice else "typed", turn=idx):
                if voice:
                    c.receive(VoiceEvent(7, "partial", idx, cmd[:15]))
                    self.assertIsNone(pump(c, self))
                    self.assertEqual((c.board.snapshot(), c.board.history), (before, hist))
                    c.receive(VoiceEvent(7, "final", idx, cmd))
                    c.receive(VoiceEvent(7, "final", idx, cmd))
                else:
                    c.submit(cmd)
                request = pump(c, self)
                self.assertIsNone(pump(c, self))
                if edits[0][0] == "clarify":
                    self.assertIn("ram", c.status.casefold())
                    self.assertEqual((c.board.snapshot(), c.board.history), (before, hist))
                elif edits[0][0] == "undo":
                    self.assertEqual(c.board.nodes, snapshots[6]["nodes"]); self.assertEqual(c.board.edges, snapshots[6]["edges"])
                    self.assertEqual(c.board.revision, before["revision"] + 1); self.assertIsNone(request)
                else:
                    self.assertEqual(request[1], cmd)
                    check_edits(self, before, c.board.snapshot(), edits)
                    self.assertEqual(len(c.board.history), len(hist) + 1)
                if voice:
                    self.assertEqual(c.session, 7, "the user enabled the mic only once")
            snapshots.append(c.board.snapshot())
        self.assertEqual([s["revision"] for s in snapshots], [1,2,3,4,5,6,7,8,8,9])

    def test_full_typed_session(self):
        self.exercise(False)

    def test_full_injected_session_with_duplicate_finals(self):
        self.exercise(True)

    def test_failed_first_frame_cannot_be_targeted_by_next_turn(self):
        c = Controller(whole_turn=False)
        c.submit("Draw a box labeled Database.")
        c.submit("Rename Database to Ghost.")
        pump(c, self, fail_frame=True)
        self.assertEqual(c.board.revision, 0)
        self.assertFalse(c.board.nodes)
        self.assertIn("repeat", c.status.casefold())
        self.assertIsNone(pump(c, self))
        c.submit("Rename Database to Ghost.")
        pump(c, self)
        self.assertFalse(c.board.nodes); self.assertFalse(c.board.history)

    def test_cancel_discards_staged_frame_and_expired_session(self):
        c = Controller(whole_turn=False)
        c.begin(5); c.receive(VoiceEvent(5, "ready"))
        c.receive(VoiceEvent(5, "final", 1, "Draw a box labeled Store."))
        token, cmd, ctx = c.advance()
        c.resolved(token, propose(cmd, ctx))
        self.assertTrue(c.staged)
        c.cancel(); c.begin(6); c.receive(VoiceEvent(6, "ready"))
        c.receive(VoiceEvent(5, "final", 2, "Draw a box labeled Late."))
        self.assertFalse(c.ack(token))
        self.assertIsNone(pump(c, self))
        self.assertEqual(c.board.revision, 0)
        c.receive(VoiceEvent(6, "final", 1, "Draw a box labeled Queue.")); pump(c, self)
        self.assertEqual([row["label"] for row in c.board.nodes.values()], ["Queue"])


if __name__ == "__main__":
    unittest.main()
