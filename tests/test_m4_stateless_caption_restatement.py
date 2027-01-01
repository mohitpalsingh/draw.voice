"""Public scratch tests for an empty, independently witnessed existing caption."""
import json
import unittest
from copy import deepcopy

from drawvoice.board import Board
from drawvoice.controller import Controller
from drawvoice.voice import VoiceEvent


class StatelessCaptionRestatementTests(unittest.TestCase):
    def setUp(self):
        self.b=Board()
        nodes=[{"op":"add","id":i,"kind":"box","label":name}
               for i,name in (("n1","Origin Rack"),("n2","Capture Queue"))]
        self.b.apply({"revision":self.b.revision,"ops":nodes})
        for i,src,dst,label in (("e1","n1","n2","forward"),("e2","n2","n1","back")):
            self.b.apply({"revision":self.b.revision,"ops":[
                {"op":"connect","id":i,"from":src,"to":dst,"heads":"end","label":label}]})

    def capture(self,c):
        return deepcopy((c.board.snapshot(),c.board.history,c.board.redo_history,c.board.next_ids))

    def submit(self,c,text,*,voice_turn=None):
        if voice_turn is None:
            c.submit(text)
        else:
            c.receive(VoiceEvent(53,"final",voice_turn,text))
        return c.route(c.advance(),worker_ready=True)

    def question(self,c,text,*,voice_turn=None):
        b=self.capture(c)
        q=self.submit(c,text,voice_turn=voice_turn)
        self.assertFalse(c.model_result(q,'{"command":"NONE"}'))
        self.assertEqual(self.capture(c),b)
        self.assertIsNone(c.staged)
        self.assertIsNone(c.exact_label_prompt)
        self.assertIsNone(c._choice)
        self.assertIn("What should the arrow say?",c.status)
        self.assertLessEqual(len(c.status),120)
        return q

    def test_fresh_typed_caption_selects_unique_edge_and_leaves_reverse_twin(self):
        c=Controller(self.b, whole_turn=False)
        b=self.capture(c)
        q=self.question(c,"Label the arrow from Origin Rack to Capture Queue.")
        for failure in ("yes","apply","call it next shipment","next shipment"):
            with self.subTest(failure=failure):
                new=self.submit(c,failure)
                if new is not None:
                    self.assertNotIn("pending_label_for",json.loads(new.wire))
                    self.assertFalse(c.model_result(new,'{"command":"RELABEL Origin Rack -> Capture Queue : next shipment"}'))
                self.assertIsNone(c.staged)
                self.assertIsNone(c.exact_label_prompt)
                self.assertNotIn("What should the arrow say?",c.status)
                self.assertEqual(self.capture(c),b)
        self.assertFalse(c.model_result(q,'{"command":"RELABEL Origin Rack -> Capture Queue : next shipment"}'))
        # This wording overlaps the prior time-marker guard. Keep the
        # baseline refusal; a typed explicit complete literal is distinct.
        uncertain="Label the arrow from Origin Rack to Capture Queue as next shipment."
        q2=self.submit(c,uncertain)
        self.assertFalse(c.model_result(q2,'{"command":"RELABEL Origin Rack -> Capture Queue : next shipment"}'))
        self.assertEqual(self.capture(c),b)
        final='Label the arrow from Origin Rack to Capture Queue as "next shipment".'
        new=self.submit(c,final)
        self.assertEqual(json.loads(new.wire)["transcript"],final)
        self.assertNotIn("pending_label_for",json.loads(new.wire))
        self.assertTrue(c.model_result(new,'{"command":"RELABEL Origin Rack -> Capture Queue : next shipment"}'))
        self.assertEqual(self.capture(c),b)
        t=c.staged[0]
        self.assertTrue(c.ack(t)); self.assertFalse(c.ack(t))
        self.assertEqual(c.board.edges["e1"]["label"],"next shipment")
        self.assertEqual(c.board.edges["e2"],b[0]["edges"]["e2"])
        self.assertEqual(c.board.history,b[1]+[b[0]])

    def test_voice_direction_is_grounded_and_old_reply_cannot_follow_stop(self):
        c=Controller(self.b, whole_turn=False)
        c.begin(53)
        c.receive(VoiceEvent(53,"ready"))
        b=self.capture(c)
        q=self.question(c,"change the caption on the arrow from capture queue to origin rack",voice_turn=1)
        c.cancel()
        self.assertFalse(c.model_result(q,'{"command":"RELABEL Capture Queue -> Origin Rack : replacement"}'))
        self.assertEqual(self.capture(c),b)

    def test_no_new_question_for_unsupported_or_different_missing_content(self):
        c=Controller(self.b, whole_turn=False)
        for text in (
            "Label the arrow from Origin Rack to Capture Queue as.",
            "Is the arrow from Origin Rack to Capture Queue labeled?",
            'She says "Label the arrow from Origin Rack to Capture Queue".',
            "Label the arrow from Origin Rack to Capture Queue if it is visible.",
            "Label the arrow connecting Origin Rack and Capture Queue.",
            "Label the arrow from Missing Gateway to Capture Queue.",
            "Draw an arrow from Origin Rack to Capture Queue.",
            "Label the arrow from Origin Rack to Capture Queue as traffic.",
        ):
            with self.subTest(text=text):
                b=self.capture(c)
                q=self.submit(c,text)
                self.assertFalse(c.model_result(q,'{"command":"NONE"}'))
                self.assertNotIn("What should the arrow say?",c.status)
                self.assertIsNone(c.exact_label_prompt)
                self.assertEqual(self.capture(c),b)
        self.b.apply({"revision":self.b.revision,"ops":[
            {"op":"connect","id":"e3","from":"n1","to":"n2","heads":"end","label":"parallel"}]})
        q=self.submit(c,"Label the arrow from Origin Rack to Capture Queue.")
        self.assertFalse(c.model_result(q,'{"command":"NONE"}'))
        self.assertNotIn("What should the arrow say?",c.status)
        self.assertIsNone(c.staged)
