"""Public recovery contract, exercised through the final-input and frame-ACK boundaries.

Text-only model replies and synthetic voice events; neither a model nor a microphone is used.
"""
import json
import unittest

from drawvoice.board import Board
from drawvoice.controller import CONFIRM_SECONDS, Controller
from drawvoice.voice import VoiceEvent


class ClarificationControllerTests(unittest.TestCase):
    def setUp(self):
        self.now = 0.
        self.c = Controller(clock=lambda: self.now, whole_turn=False)
        self.calls = []

    def route(self):
        request = self.c.route(self.c.advance(), worker_ready=True)
        if request is not None:
            self.calls.append(request)
        return request

    def typed(self, text):
        self.c.submit(text)
        return self.route()

    def voice(self, n, text):
        self.c.receive(VoiceEvent(73, "final", n, text))
        return self.route()

    def answer(self, request, command):
        self.assertIsNotNone(request)
        return self.c.model_result(request, json.dumps({"command": command}))

    def ask(self, *, stack=False):
        req = self.typed("Draw a stack" if stack else "Draw a box")
        self.assertFalse(self.answer(req, "STACK made-up" if stack else "BOX invented"))
        self.assertTrue(self.c.awaiting_label)
        self.assertIn("What should the", self.c.status)
        self.assertIsNone(self.c.staged)

    def test_short_typed_answer_is_one_grounded_add_without_apply(self):
        self.check_short_typed('  Name it: "API Gateway"  ')

    def test_previous_bare_multiword_typed_reply_compatibility(self):
        self.check_short_typed("  Name it API Gateway  ")

    def check_short_typed(self, text):
        self.ask()
        self.assertFalse(self.c.board.nodes)
        self.assertEqual(self.c.board.history, [])
        req = self.typed(text)
        self.assertEqual(json.loads(req.wire), {"transcript":text,
                                                "pending_label_for":"box", "visible_labels":[]})
        self.assertTrue(self.answer(req, "BOX API Gateway"))
        self.assertFalse(self.c.board.nodes)
        token = self.c.staged[0]
        self.assertTrue(self.c.ack(token))
        self.assertFalse(self.c.ack(token))
        self.assertFalse(self.answer(req, "BOX API Gateway"))
        self.assertEqual((len(self.calls), len(self.c.board.history)), (2, 1))
        self.assertEqual(self.c.board.nodes["n1"]["label"], "API Gateway")
        saved = json.dumps(self.c.board.snapshot())
        self.assertNotIn("Name it", saved)
        self.assertNotIn("pending_label", saved)
        self.assertIsNone(self.typed("undo"))
        self.assertTrue(self.c.ack(self.c.staged[0]))
        self.assertFalse(self.c.board.nodes)
        self.assertEqual(len(self.calls), 2)

    def test_same_voice_session_partial_and_duplicate_replies_cannot_double_publish(self):
        self.check_same_voice_session("Call it, quote API Gateway end quote.")

    def test_previous_bare_multiword_voice_reply_compatibility(self):
        self.check_same_voice_session("Call it API Gateway.")

    def check_same_voice_session(self, text):
        self.c.begin(73)
        self.c.receive(VoiceEvent(73, "ready"))
        self.assertFalse(self.answer(self.voice(1, "Draw a stack."), "NONE"))
        self.assertEqual((self.c.session, self.c.phase, self.c.speech_paused), (73, "listening", False))
        self.c.receive(VoiceEvent(73, "partial", 2, "Call it"))
        self.assertIsNone(self.route())
        req = self.voice(2, text)
        self.assertFalse(self.c.awaiting_label)
        self.assertEqual(req.missing_label_kind, "stack")
        self.assertIsNone(self.voice(2, "Call it wrong"))
        self.assertTrue(self.answer(req, "STACK API Gateway"))
        self.assertTrue(self.c.ack(self.c.staged[0]))
        self.assertEqual((len(self.c.board.history), self.c.board.nodes["n1"]["instances"],
                          self.c.board.nodes["n1"]["label"], self.c.phase), (1,3,"API Gateway","listening"))

    def test_invalid_or_unrelated_response_is_not_a_reusable_draft(self):
        for text, proposal in [("yes","BOX yes"), ('Call it "API Gateway"',"BOX Gateway"),
                               ('Call it "API Gateway"',"STACK API Gateway"), ("Draw a box","NONE"),
                               ("Name it Relay draw another stack","BOX Relay draw another stack"),
                               ("Name it API Gateway and delete CPU","BOX API Gateway"),
                               ("Explain what a box is","BOX box")]:
            with self.subTest(text=text, proposal=proposal):
                self.ask()
                self.assertFalse(self.answer(self.typed(text), proposal))
                self.assertFalse(self.c.awaiting_label)
                req = self.typed("Name it API Gateway")
                self.assertIsNone(req.missing_label_kind)
                self.assertFalse(self.answer(req, "BOX API Gateway"))
                self.assertIsNone(self.c.staged)
                self.assertFalse(self.c.board.history)

    def test_unrelated_complete_request_uses_gemma_and_its_own_shape(self):
        self.ask(stack=True)
        req = self.typed("Draw a box named CPU")
        self.assertEqual(req.transcript, "Draw a box named CPU")
        self.assertTrue(self.answer(req, "BOX CPU"))
        self.assertTrue(self.c.ack(self.c.staged[0]))
        self.assertEqual((self.c.board.nodes["n1"]["label"], self.c.board.nodes["n1"]["instances"]),
                         ("CPU",1))

    def test_controls_cancel_clarification_with_no_new_label_authority(self):
        for text in ("undo", "redo", "stop", "clear", "export svg", "apply", ""):
            with self.subTest(text=text):
                self.ask()
                self.assertIsNone(self.typed(text))
                req = self.typed("Call it DB")
                self.assertIsNone(req.missing_label_kind)
                self.assertFalse(self.answer(req, "BOX DB"))
                self.assertFalse(self.c.board.history)
        self.ask()
        self.c.cancel()  # Esc, blur, and opening the file chooser all use cancel
        self.assertFalse(self.c.awaiting_label)

    def test_repeat_after_document_revision_or_selection_change_or_expiry(self):
        for change in ("replace","revise","select","timeout"):
            with self.subTest(change=change):
                self.setUp()
                self.assertTrue(self.answer(self.typed("Draw a box named CPU"), "BOX CPU"))
                self.assertTrue(self.c.ack(self.c.staged[0]))
                self.ask()
                if change == "replace":
                    self.c.board = Board(revision=1)
                elif change == "select":
                    self.assertTrue(self.c.select("n1"))
                elif change == "revise":
                    self.c.board.apply({"revision":1,"ops":[{"op":"add","id":"n2","kind":"box","label":"RAM"}]})
                else:
                    self.now += CONFIRM_SECONDS
                self.c.expire_model()
                self.assertFalse(self.c.awaiting_label)
                req = self.typed("Call it DB")
                self.assertIsNone(req.missing_label_kind)
                self.assertFalse(self.answer(req, "BOX DB"))
                self.assertIsNone(self.c.staged)

    def test_speech_slot_cannot_cross_capture_input_source_dropped_or_skipped_turn(self):
        for case in ("stop/start", "other source", "skip", "drop", "ptt release"):
            with self.subTest(case=case):
                self.setUp()
                self.c.begin(73)
                self.assertFalse(self.answer(self.voice(1,"Draw a box"), "NONE"))
                self.assertTrue(self.c.awaiting_label)
                if case == "stop/start":
                    self.c.begin(73)
                    req = self.voice(1,"Name it DB")
                elif case == "skip":
                    req = self.voice(3,"Name it DB")
                elif case == "drop":
                    self.c.receive(VoiceEvent(73,"turn_dropped",2))
                    req = self.voice(3,"Name it DB")
                else:
                    if case == "ptt release":
                        self.c.end_capture(73)
                    req = self.typed("Name it DB")
                self.assertIsNone(req.missing_label_kind)
                self.assertFalse(self.answer(req, "BOX DB"))
                self.assertFalse(self.c.board.history)

    def test_reply_captured_before_prompt_is_never_bound(self):
        self.c.begin(73)
        req = self.voice(1, "Draw a box")
        self.c.receive(VoiceEvent(73, "partial", 2, "Call it DB"))
        self.assertFalse(self.answer(req, "BOX invented"))
        self.assertFalse(self.c.awaiting_label)
        self.assertFalse(self.answer(self.voice(2, "Call it DB"), "BOX DB"))
        self.assertIsNone(self.c.staged)

    def test_expired_or_cancelled_staged_answer_never_publishes(self):
        for case in ("stop", "new intent", "expired", "frame failed"):
            with self.subTest(case=case):
                self.setUp()
                self.ask()
                req = self.typed("Call it DB")
                self.assertTrue(self.answer(req, "BOX DB"))
                token = self.c.staged[0]
                if case == "stop":
                    self.c.cancel()
                elif case == "new intent":
                    self.typed("Explain RAM")
                elif case == "expired":
                    self.now += CONFIRM_SECONDS
                self.assertFalse(self.c.ack(token, error="Test frame failure" if case=="frame failed" else None))
                self.assertEqual(self.c.board.revision, 0)
                self.assertEqual(self.c.board.history, [])

    def test_preflight_drops_reply_that_expires_before_native_frame(self):
        self.ask()
        request = self.typed("Call it, Relay")
        self.assertTrue(self.answer(request, "BOX Relay"))
        token = self.c.staged[0]
        self.assertTrue(self.c.preflight_frame(token))
        self.assertEqual(self.c.board.revision, 0)
        self.now = CONFIRM_SECONDS  # the question expires while building the scene
        self.assertFalse(self.c.preflight_frame(token))
        self.assertIsNone(self.c.staged)
        self.assertFalse(self.c.ack(token))
        self.assertEqual(self.c.board.history, [])
        self.assertTrue(self.answer(self.typed("Draw a box named CPU"), "BOX CPU"))
        next_token = self.c.staged[0]
        self.assertFalse(self.c.preflight_frame(token))
        self.assertTrue(self.c.preflight_frame(next_token))
        self.assertTrue(self.c.ack(next_token))
        self.assertTrue(self.c.board.nodes)

    def test_multiword_reply_accepts_explicit_written_and_spoken_boundaries(self):
        for text in ('Name it: "API Gateway"', "Call it, quote API Gateway end quote."):
            with self.subTest(text=text):
                self.setUp()
                self.ask(stack=True)
                self.assertIn("quote … end quote", self.c.status)
                request = self.typed(text)
                self.assertEqual(json.loads(request.wire)["transcript"], text)
                self.assertTrue(self.answer(request, "STACK API Gateway"))
                self.assertTrue(self.c.ack(self.c.staged[0]))
                self.assertEqual(self.c.board.nodes["n1"]["label"], "API Gateway")

    def test_stale_reply_is_removed_at_tick_before_scene_construction(self):
        self.ask()
        self.assertTrue(self.answer(self.typed("Name it: Relay"), "BOX Relay"))
        self.now = CONFIRM_SECONDS
        self.assertTrue(self.c.expire_model())
        self.assertFalse(self.c.expire_model())
        self.assertIsNone(self.c.staged)
        self.assertEqual(self.c.board.history, [])


if __name__ == "__main__":
    unittest.main()
