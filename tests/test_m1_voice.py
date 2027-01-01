"""Deterministic voice adapter and audio-free process protocol checks."""
import sys
import pathlib
import tempfile
import time
import unittest
from unittest.mock import patch
from drawvoice.app import options
from drawvoice.baseline import propose
from drawvoice.controller import Controller, MAX_CHARS
from drawvoice.voice import Voice, VoiceEvent


class ModelFreeSession(unittest.TestCase):
    def setUp(self):
        self.c = Controller(whole_turn=False)
        self.c.begin(7)
        self.c.receive(VoiceEvent(7, "ready"))
        self.i = 0

    def say(self, cmd):
        self.i += 1
        self.c.receive(VoiceEvent(7, "final", self.i, cmd))

    def plan(self):
        job = self.c.advance()
        if job:
            token, text, ctx = job
            try:
                self.c.resolved(token, propose(text, ctx))
            except Exception as exc:
                self.c.resolved(token, error=exc)
        return job

    def finish(self):
        self.plan()
        if self.c.staged:
            self.assertTrue(self.c.ack(self.c.staged[0]))

    def test_overload_never_publishes_dependent_final(self):
        self.say("Draw a box labeled A"); self.plan()
        self.say("Draw a box labeled B")
        self.say("Draw a box labeled C")
        self.say("Draw a box labeled D")
        self.assertIn("full", self.c.status)
        self.assertEqual(len(self.c.pending), 2)
        for _ in range(3):
            self.finish()
        self.assertEqual([n["label"] for n in self.c.board.nodes.values()], ["A","B","C"])
        self.say("Rename this box to Wrong"); self.finish()
        self.assertEqual(self.c.board.revision, 3)
        self.say("Draw a box labeled D"); self.finish()
        self.assertEqual(self.c.board.revision, 4)

    def test_late_dependent_after_ambiguous_or_unsupported_command(self):
        self.say("Draw a box labeled Existing"); self.finish()
        self.say("You know what I mean"); self.finish()
        self.assertEqual(self.c.session, 7)
        self.assertEqual(self.c.phase, "listening")
        self.assertNotIn("resume listening", self.c.status.lower())
        self.say("Rename this box to Something"); self.finish()
        self.assertEqual(next(iter(self.c.board.nodes.values()))["label"], "Existing")
        self.assertEqual(self.c.board.revision, 1)
        self.say("Undo that."); self.finish()
        self.assertEqual(self.c.board.revision, 2)
        self.assertFalse(self.c.board.nodes)

    def test_voice_clear_exact_confirmation(self):
        self.say("Draw a box labeled Keep"); self.finish()
        self.say("Clear the canvas."); self.finish()
        self.assertIn("confirm clear", self.c.status)
        self.assertEqual(self.c.board.revision, 1)
        self.say("Confirm clear."); self.finish()
        self.assertEqual(self.c.board.revision, 2)
        self.assertFalse(self.c.board.nodes)
        self.say("Undo that"); self.finish()
        self.assertEqual(next(iter(self.c.board.nodes.values()))["label"], "Keep")

    def test_clear_confirmation_invalidated_on_cancel_and_on_different_command(self):
        self.say("Draw a box labeled Keep"); self.finish()
        self.say("Clear"); self.finish()
        self.c.cancel(); self.c.begin(7)
        self.say("Confirm clear."); self.finish()
        self.assertEqual(self.c.board.revision, 1)
        self.say("Clear"); self.finish()
        self.say("Rename Keep to Changed"); self.finish()
        self.say("Confirm clear"); self.finish()
        self.assertEqual(next(iter(self.c.board.nodes.values()))["label"], "Changed")

    def test_injected_model_cannot_insert_clear(self):
        self.say("Draw a box labeled Keep"); self.finish()
        self.say("Draw a box labeled Other")
        token, _, ctx = self.c.advance()
        self.c.resolved(token, {"revision":ctx["revision"],"ops":[{"op":"add","id":"v","kind":"box",
                                                       "label":"Other"},{"op":"clear"}]})
        self.assertFalse(self.c.staged)
        self.assertEqual(self.c.board.revision,1)

    def test_stop_and_privacy_boundaries_invalidate_inflight_planner_and_render(self):
        for boundary in ("stop listening", "device loss", "expiry", "focus"):
            with self.subTest(boundary=boundary):
                self.c.begin(7)
                self.say("Draw a box labeled X")
                token, cmd, ctx = self.c.advance()
                self.c.resolved(token, propose(cmd,ctx))
                if boundary == "stop listening":
                    self.say("Stop listening!")
                elif boundary == "focus":
                    self.c.cancel("Focus lost.")
                else:
                    self.c.receive(VoiceEvent(7,"error",text=boundary))
                self.assertFalse(self.c.ack(token))
                self.assertIsNone(self.c.session)
                self.assertFalse(self.c.board.nodes)
                self.assertEqual(self.c.board.revision, 0)
                self.c.resolved(token,propose(cmd,ctx))
                self.assertFalse(self.c.staged)

    def test_oversized_voice_and_typed_are_not_prefix_commands(self):
        cmd = "Draw a box labeled X" + " " * MAX_CHARS + " then not a command"
        self.say(cmd); self.finish()
        self.assertEqual(self.c.board.revision, 0)
        self.c.submit(cmd); self.finish()
        self.assertEqual(self.c.board.revision, 0)

    def test_review_has_to_confirm_not_partial_or_auto_apply(self):
        c = Controller(review_voice=True, whole_turn=False)
        c.begin(3)
        c.receive(VoiceEvent(3,"partial",1,"Draw a box")); self.assertIsNone(c.advance())
        c.receive(VoiceEvent(3,"final",1,"Draw a box labeled Retry"))
        self.assertIsNone(c.advance())
        c.receive(VoiceEvent(3,"final",2,"Rename X to Y"))
        c.receive(VoiceEvent(3,"partial",3,"New"))
        self.assertEqual(c.review.text,"Draw a box labeled Retry")
        token, cmd, ctx = c.confirm_review("Draw a box labeled X")
        c.resolved(token,propose(cmd,ctx))
        self.assertEqual(c.board.revision,0)
        self.assertTrue(c.ack(token))
        self.assertIsNone(c.advance())
        self.assertEqual(c.review.text,"Rename X to Y")
        c.cancel()
        self.assertEqual(c.board.revision,1)

    def test_bad_later_turn_does_not_cancel_earlier_accepted_work(self):
        self.say("Draw a box labeled A"); self.plan()
        token = self.c.staged[0]
        self.say("Draw a box labeled B")
        self.say("X" * 501)
        self.assertEqual(self.c.staged[0], token)
        self.assertTrue(self.c.ack(token))
        self.finish()
        self.assertEqual([n["label"] for n in self.c.board.nodes.values()], ["A","B"])
        self.assertIn("too long", self.c.status)
        self.say("Rename this box to Wrong"); self.finish()
        self.assertEqual(self.c.board.revision, 2)

    def test_unused_clear_confirmation_expires_on_any_different_final(self):
        self.say("Draw a box labeled Keep"); self.finish()
        self.say("Clear"); self.finish()
        self.say("Draw a box labeled CPU"); self.finish()
        self.assertEqual(self.c.board.revision, 2)
        self.say("Confirm clear"); self.finish()
        self.assertEqual(self.c.board.revision, 2)
        self.assertEqual([n["label"] for n in self.c.board.nodes.values()], ["Keep", "CPU"])

    def test_nonexact_stop_or_undo_is_not_a_control(self):
        self.say("Draw a box called \"Stop listening\""); self.finish()
        self.assertEqual(self.c.board.revision,1)
        self.assertEqual(self.c.session,7)
        self.say("Undo that if you're ready"); self.finish()
        self.assertEqual(self.c.board.revision,1)

    def test_default_and_explicit_model_options(self):
        with patch.dict("os.environ", {}, clear=True):
            self.assertIsNone(options([]).model)
        a=options(["--model","test","--npu-python","interpreter"])
        self.assertEqual((a.model,a.npu_python),("test","interpreter"))


