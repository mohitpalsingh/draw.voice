"""Direct Commands cannot publish after a newer draft or spoken correction."""
import json
from unittest import TestCase
from drawvoice.controller import Controller
from drawvoice.voice import VoiceEvent


def response(*ops):
    return json.dumps({"v":"plan", "ops":list(ops)})


class Supersession(TestCase):
    def test_new_typed_or_voice_draft_fences_inference_and_unacked_frame(self):
        for voice in (False, True):
            for staged in (False, True):
                for op, text in (("BOX DB", "Draw a box named DB."),
                                 ("STACK DB", "Draw a stacked box named DB.")):
                    with self.subTest(voice=voice, staged=staged, op=op):
                        c=Controller(clock=lambda:0.)
                        if voice:
                            c.begin(1); c.receive(VoiceEvent(1,"ready"))
                            c.receive(VoiceEvent(1,"final",1,text))
                        else:
                            c.submit(text)
                        request=c.route(c.advance(),worker_ready=True)
                        token=None
                        if staged:
                            self.assertTrue(c.model_result(request,response(op)))
                            token=c.staged[0]
                        if voice:
                            c.receive(VoiceEvent(1,"partial",2,"actually no"))
                        else:
                            c.description_draft_started()
                        if not staged:
                            self.assertFalse(c.model_result(request,response(op)))
                        if token is not None:
                            self.assertFalse(c.ack(token))
                        self.assertFalse(c.board.nodes)
                        self.assertFalse(c.board.history)
                        self.assertIsNone(c.staged)

    def test_placement_and_retraction_are_not_silently_absorbed_as_labels(self):
        for text, op in (("Draw a box named RAM beneath Cache.", "BOX RAM beneath Cache"),
                         ("Draw a box named RAM underneath Cache.", "BOX RAM underneath Cache"),
                         ("Draw a box named RAM nope.", "BOX RAM nope"),
                         ("Draw a box named RAM nah.", "BOX RAM nah"),
                         ("Draw a box named RAM x2.", "BOX RAM x2")):
            for voice in (False,True):
                c=Controller(clock=lambda:0.)
                if voice:
                    c.begin(1); c.receive(VoiceEvent(1,"ready")); c.receive(VoiceEvent(1,"final",1,text))
                else:
                    c.submit(text)
                request=c.route(c.advance(),worker_ready=True)
                self.assertFalse(c.model_result(request,response(op)),(text,voice))
                self.assertIsNone(c.reviewable_proposal())
                self.assertIsNone(c.staged)
                self.assertFalse(c.board.nodes)

    def test_new_draft_fences_before_advance_and_before_dispatch(self):
        for voice in (False, True):
            for advanced in (False, True):
                with self.subTest(voice=voice, advanced=advanced):
                    c=Controller(clock=lambda:0.)
                    if voice:
                        c.begin(1); c.receive(VoiceEvent(1,"ready"))
                        c.receive(VoiceEvent(1,"final",1,"Draw a stacked box named DB."))
                    else:
                        c.submit("Draw a stacked box named DB.")
                    job=c.advance() if advanced else None
                    if voice:
                        c.receive(VoiceEvent(1,"partial",2,"actually no"))
                    else:
                        c.description_draft_started()
                    self.assertIsNone(c.route(job if advanced else c.advance(),worker_ready=True))
                    self.assertIsNone(c.model_request)
                    self.assertFalse(c.board.nodes)
