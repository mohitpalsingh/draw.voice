"""Persistent candidate identity, no eager board mutation, and two-interaction repairs."""
import unittest
from drawvoice.baseline import propose
from drawvoice.controller import Controller
from drawvoice.voice import VoiceEvent


class Corrections(unittest.TestCase):
    def setUp(self):
        self.c = Controller(whole_turn=False)
        self.n = 0
        for line in ("draw a box labeled RAM", "draw a box labeled CPU", "draw a box labeled RAM"):
            self.turn(line)
        self.applied = self.c.board.revision

    def turn(self, command, *, speech=False, ack=True, planner=propose):
        if speech:
            self.n += 1
            self.c.receive(VoiceEvent(self.c.session, "final", self.n, command))
        else:
            self.c.submit(command)
        job = self.c.advance()
        if job:
            t,c,ctx = job
            self.c.resolved(t,planner(c,ctx))
        if self.c.staged and ack:
            self.assertTrue(self.c.ack(self.c.staged[0]))

    def test_number_and_click_apply_original_command_once_after_frame(self):
        self.turn("connect RAM to CPU")
        self.assertEqual(self.c.choice_ids, ("n1","n3"))
        self.turn("option two", ack=False)
        self.assertFalse(self.c.board.edges)
        t = self.c.staged[0]
        self.assertTrue(self.c.ack(t))
        self.assertFalse(self.c.ack(t))
        self.assertEqual(self.c.board.edges["e1"]["from"],"n3")
        self.turn("color RAM green")
        self.assertTrue(self.c.select("n1"))
        self.c.ack(self.c.staged[0])
        self.assertEqual(self.c.board.nodes["n1"]["color"],"green")
        self.assertEqual(self.c.board.nodes["n3"]["color"],"blue")

    def test_pick_then_rename_keeps_id_and_connections_and_quotes_are_literal(self):
        self.turn("connect ID n1 to CPU")
        self.turn('draw a box labeled "it"')
        self.assertTrue(self.c.select("n3"))
        self.turn("rename it to Fast")
        self.turn('rename "it" to Literally it')
        self.assertEqual(self.c.board.nodes["n3"]["label"],"Fast")
        self.assertEqual(self.c.board.nodes["n4"]["label"],"Literally it")
        self.assertEqual(self.c.board.edges["e1"]["from"],"n1")
        self.assertTrue(self.c.select("e1"))
        self.turn("label the selected edge as Reads")
        self.assertEqual(self.c.board.edges["e1"]["label"],"Reads")
        self.turn("color selected box green")
        self.assertEqual(self.c.board.edges["e1"]["color"],"white")

    def test_parallel_edge_choice_only_one_modified(self):
        for _ in range(2):
            self.turn("connect ID n1 to CPU")
        self.turn("label the arrow from ID n1 to CPU as Work")
        self.assertEqual(self.c.choice_ids, ("e1","e2"))
        self.turn("choose one")
        self.assertEqual([e["label"] for e in self.c.board.edges.values()], ["Work",""])

    def test_voice_number_repair_without_resume_or_duplicate(self):
        self.c.begin(4)
        self.turn("rename RAM to Mem",speech=True)
        self.turn("option two",speech=True)
        self.c.receive(VoiceEvent(4,"final",self.n,"option two"))
        self.assertIsNone(self.c.advance())
        self.assertEqual(self.c.board.nodes["n3"]["label"],"Mem")
        self.assertEqual(self.c.board.revision,self.applied+1)
        self.assertFalse(self.c.speech_paused)

    def test_speech_choice_review_not_an_auto_commit(self):
        self.c.review_voice = True
        self.c.begin(4)
        self.turn("rename RAM to Mem")
        self.turn("two", speech=True)
        self.assertEqual(self.c.board.revision,self.applied)
        self.assertIsNotNone(self.c.review)
        self.c.confirm_review("one")
        self.c.ack(self.c.staged[0])
        self.assertEqual(self.c.board.nodes["n1"]["label"],"Mem")

    def test_confirmed_manifest_not_model_candidate_order(self):
        self.turn("rename RAM to Oops",planner=lambda _cmd,ctx: {
           "revision":ctx["revision"],"ops":[{"op":"label","id":"n3","value":"Oops"}]})
        self.assertEqual(self.c.choice_ids,("n1","n3"))
        self.assertEqual(self.c.board.revision,self.applied)
        self.assertFalse(self.c.choose(9))
        self.assertEqual(self.c.choice_ids,("n1","n3"))
        self.turn("option 1")
        self.assertEqual(self.c.board.nodes["n1"]["label"],"Oops")

    def test_choice_invalidated_on_focus_revision_new_command_or_bad_frame(self):
        self.turn("rename RAM to Oops")
        self.c.cancel("Focus lost")
        self.assertFalse(self.c.choose(1))
        self.turn("rename RAM to Oops")
        self.c.board.apply(propose("color CPU gold",self.c.board.context()))
        self.assertFalse(self.c.choose(1))
        self.turn("rename RAM to Oops")
        self.turn("color CPU green")
        self.assertFalse(self.c.choose(1))
        self.turn("rename RAM to Oops")
        self.c.choose(1)
        self.c.ack(self.c.staged[0],error="Render failed")
        self.assertEqual(self.c.board.nodes["n1"]["label"],"RAM")
        self.assertFalse(self.c.choose(1))

    def test_two_ambiguous_endpoints_remember_first_choice_without_partial_edits(self):
        self.turn("connect RAM to RAM")
        self.turn("option one")
        self.assertEqual(self.c.choice_ids, ("n1","n3"))
        self.assertFalse(self.c.board.edges)
        self.turn("option two")
        self.assertEqual((self.c.board.edges["e1"]["from"],self.c.board.edges["e1"]["to"]), ("n1","n3"))

    def test_explicit_two_interaction_delete_discloses_impacts_and_protects_wrong_source(self):
        self.turn("connect ID n3 to CPU")
        self.turn("delete RAM")
        self.assertIn("n3 (+1 edge)",self.c.status)
        self.turn("confirm delete option two")
        self.assertEqual(set(self.c.board.nodes), {"n1","n2"})
        self.assertFalse(self.c.board.edges)
        self.turn("undo")
        self.c.begin(4)
        self.turn("delete RAM",speech=True)
        self.turn("confirm delete two")  # unrelated typed input cannot clear a live voice request
        self.assertEqual(set(self.c.board.nodes), {"n1","n2","n3"})

    def test_confirm_delete_number_cannot_arm_ambiguous_rename_or_indirect_delete(self):
        self.turn("rename RAM to Different")
        self.turn("confirm delete 1")
        self.assertEqual(self.c.board.revision,self.applied)
        self.turn("connect ID n3 to CPU")
        self.turn("delete the arrow from RAM to CPU")
        self.turn("confirm delete 2")  # number stood for a node, not the object to be deleted
        self.assertIn("e1",self.c.board.edges)

    def test_delayed_delete_still_needs_explicit_confirm(self):
        self.turn("delete RAM")
        self.turn("option two")
        self.assertEqual(self.c.board.revision,self.applied)
        self.assertIn("confirm delete",self.c.status)
        self.turn("confirm delete")
        self.assertEqual(set(self.c.board.nodes),{"n1","n2"})
        self.turn("undo"); self.turn("redo")
        self.assertEqual(set(self.c.board.nodes),{"n1","n2"})

    def test_host_edit_acknowledgement_and_ptt_release_accept_once(self):
        self.c.select("n1")
        cand = self.c.board.stage(propose("color CPU gold",self.c.board.context()))
        self.assertTrue(self.c.stage_host(cand, replacing=True))
        self.c.ack(self.c.staged[0], error="Render failed")
        self.assertEqual(self.c.selected,"n1")
        self.assertTrue(self.c.stage_host(cand, replacing=True)); self.c.ack(self.c.staged[0])
        self.assertIsNone(self.c.selected)
        self.assertFalse(self.c.stage_host(cand))
        self.c.begin(9)
        self.c.receive(VoiceEvent(9,"final",1,"rename CPU to Processor"))
        self.assertTrue(self.c.end_capture(9))
        self.c.receive(VoiceEvent(9,"final",2,"rename RAM to Wrong"))
        self.assertEqual(len(self.c.pending),1)
        token,cmd,ctx = self.c.advance(); self.c.resolved(token,propose(cmd,ctx))
        self.c.ack(token)
        self.assertEqual(self.c.board.nodes["n2"]["label"],"Processor")
        self.assertIsNone(self.c.session)