class VoiceProtocol(unittest.TestCase):
    @staticmethod
    def until(voice, predicate):
        out=[]
        end=time.monotonic()+3
        while time.monotonic()<end:
            out.extend(voice.poll())
            if predicate(out):
                return out
            time.sleep(.005)
        raise AssertionError(f"Timed out; events={out!r}")

    def test_real_subprocess_wire_two_finals_one_authorization_and_abort_on_eof(self):
        program='''#!/usr/bin/env python3
import json,sys
def emit(**kw): print(json.dumps(kw),flush=True)
if sys.argv[1]=='authorize': emit(ready=True)
else:
    stream=int(sys.argv[2])
    emit(event="armed",stream=stream)
    assert input()=="start"
    emit(event="ready",stream=stream)
    emit(event="partial",stream=stream,turn=1,text="Draw")
    emit(event="utterance",stream=stream,turn=1,text="Draw a box labeled A")
    emit(event="utterance",stream=stream,turn=2,text="Draw a box labeled B")
'''
        with tempfile.TemporaryDirectory() as d:
            f=pathlib.Path(d)/"fake"
            f.write_text(program); f.chmod(0o700)
            voice=Voice(f)
            self.assertEqual(voice.poll(),())
            generation=voice.start()
            try:
                events=self.until(voice,lambda ev:any(x.kind=="error" for x in ev))
                self.assertEqual([x.turn for x in events if x.kind=="final"],[1,2])
                self.assertEqual({x.session for x in events},{generation})
                self.assertEqual(events[-1].kind,"error")
                self.assertIn("exited",events[-1].text)
            finally:
                voice.stop()

    def test_missing_helper_does_not_request_permission(self):
        never=lambda *a,**k: self.fail("unexpected helper launch")
        v=Voice("/nonexistent/drawspeech",popen=never)
        with self.assertRaisesRegex(RuntimeError,"helper"):
            v.start()
