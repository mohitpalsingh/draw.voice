"""No device, subprocess or model. All graph assertions follow the native-frame ACK."""
import copy
import unittest

from drawvoice.controller import Controller, MAX_CHARS
from drawvoice.voice import VoiceEvent


class ContinuousController(unittest.TestCase):
    def setUp(self):
        self.c = Controller()
        self.c.begin(10)
        self.send("ready", 0)
        self.n = 0

    def send(self, kind, turn, text=""):
        self.c.receive(VoiceEvent(10, kind, turn, text))

    def say(self, text, *, pump=True):
        self.n += 1
        self.send("final", self.n, text)
        if pump:
            self.pump()

    def pump(self):
        self.c.route(self.c.advance())
        if self.c.staged:
            self.assertTrue(self.c.ack(self.c.staged[0]))

    def graph(self):
        b = self.c.board
        return copy.deepcopy((b.snapshot(), b.history, b.redo_history, b.next_ids))

    def test_rejected_final_keeps_later_queued_named_command_but_not_stale_dependency(self):
        self.say("Draw a box labeled RAM")
        before = self.graph()
        self.say("never mind, actually no", pump=False)
        self.say("Rename this box to CPU", pump=False)
        self.pump()
        self.pump()
        self.assertEqual(self.graph(), before)
        self.assertEqual(self.c.session, 10)
        self.assertFalse(self.c.speech_paused)
        self.say("draw a box labeled CPU then a forward arrow to a box labeled DB")
        self.assertEqual([n["label"] for n in self.c.board.nodes.values()], ["RAM", "CPU", "DB"])
        self.assertEqual(len(self.c.board.edges), 1)
        self.say("rename this box to Cache")
        self.assertEqual(self.c.board.nodes["n3"]["label"], "Cache")

    def test_queued_independent_final_after_first_rejected_executes_once(self):
        self.say("maybe draw a circle labeled Wrong", pump=False)
        self.say("draw a circle labeled Correct", pump=False)
        self.send("final", self.n, "draw a circle labeled Correct")
        self.pump()
        self.assertEqual(self.c.board.revision, 0)
        self.pump()
        self.assertEqual(self.c.board.revision, 1)
        self.assertEqual(self.c.board.nodes["n1"]["label"], "Correct")

    def test_dropped_audio_is_terminal_only_for_its_turn(self):
        self.say("draw a box labeled CPU")
        before = self.graph()
        self.send("partial", 2, "delete CPU")
        self.send("turn_dropped", 2)
        self.assertEqual((self.c.partial, self.c.last_transcript), ("", ""))
        self.send("partial", 2, "stale invented transcript")
        self.send("final", 2, "delete CPU")
        self.assertEqual(self.c.partial,"")
        self.pump()
        self.assertEqual(self.graph(), before)
        self.assertIsNone(self.c.clear_request)
        self.send("final", 3, "color CPU green")
        self.send("turn_dropped", 2)
        self.pump()
        self.assertEqual(self.c.board.nodes["n1"]["color"], "green")

    def test_too_long_after_accepted_work_does_not_replace_graph_or_unfence_it_on_ack(self):
        self.say("draw a box labeled A", pump=False)
        self.c.route(self.c.advance())
        self.say("z" * (MAX_CHARS + 1), pump=False)
        self.assertEqual(self.c.last_transcript, "")
        self.assertTrue(self.c.ack(self.c.staged[0]))
        self.say("draw a forward arrow to a box labeled Wrong")
        self.assertEqual(self.c.board.revision, 1)
        self.say('draw a box labeled "this box"')
        self.assertEqual(self.c.board.nodes["n2"]["label"],"this box")

    def test_dropped_turn_cannot_authorize_earlier_clear_before_or_after_prompt(self):
        self.say("draw a box labeled RAM")
        for pump_before_drop in (False, True):
            self.say("clear", pump=pump_before_drop)
            self.n += 1
            self.send("turn_dropped", self.n)
            self.pump()
            self.assertIsNone(self.c.clear_request)
            self.say("confirm clear")
            self.assertEqual(self.c.board.revision, 1)
        self.say("draw a box labeled CPU")
        self.assertEqual(len(self.c.board.nodes), 2)

    def test_unseen_confirm_and_choice_do_not_consume_a_new_command_or_apply_a_buffered_answer(self):
        self.say("draw a box labeled RAM")
        self.say("draw a box labeled RAM")
        for ask, reply in (("clear", "confirm clear"), ("rename RAM to Wrong", "choose two")):
            before = self.graph()
            self.say(ask, pump=False)
            self.say(reply, pump=False)
            self.pump()
            self.pump()
            self.assertEqual(self.graph(), before)
            self.say(ask, pump=False)
            self.say("draw a circle labeled DB", pump=False)
            self.pump()
            self.pump()
            self.assertEqual(self.c.board.revision, before[0]["revision"] + 1)
            self.assertIsNone(self.c.clear_request)
            self.assertFalse(self.c.choice_ids)

    def test_pending_proposal_cannot_be_applied_by_spoken_confirmation_or_by_a_drop(self):
        self.say("draw a box labeled RAM")
        self.say("draw a box labeled CPU")
        self.say("Please link RAM to CPU", pump=False)
        req = self.c.route(self.c.advance(), mode="preview", worker_ready=True)
        self.assertIsNotNone(req)
        self.say("apply")
        out = '{"v":1,"status":"proposal","ops":[{"op":"connect","from":"n1","to":"n2"}]}'
        self.assertTrue(self.c.model_result(req, out))
        self.assertFalse(self.c.board.edges)
        self.n += 1
        self.send("turn_dropped", self.n)
        self.assertFalse(self.c.apply_proposal())
        self.say("connect RAM to CPU")
        self.assertEqual(len(self.c.board.edges), 1)

    def test_fatal_helper_and_stop_are_not_rearmed_by_audio(self):
        for stop in ("error", "turn_error", "spoken"):
            self.c.begin(10)
            self.send("ready", 0)
            if stop == "spoken":
                self.send("final", 1, "stop listening")
            else:
                self.send(stop, 1, "device lost")
            self.send("turn_dropped", 2)
            self.send("final", 3, "draw a box labeled Wrong")
            self.pump()
            self.assertIsNone(self.c.session)
            self.assertEqual(self.c.board.revision, 0)
