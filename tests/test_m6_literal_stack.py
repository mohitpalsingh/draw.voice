"""Public model-injected M6 checks. No native frame, mic or inference claim."""
from copy import deepcopy
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
import xml.etree.ElementTree as ET

from drawvoice.app import _runtime_controller, options
from drawvoice.export import svg
from drawvoice.geometry import build_geometry
from drawvoice.persistence import load_board, save_board
from drawvoice.voice import VoiceEvent


def reply(*operations):
    return json.dumps({"v": "plan", "ops": list(operations)})


def state(c):
    return deepcopy((c.board.snapshot(), c.board.history, c.board.redo_history,
                     c.board.next_ids, c.board.next_labels))


class LiteralStackTests(TestCase):
    def controller(self, speech=False):
        c = _runtime_controller(options([]))
        c.clock = lambda: 0.0
        if speech:
            c.begin(42)
            c.receive(VoiceEvent(42, "ready"))
        return c

    def request(self, c, text):
        if c.session is None:
            self.assertTrue(c.submit(text))
        else:
            c.receive(VoiceEvent(c.session, "final", c.last_final + 1, text))
        request = c.route(c.advance(), worker_ready=True)
        self.assertIsNotNone(request)
        self.assertEqual(request.transcript, text)
        return request

    def draw(self, c, text, operation):
        before = state(c)
        request = self.request(c, text)
        self.assertTrue(c.model_result(request, reply(operation)))
        self.assertIsNone(c.reviewable_proposal())
        self.assertEqual(state(c), before)
        token = c.staged[0]
        self.assertTrue(c.preflight_frame(token))
        self.assertTrue(c.ack(token))
        self.assertFalse(c.ack(token))
        self.assertEqual(len(c.board.history), len(before[1]) + 1)

    def test_two_regressions_individually_svg_then_one_undo(self):
        for speech in (False, True):
            for text, op, label, count in (
                    ("draw a box labelled ram", "BOX ram", "ram", 1),
                    ("draw a stacked box with label DB", "STACK DB", "DB", 3)):
                with self.subTest(speech=speech, text=text):
                    c = self.controller(speech)
                    self.draw(c, text, op)
                    self.assertEqual(list(c.board.nodes), ["n1"])
                    node = c.board.nodes["n1"]
                    self.assertEqual((node["label"], node["kind"], node["instances"]),
                                     (label, "box", count))
                    self.assertFalse(c.board.edges)
                    self.assertEqual(len(build_geometry(c.board).nodes["n1"].outlines), count)
                    for shape in ((800, 450), (1280, 720)):
                        root = ET.fromstring(svg(c.board, *shape))
                        group, = root.findall(".//{*}g[@data-node]")
                        self.assertEqual(group.get("data-node"), "n1")
                        self.assertEqual([t.text for t in group.findall("{*}text")],
                                         [label] if count == 1 else [label, "×3"])
                        self.assertEqual(len(group.findall("{*}polygon")), 1)
                        self.assertEqual(bool(group.findall("{*}polyline")), count > 1)
                    self.assertTrue(c.undo_from_ui())
                    self.assertTrue(c.ack(c.staged[0]))
                    self.assertFalse(c.board.nodes)
                    self.assertFalse(c.board.history)

    def test_variants_use_the_model_operation_and_literal_without_vocabulary(self):
        variants = (
            ("Create a plain box labeled Nimbus-2.API!", "BOX Nimbus-2.API"),
            ("ADD A BOX NAMED C++", "BOX C++"),
            ("Create a box with the label Kestrel Shards.", "BOX Kestrel Shards"),
            ("Draw a box called Fresh.", "BOX Fresh"),
            ("Create a stacked box labelled Transcoding Workers.", "STACK Transcoding Workers"),
            ("Draw a stack named vLLM.", "STACK vLLM"),
            ("Add a stacked box.", "STACK @"),
        )
        for speech in (False, True):
            for text, operation in variants:
                with self.subTest(text=text, speech=speech):
                    self.draw(self.controller(speech), text, operation)

    def test_case_mismatch_reasks_gemma_never_changes_the_initial_plan(self):
        for speech in (False, True):
            for text, wrong, right in (
                    ("draw a box labelled ram", "BOX RAM", "BOX ram"),
                    ("Draw a stacked box named Db.", "STACK DB", "STACK Db")):
                c = self.controller(speech)
                initial = self.request(c, text)
                self.assertFalse(c.model_result(initial, reply(wrong)))
                self.assertIsNone(c.reviewable_proposal())
                self.assertIsNone(c.staged)
                self.assertFalse(c.board.nodes)
                retry = c.take_model_retry()
                self.assertEqual(retry.transcript, text)
                self.assertEqual(retry.attempt, 2)
                self.assertEqual(json.loads(retry.repair_data)["error"]["code"], "copy-literal-label-case")
                self.assertTrue(c.model_result(retry, reply(right)))
                self.assertTrue(c.ack(c.staged[0]))
                self.assertEqual(c.board.nodes["n1"]["label"], right.split(" ", 1)[1])
        c = self.controller()
        q = self.request(c, "draw a box labelled ram")
        for i in range(1, 4):
            self.assertEqual(q.attempt, i)
            self.assertFalse(c.model_result(q, reply("BOX RAM")))
            q = c.take_model_retry()
        self.assertIsNone(q)
        self.assertIsNone(c.reviewable_proposal())
        self.assertFalse(c.board.history)
        self.assertTrue(c.showing_repeat_notice)

    def test_unsupported_requests_get_no_stage_or_actionable_preview(self):
        examples = (
            ("draw a stacked box with label DB", ("BOX DB",)),
            ("draw a box labelled ram", ("STACK ram",)),
            ("draw a stacked box with label DB", ("BOX DB", "BOX DB2", "BOX DB3")),
            ("draw a box labelled ram", ("BOX @",)),
            ("draw a stacked box with label DB", ("STACK Database",)),
            ("Draw five stacked boxes named DB", ("STACK DB",)),
            ("Draw a stacked box named DB and connect it to ram.", ("STACK DB",)),
            ("Draw a box labelled ram actually no", ("BOX ram actually no",)),
            ("Draw a box labelled ram actually no", ("BOX ram",)),
            ("Draw a box named Engine then Undo.", ("BOX Engine then Undo",)),
            ("Draw a box called CPU three times", ("BOX CPU three times",)),
            ("Draw a box named A and B", ("BOX A and B",)),
            ("Draw a stacked box named DB or RAM", ("STACK DB or RAM",)),
            ('For example, "Draw a stacked box named DB."', ("STACK DB",)),
            ('"Draw a box labelled ram"', ("BOX ram",)),
            ('Draw a box named "CPU" and save it.', ("BOX CPU",)),
            ("Draw a box named CPU. Delete Cache.", ("BOX CPU",)),
            ("Draw a box named CPU and delete Cache.", ("BOX CPU", "BOX Cache")),
            ("Do not draw a box named CPU.", ("BOX CPU",)),
        )
        for speech in (False, True):
            for text, ops in examples:
                with self.subTest(text=text, ops=ops, speech=speech):
                    c = self.controller(speech)
                    before = state(c)
                    q = self.request(c, text)
                    self.assertFalse(c.model_result(q, reply(*ops)))
                    self.assertIsNone(c.reviewable_proposal())
                    self.assertIsNone(c.staged)
                    self.assertEqual(state(c), before)

    def test_voice_punctuation_does_not_confer_automatic_authority(self):
        c = self.controller(speech=True)
        q = self.request(c, 'Draw a box named "Nacre".')
        self.assertFalse(c.model_result(q, reply("BOX Nacre")))
        self.assertIsNotNone(c.reviewable_proposal())
        self.assertIsNone(c.staged)
        self.assertFalse(c.board.nodes)

    def test_sequence_link_binds_exact_objects_and_requires_approval(self):
        with TemporaryDirectory() as directory:
            for speech in (False, True):
                c = self.controller(speech)
                self.draw(c, "draw a box labelled ram", "BOX ram")
                self.draw(c, "draw a stacked box with label DB", "STACK DB")
                before = state(c)
                q = self.request(c, "Connect ram to DB.")
                self.assertFalse(c.model_result(q, reply("CONNECT DB -> ram")))
                self.assertIsNone(c.reviewable_proposal())
                self.assertIsNone(c.staged)
                self.assertEqual(state(c), before)
                q = self.request(c, "Connect ram to DB.")
                self.assertFalse(c.model_result(q, reply("CONNECT ram -> DB")))
                p = c.reviewable_proposal()
                self.assertEqual(p.rows, ("Existing box: ram", "Existing box: DB", "Arrow: ram → DB"))
                self.assertFalse(c.approve_proposal(p))
                c.proposal_presented(p)
                self.assertEqual(state(c), before)
                self.assertTrue(c.approve_proposal(p))
                self.assertTrue(c.ack(c.staged[0]))
                self.assertEqual((c.board.edges["e1"]["from"], c.board.edges["e1"]["to"]), ("n1", "n2"))
                path = Path(directory) / "pair.draw.json"
                save_board(path, c.board)
                self.assertEqual(load_board(path).snapshot(), c.board.snapshot())
                self.assertTrue(c.undo_from_ui())
                self.assertTrue(c.ack(c.staged[0]))
                self.assertFalse(c.board.edges)
                self.assertEqual(c.board.nodes["n2"]["instances"], 3)

    def test_duplicate_and_superseded_model_response_cannot_publish(self):
        c = self.controller()
        self.draw(c, "Draw a box called Nacre.", "BOX Nacre")
        before = state(c)
        q = self.request(c, "Draw a stack named nacre.")
        self.assertFalse(c.model_result(q, reply("STACK nacre")))
        self.assertIsNone(c.staged)
        self.assertIsNone(c.reviewable_proposal())
        self.assertEqual(state(c), before)
        old = self.request(c, "Draw a stacked box with label DB.")
        newer = self.request(c, "Draw a box with label Redis.")
        self.assertFalse(c.model_result(old, reply("STACK DB")))
        self.assertTrue(c.model_result(newer, reply("BOX Redis")))
        self.assertTrue(c.ack(c.staged[0]))
        self.assertEqual([n["label"] for n in c.board.nodes.values()], ["Nacre", "Redis"])
