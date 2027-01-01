"""Destructive controls at the host boundary, including forged interpreter outputs."""
import unittest
from drawvoice.baseline import propose
from drawvoice.controller import Controller
from drawvoice.voice import VoiceEvent


class Safeguards(unittest.TestCase):
    def setUp(self):
        self.t = 100.
        self.c = Controller(clock=lambda: self.t, whole_turn=False)
        self.turn = 0
        self.run_turn("Draw a box labeled RAM then a forward arrow to a box labeled CPU")

    def run_turn(self, text, *, voice=False, answer=None, ack=True):
        if voice:
            self.turn += 1
            self.c.receive(VoiceEvent(self.c.session, "final", self.turn, text))
        else:
            self.c.submit(text)
        job = self.c.advance()
        if job:
            token, command, ctx = job
            self.c.resolved(token, answer if answer is not None else propose(command, ctx))
        if ack and self.c.staged:
            self.c.ack(self.c.staged[0])

    def test_confirm_clear_all_sources_never_from_non_matching_source(self):
        self.run_turn("clear board")
        self.assertEqual(self.c.board.revision, 1)
        self.c.begin(4)
        self.run_turn("clear board", voice=True)
        self.run_turn("confirm clear")
        self.assertEqual(self.c.board.revision, 1)
        self.run_turn("clear board")
        self.run_turn("confirm clear", ack=False)
        self.assertEqual(len(self.c.board.nodes), 2)
        self.assertTrue(self.c.ack(self.c.staged[0]))
        self.assertFalse(self.c.board.nodes)
        self.run_turn("undo")
        self.assertEqual(len(self.c.board.edges), 1)

    def test_explicit_delete_preview_frozen_target_and_undo(self):
        self.run_turn("delete RAM")
        self.assertIn("1 incident", self.c.status)
        self.assertEqual(self.c.board.revision, 1)
        self.run_turn("confirm delete")
        self.assertEqual(set(self.c.board.nodes), {"n2"})
        self.assertFalse(self.c.board.edges)
        self.run_turn("confirm delete")
        self.assertEqual(self.c.board.revision, 2)
        self.run_turn("undo")
        self.assertEqual(set(self.c.board.edges), {"e1"})

    def test_cannot_authorize_delete_via_other_command_compound_or_wrong_target(self):
        for command, target in (("color RAM blue","n1"), ("delete RAM","n2"),
                                ("delete RAM then color CPU blue","n1")):
            self.run_turn(command, answer={"revision":1, "ops":[{"op":"delete","id":target}]})
            self.run_turn("confirm delete")
            self.assertEqual(self.c.board.revision, 1)

    def test_confirmation_expires_and_other_command_disarms(self):
        self.run_turn("delete RAM")
        self.t += 30
        self.run_turn("confirm delete")
        self.assertEqual(self.c.board.revision, 1)
        self.run_turn("delete RAM")
        self.run_turn("color RAM blue")
        self.run_turn("confirm delete")
        self.assertEqual(set(self.c.board.nodes), {"n1","n2"})

    def test_late_confirmation_after_revision_change_focus_or_session_stop(self):
        self.run_turn("delete RAM")
        self.c.board.apply(propose("color CPU green",self.c.board.context()))
        self.run_turn("confirm delete")
        self.c.begin(6)
        self.run_turn("delete RAM",voice=True)
        self.c.cancel("Focus lost"); self.c.begin(6)
        self.run_turn("confirm delete",voice=True)
        self.assertEqual(self.c.board.revision, 2)

    def test_ptt_release_makes_explicit_keyboard_confirmation_possible(self):
        for finish_before_planning in (False, True):
            with self.subTest(finish_before_planning=finish_before_planning):
                self.c.begin(17)
                self.c.receive(VoiceEvent(17,"ready"))
                self.c.receive(VoiceEvent(17,"capture_stopped"))
                self.c.receive(VoiceEvent(17,"final",1,"delete RAM"))
                if finish_before_planning:
                    self.c.receive(VoiceEvent(17,"ptt_done"))
                t, cmd, ctx = self.c.advance()
                self.c.resolved(t,propose(cmd,ctx))
                if not finish_before_planning:
                    self.c.receive(VoiceEvent(17,"ptt_done"))
                self.assertIsNone(self.c.session)
                self.assertIn("confirm delete",self.c.status)
                self.run_turn("confirm delete")
                self.assertNotIn("n1",self.c.board.nodes)
                self.run_turn("undo")

    def test_ptt_unsupported_final_remains_actionable_after_capture_ends(self):
        self.c.begin(19)
        self.c.receive(VoiceEvent(19,"ready"))
        self.c.receive(VoiceEvent(19,"capture_stopped"))
        self.c.receive(VoiceEvent(19,"final",1,"an unrelated remark"))
        token, cmd, ctx = self.c.advance()
        self.c.resolved(token,propose(cmd,ctx))
        self.c.receive(VoiceEvent(19,"ptt_done"))
        self.assertEqual(self.c.phase,"review")
        self.assertIn("Try:",self.c.status)
        self.assertNotIn("resume listening",self.c.status)
        self.assertIsNone(self.c.session)
        self.run_turn("color CPU green")
        self.assertEqual(self.c.board.nodes["n2"]["color"],"green")
