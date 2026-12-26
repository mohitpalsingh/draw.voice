"""Fixed-size stack and directed connection acceptance, no model or device."""
from pathlib import Path
import tempfile
import unittest

from drawvoice.board import Board
from drawvoice.controller import Controller, STACK_PREVIEW_TIMEOUT_SECONDS
from drawvoice.persistence import load_board, save_board
from drawvoice.voice import VoiceEvent


class StackController(unittest.TestCase):
    natural = "Draw a three-box stack called DB"
    shorthand = "Draw a stacked box with name DB"
    normalized = '{"intent":"stack"}'

    def setUp(self):
        self.now = 0.
        self.c = Controller(clock=lambda: self.now)
        self.n = 0

    def route(self, *, mode="stack-preview", ready=True):
        return self.c.route(self.c.advance(), mode=mode, worker_ready=ready)

    def type(self, text, **route_options):
        self.c.submit(text)
        return self.route(**route_options)

    def say(self, text, **route_options):
        self.n += 1
        self.c.receive(VoiceEvent(self.c.session, "final", self.n, text))
        return self.route(**route_options)

    def present(self):
        token = self.c.staged[0]
        self.assertTrue(self.c.ack(token))
        self.assertFalse(self.c.ack(token))

    def assert_single_stack(self):
        self.assertEqual(([n["label"] for n in self.c.board.nodes.values()],
                          [n["instances"] for n in self.c.board.nodes.values()], self.c.board.revision),
                         (["DB"], [3], 1))
        self.assertFalse(self.c.board.edges)
        self.assertEqual(len(self.c.board.history), 1)

    def test_shorthand_and_explicit_three_do_not_call_model_or_ask_count(self):
        for command in (self.shorthand, "Draw a stacked box named DB",
                        "Draw a stack of three boxes labeled DB",
                        "Draw three stacked boxes named DB"):
            with self.subTest(command=command):
                self.c = Controller()
                self.assertIsNone(self.type(command))
                self.assertIsNone(self.c.model_request)
                self.assertIsNone(self.c.proposal)
                self.assertFalse(self.c.board.nodes)
                self.present()
                self.assert_single_stack()

    def test_model_can_stage_only_exact_single_stack_without_apply(self):
        req = self.type(self.natural)
        self.assertEqual(req.kind, "stack_intent")
        self.assertTrue(self.c.model_result(req, self.normalized))
        self.assertIsNone(self.c.proposal)
        self.assertFalse(self.c.apply_proposal())
        self.assertFalse(self.c.board.nodes)
        self.present()
        self.assert_single_stack()

    def test_spoken_shorthand_and_wrong_sizes_keep_continuous_session(self):
        self.c.begin(11)
        self.c.receive(VoiceEvent(11, "ready"))
        for count in (1, 2, 4, 12, 13):
            with self.subTest(count=count):
                self.assertIsNone(self.say(f"Draw a stack of {count} boxes named Wrong"))
                self.assertIn("three boxes", self.c.status)
                self.assertIsNone(self.c.staged)
                self.assertFalse(self.c.board.nodes)
        self.assertIsNone(self.say(self.shorthand))
        self.present()
        self.assert_single_stack()
        self.assertEqual(self.c.session, 11)

    def test_bad_request_model_and_new_intent_are_not_stack_consent(self):
        for raw in ('{"intent":"none"}', '{"intent":"stack","count":4}',
                    '{"intent":"stack","count":3}', '{"label":"DB","count":3}',
                    '{"intent":"stack","label":"CPU"}',
                    '{"intent":"stack","ops":[{"op":"clear"}]}'):
            with self.subTest(response=raw):
                req = self.type(self.natural)
                self.assertFalse(self.c.model_result(req, raw))
                self.assertIsNone(self.c.staged)
                self.assertIsNone(self.c.proposal)
        for prompt in ("Draw a four-box stack called DB", "Draw a stacked box with name DB with 4 boxes",
                       "Draw a stacked box with name DB 4 boxes", "Draw a stacked box with name DB only if ready",
                       "Draw a stacked box with name DB then delete RAM"):
            with self.subTest(prompt=prompt):
                self.assertIsNone(self.type(prompt))
                self.assertIsNone(self.c.staged)
        req = self.type(self.natural)
        self.assertIsNone(self.type("Draw a box named Cache"))
        self.assertFalse(self.c.model_result(req, self.normalized))
        self.present()
        self.assertEqual([n["label"] for n in self.c.board.nodes.values()],["Cache"])

    def test_legacy_preview_cannot_flatten_an_explicit_stack_to_a_single_box(self):
        req = self.type("Make a pile of 1 boxes called Slate.", mode="preview")
        if req is not None:
            one = '{"v":1,"status":"proposal","ops":[{"op":"add","ref":"$1","kind":"box","label":"Slate","instances":1}]}'
            self.assertFalse(self.c.model_result(req, one))
        self.assertIsNone(self.c.proposal)
        self.assertFalse(self.c.apply_proposal())
        self.assertFalse(self.c.board.nodes)

    def test_stale_revision_stop_deadline_and_failed_frame_cannot_publish(self):
        req = self.type(self.natural)
        self.c.board = Board()
        self.assertFalse(self.c.model_result(req, self.normalized))
        req = self.type(self.natural)
        self.now += STACK_PREVIEW_TIMEOUT_SECONDS
        self.assertFalse(self.c.model_result(req, self.normalized))
        self.assertIn("timed out", self.c.status)
        req = self.type(self.natural)
        self.c.cancel()
        self.assertFalse(self.c.model_result(req, self.normalized))
        req = self.type(self.natural)
        self.assertTrue(self.c.model_result(req, self.normalized))
        self.assertFalse(self.c.ack(self.c.staged[0], error="synthetic frame failure"))
        self.assertFalse(self.c.board.nodes)

    def test_old_counts_roundtrip_unmodified_and_do_not_change_on_undo_redo(self):
        old = Board()
        old.apply({"revision":0,"ops":[{"op":"add","id":"n1","kind":"box",
                                         "label":"Legacy","instances":5}]})
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "legacy.drawvoice.json"
            save_board(path, old)
            self.c = Controller(load_board(path))
        self.assertEqual(self.c.board.nodes["n1"]["instances"],5)
        self.assertIsNone(self.type(self.shorthand))
        self.present()
        self.assertEqual(self.c.board.nodes["n2"]["instances"],3)
        self.assertIsNone(self.type("undo"))
        self.present()
        self.assertEqual([n["instances"] for n in self.c.board.nodes.values()],[5])
        self.assertIsNone(self.type("redo"))
        self.present()
        self.assertEqual([n["instances"] for n in self.c.board.nodes.values()],[5,3])

    def test_make_connection_same_order_duplicate_choice_and_missing_endpoint(self):
        self.type("Draw a box named RAM then draw a box named CPU")
        self.present()
        self.type("Make a connection from CPU to RAM", mode="rules")
        self.present()
        e, = self.c.board.edges.values()
        self.assertEqual((e["from"], e["to"], e["heads"]), ("n2", "n1", "end"))
        self.type("Make a connection from CPU to Missing", mode="rules")
        self.assertIsNone(self.c.staged)
        self.assertIn("Missing",self.c.status)
        self.type("Draw a box named CPU")
        self.present()
        self.type("Make a connection from CPU to RAM", mode="rules")
        self.assertIsNone(self.c.staged)
        self.assertEqual(self.c.choice_ids,("n2","n3"))
        self.assertTrue(self.c.choose(2))
        self.present()
        self.assertEqual((self.c.board.edges["e2"]["from"], self.c.board.edges["e2"]["to"]), ("n3","n1"))


if __name__ == "__main__":
    unittest.main()
