"""Model-first controller and publication tests. All worker replies and voice events are simulated."""
import json
import unittest
from unittest.mock import patch

from drawvoice.board import Board
from drawvoice.controller import Controller, GEMMA_TIMEOUT_SECONDS
from drawvoice.planner_contract import PlannerDecision
from drawvoice.voice import VoiceEvent


class ModelFirstRouting(unittest.TestCase):
    def setUp(self):
        self.now = 0.
        self.c = Controller(clock=lambda: self.now, whole_turn=False)
        self.n = 0

    def route(self, ready=True):
        return self.c.route(self.c.advance(), worker_ready=ready)

    def typed(self, text, ready=True):
        self.c.submit(text)
        return self.route(ready)

    def spoken(self, text, ready=True):
        self.n += 1
        self.c.receive(VoiceEvent(37, "final", self.n, text))
        return self.route(ready)

    def begin(self):
        self.c.begin(37)
        self.c.receive(VoiceEvent(37, "ready"))

    def answer(self, req, command):
        self.assertIsNotNone(req)
        return self.c.model_result(req, json.dumps({"command": command}))

    def present(self):
        token = self.c.staged[0]
        before = self.c.board.revision
        self.assertTrue(self.c.ack(token))
        self.assertEqual(self.c.board.revision, before + 1)
        self.assertFalse(self.c.ack(token))

    def test_capitalized_inline_marker_binds_name(self):
        for marker in ("Labeled", "Labelled", "Named", "Titled"):
            with self.subTest(marker=marker):
                self.setUp()
                self.assertTrue(self.answer(self.typed(f"Draw a Cache {marker} box"), "BOX Cache"))
                self.present()
                self.assertEqual(self.c.board.nodes["n1"]["label"], "Cache")

    def test_unverified_titles_require_explicit_naming_before_publication(self):
        for name in ("Glossy", "Shadowed", "Large", "Tiny", "Transparent",
                     "Empty", "Existing", "Current", "Another", "Named", "Extra",
                     "Transit", "Glossy Finish", "Cedar Grove"):
            with self.subTest(name=name):
                self.assertFalse(self.answer(self.typed(f"Draw a {name} box once, please"),
                                             "BOX "+name))
                self.assertIsNone(self.c.staged)
                self.assertFalse(self.c.awaiting_label)
                self.assertFalse(self.c.board.nodes)
                self.assertFalse(self.c.board.history)
        self.assertTrue(self.answer(self.typed("Draw a box named Transit."),"BOX Transit"))
        self.present()
        self.assertTrue(self.answer(self.typed("Draw an Event Archive box"),"BOX Event Archive"))
        self.present()
        self.assertEqual([n["label"] for n in self.c.board.nodes.values()], ["Transit","Event Archive"])

    def test_rules_never_consulted_before_model_for_paraphrase_or_canonical(self):
        self.begin()
        with patch("drawvoice.controller.classify", side_effect=AssertionError("raw draw reached rules")):
            for text in ("  Draw a CPU labeled box.  ", "Draw a box labeled CPU", "This is not a drawing."):
                with self.subTest(text=text):
                    req = self.spoken(text)
                    self.assertIs(req, self.c.model_request)
                    self.assertEqual((req.kind, req.transcript, json.loads(req.wire)["transcript"]),
                                     ("gemma_command", text, text))
                    self.assertIsNone(self.c.staged)
                    self.assertFalse(self.answer(req, "NONE"))
                    self.assertEqual(self.c.phase, "listening")
                    self.assertEqual(self.c.board.revision, 0)

    def test_natural_cpu_ram_directed_scene_and_stack_share_one_checked_ack(self):
        steps = [
            ("Draw a CPU labeled box", "BOX CPU"),
            ("Draw a box labeled RAM", "BOX RAM"),
            ("Make a connection from CPU to RAM", "CONNECT CPU -> RAM"),
            ("Draw a stacked box with name DB", "STACK DB"),
        ]
        for i, (text, command) in enumerate(steps):
            with self.subTest(text=text):
                req = self.typed(text)
                self.assertEqual(req.transcript,text)
                self.assertTrue(self.answer(req,command))
                self.assertFalse(self.answer(req,command))
                self.assertEqual(len(self.c.board.history),i)
                self.present()
                self.assertEqual(len(self.c.board.history), i+1)
                self.assertTrue(self.c.status.startswith("Applied: "))
        self.assertEqual([(n["label"],n["instances"]) for n in self.c.board.nodes.values()],
                         [("CPU",1),("RAM",1),("DB",3)])
        self.assertEqual([(e["from"],e["to"],e["heads"]) for e in self.c.board.edges.values()],
                         [("n1","n2","end")])

    def test_retired_modes_and_apply_cannot_be_chosen(self):
        self.c.submit("Draw a box labeled CPU")
        job = self.c.advance()
        for mode in ("rules", "preview", "shadow", "stack-preview", "experiment-d"):
            with self.subTest(mode=mode), self.assertRaises(TypeError):
                self.c.route(job, mode=mode, worker_ready=True)
        self.assertFalse(hasattr(self.c, "apply_proposal"))
        self.assertFalse(hasattr(self.c, "cancel_proposal"))
        req = self.c.route(job, worker_ready=True)
        self.assertFalse(self.c.submit("apply"))
        self.assertIs(self.c.model_request, req)
        self.assertFalse(self.c.board.nodes)
        self.assertTrue(self.answer(req, "BOX CPU"))
        self.present()

    def test_newer_typed_turn_survives_if_both_arrive_before_dispatch(self):
        self.c.submit("Draw a box named Old")
        self.c.submit("Draw a box named New")
        self.assertIsNone(self.route())  # already superseded when dequeued
        req = self.route()
        self.assertEqual(req.transcript, "Draw a box named New")
        self.assertTrue(self.answer(req, "BOX New"))
        self.present()
        self.assertEqual([n["label"] for n in self.c.board.nodes.values()], ["New"])

    def test_unavailable_worker_never_runs_even_canonical_rules_in_d(self):
        self.begin()
        with patch("drawvoice.controller.classify", side_effect=AssertionError("silent fallback")):
            self.assertIsNone(self.spoken("Draw a box labeled CPU", ready=False))
        self.assertIsNone(self.c.staged)
        self.assertIn("not ready", self.c.status)
        self.assertFalse(self.c.board.nodes)
        self.assertEqual((self.c.session,self.c.phase,self.c.speech_paused), (37,"listening",False))
        req = self.spoken("Draw a CPU labeled box")
        self.assertTrue(self.answer(req,"BOX CPU"))
        self.present()

    def test_stop_clear_delete_undo_redo_are_not_model_proposals(self):
        self.begin()
        self.assertTrue(self.answer(self.spoken("Draw a CPU labeled box"),"BOX CPU"))
        self.present()
        for text in ("undo","redo"):
            self.assertIsNone(self.spoken(text))
            self.assertIsNone(self.c.model_request)
            self.present()
        self.assertIsNone(self.spoken("delete CPU"))
        self.assertIsNone(self.c.staged)
        self.assertEqual(self.c.clear_request.action, "delete")
        self.assertIsNone(self.spoken("confirm delete"))
        self.present()
        self.assertIsNone(self.spoken("clear canvas"))
        self.assertIsNone(self.c.staged)
        self.assertEqual(self.c.clear_request.action, "clear")
        self.assertIsNone(self.spoken("stop"))
        self.assertIsNone(self.c.session)
        self.assertIsNone(self.c.clear_request)
        self.assertIsNone(self.c.model_request)

    def test_no_requests_from_partial_duplicate_or_old_session(self):
        self.begin()
        self.c.receive(VoiceEvent(37,"partial",1,"draw"))
        self.assertIsNone(self.route())
        req = self.spoken("Draw a box labeled CPU")
        self.c.receive(VoiceEvent(38,"final",2,"Draw a box named Wrong"))
        self.c.receive(VoiceEvent(37,"final",1,"Draw a box named Duplicate"))
        self.assertIsNone(self.route())
        self.assertIs(self.c.model_request, req)
        self.assertTrue(self.answer(req,"BOX CPU"))
        self.present()

    def test_opted_in_transcript_review_uses_edited_text_not_partial_or_rejected_draft(self):
        self.c.review_voice = True
        self.begin()
        self.assertIsNone(self.spoken("Draw a typo labeled box"))
        text = "  Draw a CPU labeled box  "
        req = self.c.route(self.c.confirm_review(text), worker_ready=True)
        self.assertEqual(req.transcript, text)
        self.assertTrue(self.answer(req,"BOX CPU"))
        self.present()

    def test_superseded_stopped_and_dropped_turns_cannot_commit(self):
        self.begin()
        r = self.spoken("Draw a CPU labeled box")
        r2 = self.spoken("Draw a RAM labeled box")
        self.assertFalse(self.answer(r,"BOX CPU"))
        self.assertTrue(self.answer(r2,"BOX RAM"))
        stale = self.c.staged[0]
        r3 = self.spoken("Draw a DB labeled box")
        self.assertFalse(self.c.ack(stale))
        self.n += 1
        self.c.receive(VoiceEvent(37,"turn_dropped",self.n))
        self.assertFalse(self.answer(r3,"BOX DB"))
        r4 = self.spoken("Draw a Router labeled box")
        self.c.cancel()
        self.assertFalse(self.answer(r4,"BOX Router"))
        self.assertEqual(self.c.board.revision,0)

    def test_timeout_error_abstain_invalid_output_render_failure_keep_listening(self):
        self.begin()
        for case in ("timeout","error","abstain","malformed","newlabel","frame"):
            with self.subTest(case=case):
                req=self.spoken("Draw a RAM labeled box")
                if case=="timeout":
                    self.now += GEMMA_TIMEOUT_SECONDS
                    self.assertFalse(self.answer(req,"BOX RAM"))
                    self.assertIn("timed out",self.c.status)
                elif case=="error":
                    self.assertFalse(self.c.model_result(req,error="offline"))
                elif case=="malformed":
                    self.assertFalse(self.c.model_result(req,"Draw a box"))
                elif case=="frame":
                    self.assertTrue(self.answer(req,"BOX RAM"))
                    self.assertFalse(self.c.ack(self.c.staged[0],error="renderer unavailable"))
                else:
                    self.assertFalse(self.answer(req,"NONE" if case=="abstain" else "BOX Invented"))
                self.assertEqual(self.c.board.revision,0)
                self.assertEqual((self.c.session,self.c.phase,self.c.speech_paused),(37,"listening",False))
        self.assertTrue(self.answer(self.spoken("Draw a CPU labeled box"),"BOX CPU"))
        self.present()

    def test_model_cannot_publish_across_document_selection_or_revision(self):
        for dimension in ("doc","selection","revision"):
            with self.subTest(dimension=dimension):
                self.c = Controller(whole_turn=False)
                self.assertTrue(self.answer(self.typed("Draw a CPU labeled box"),"BOX CPU"))
                self.present()
                req=self.typed("Draw a DB labeled box")
                if dimension=="doc": self.c.board=Board()
                elif dimension=="selection": self.c.select("n1")
                else: self.c.board.apply({"revision":1,"ops":[{"op":"add","id":"n2","kind":"box","label":"Other"}]})
                snap=self.c.board.snapshot()
                self.assertFalse(self.answer(req,"BOX DB"))
                self.assertEqual(self.c.board.snapshot(),snap)
                self.assertIsNone(self.c.staged)

    def test_invalid_proposal_shape_never_stages_even_if_validator_regresses(self):
        for op in ({"op":"clear"}, {"op":"delete","id":"n1"},
                   {"op":"add","id":"n1","kind":"box","label":"RAM","instances":4},
                   {"op":"add","id":"n1","kind":"box","label":"RAM","instances":1,"color":"red"}):
            with self.subTest(op=op):
                req=self.typed("Draw a RAM labeled box")
                fake=PlannerDecision("proposal",{"revision":0,"ops":[op]},"test","test")
                with patch("drawvoice.planner_contract.resolve_response", return_value=fake):
                    self.assertFalse(self.answer(req,"BOX RAM"))
                self.assertIsNone(self.c.staged)
                self.assertEqual(self.c.board.revision,0)

    def test_edge_caption_creation_and_in_place_relabel_publish_once_each(self):
        for text, command in (("Draw a box labeled CPU", "BOX CPU"),
                              ("Draw a box labeled RAM", "BOX RAM")):
            self.assertTrue(self.answer(self.typed(text), command))
            self.present()
        self.assertTrue(self.answer(self.typed("Connect CPU to RAM labeled memory bus"),
                                    "CONNECT CPU -> RAM : memory bus"))
        self.assertFalse(self.c.board.edges)
        self.present()
        original = dict(self.c.board.edges["e1"])
        self.assertEqual(original["label"], "memory bus")
        req = self.typed("Label the arrow from CPU to RAM as request traffic")
        self.assertTrue(self.answer(req, "RELABEL CPU -> RAM : request traffic"))
        self.assertEqual(self.c.board.edges["e1"], original)
        self.present()
        self.assertEqual(self.c.board.edges, {"e1": {**original, "label": "request traffic"}})
        self.assertFalse(self.answer(req, "RELABEL CPU -> RAM : request traffic"))
        self.assertEqual(len(self.c.board.history), 4)

    def test_label_scope_blocks_node_empty_ambiguous_and_non_one_way_edges(self):
        for text, command in (("Draw a box labeled CPU", "BOX CPU"),
                              ("Draw a box labeled RAM", "BOX RAM")):
            self.assertTrue(self.answer(self.typed(text), command))
            self.present()
        self.c.board.apply({"revision": 2, "ops": [
            {"op": "connect", "id": "e1", "from": "n1", "to": "n2"},
            {"op": "connect", "id": "e2", "from": "n1", "to": "n2"},
            {"op": "connect", "id": "e3", "from": "n2", "to": "n1", "heads": "both"},
        ]})
        for target, value in (("n1", "renamed"), ("e1", "ambiguous"),
                              ("e3", "not one-way"), ("e1", "")):
            with self.subTest(target=target, value=value):
                req = self.typed("Label the arrow from CPU to RAM as request traffic")
                fake = PlannerDecision("proposal", {"revision": 3, "ops": [
                    {"op": "label", "id": target, "value": value}
                ]}, "test", "test")
                before = self.c.board.snapshot()
                with patch("drawvoice.planner_contract.resolve_response", return_value=fake):
                    self.assertFalse(self.answer(req, "RELABEL CPU -> RAM : request traffic"))
                self.assertIsNone(self.c.staged)
                self.assertEqual(self.c.board.snapshot(), before)

    def test_selection_or_document_change_after_result_rejects_staged_frame(self):
        self.assertTrue(self.answer(self.typed("Draw a RAM labeled box"),"BOX RAM"))
        token=self.c.staged[0]
        self.c.board=Board()
        self.assertFalse(self.c.ack(token))
        self.assertEqual(self.c.board.revision,0)


if __name__=="__main__":
    unittest.main()
