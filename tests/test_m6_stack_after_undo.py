"""Inert regression for the exact public smoke sequence, not a live-model replay.

The failed native smoke's third turn had no recorded model receipt. These
tests distinguish a functional Commands path from several possible first
response failures which an old smoke observer could report as a timeout.
"""
from collections import deque
import json
from unittest import TestCase

from drawvoice.app import _runtime_controller, options
from drawvoice.geometry import build_geometry
from drawvoice.planner_contract import messages
from endpoint_dispatch import EndpointDispatch

RAM="draw a box labelled ram"
DB="draw a stacked box with label DB"


class InertStockWorker:
    def __init__(self, replies, clock):
        self.replies=deque(replies)
        self.clock=clock
        self.ready=True
        self.calls=[]
    def endpoint_epoch(self):
        return 1
    def publish_if_current(self, epoch, callback):
        return self.ready and epoch==1 and callback()
    def infer(self, request, *, timeout):
        raw,elapsed=self.replies.popleft()
        assert 0 < elapsed < timeout
        system,user=messages(request)
        self.calls.append((request,system,user))
        self.clock[0]+=elapsed
        return json.dumps(raw)


def plan(*rows):
    return {"v":"plan","ops":list(rows)}


class ExactStackAfterUndo(TestCase):
    def setup(self, replies):
        clock=[0.]
        c=_runtime_controller(options([]))
        c.clock=lambda:clock[0]
        # Match production run_app, unlike an unconstrained Controller fixture.
        c.reserve_repair_window=True
        w=InertStockWorker([(plan("BOX ram"),.2),*replies],clock)
        return c,w,EndpointDispatch(c,w)

    def submit(self,c,d,text):
        # Canvas.paste_text and its on_text both fence an older model draft.
        c.description_draft_started()
        c.description_draft_started()
        self.assertTrue(c.submit(text))
        job=d.pump()
        self.assertIsNotNone(job)
        self.assertEqual(job.phase,"stock")
        self.assertEqual(job.request.transcript,text)
        return d.deliver(d.execute(job),None)

    def prior_undo(self,c,w,d):
        self.assertTrue(self.submit(c,d,RAM))
        self.assertTrue(c.preflight_frame(c.staged[0]))
        self.assertTrue(c.ack(c.staged[0]))
        self.assertEqual(c.board.nodes["n1"]["label"],"ram")
        self.assertTrue(c.undo_from_ui())
        self.assertTrue(c.ack(c.staged[0]))
        self.assertEqual(c.board.revision,2)
        self.assertFalse(c.board.nodes)
        self.assertEqual(c.board.next_ids["n"],2)
        self.assertIsNone(d.pump())
        self.assertIsNone(c.model_request)
        self.assertEqual(len(w.calls),1)

    def assert_idle_unmodified(self,c,d,before,reason,attempt):
        self.assertEqual(c.board.snapshot(),before)
        self.assertFalse(c.pending)
        self.assertIsNone(c.active)
        self.assertIsNone(c.staged)
        self.assertIsNone(c.reviewable_proposal())
        self.assertIsNone(c.model_request)
        self.assertIsNone(d.pump())
        self.assertEqual(c.last_diagnostic.reason,reason)
        self.assertEqual(c.last_diagnostic.attempt,attempt)
        self.assertEqual(c.last_diagnostic.stage,"model")
        self.assertTrue(c.showing_repeat_notice)

    def test_correct_stack_response_after_ram_and_undo_stages_and_acknowledges(self):
        c,w,d=self.setup([(plan("STACK DB"),.2)])
        self.prior_undo(c,w,d)
        self.assertTrue(self.submit(c,d,DB))
        req,system,user=w.calls[-1]
        self.assertEqual(user,DB)
        self.assertEqual(req.binding.revision,2)
        self.assertEqual(json.loads(req.frozen_context),{"visible_labels":[]})
        self.assertEqual(req.attempt,1)
        self.assertIn("A stacked box is one STACK (three cards)",system)
        self.assertEqual(c.board.revision,2)
        token,b,_=c.staged
        self.assertEqual(list(b.nodes),["n2"])
        self.assertEqual(b.nodes["n2"]["label"],"DB")
        self.assertEqual(b.nodes["n2"]["instances"],3)
        self.assertEqual(len(build_geometry(b).nodes["n2"].outlines),3)
        self.assertTrue(c.preflight_frame(token))
        self.assertTrue(c.ack(token))
        self.assertEqual(c.board.revision,3)
        self.assertEqual(c.last_diagnostic.reason,"frame-acknowledged")
        self.assertEqual(c.last_diagnostic.attempt,1)

    def test_wrong_kind_invented_label_or_multiple_boxes_refuse_without_waiting(self):
        for ops in (("BOX DB",),("STACK Database",),("BOX DB","BOX DB2","BOX DB3")):
            with self.subTest(ops=ops):
                c,w,d=self.setup([(plan(*ops),.2)])
                self.prior_undo(c,w,d)
                before=c.board.snapshot()
                self.assertFalse(self.submit(c,d,DB))
                self.assert_idle_unmodified(c,d,before,"proposal-unwitnessed",1)
                self.assertTrue(w.ready)
                self.assertEqual(len(w.calls),2)

    def test_case_repair_exhaustion_has_specific_terminal_receipt_not_generic_timeout(self):
        c,w,d=self.setup([(plan("STACK db"),1.3),(plan("STACK db"),1.3)])
        self.prior_undo(c,w,d)
        before=c.board.snapshot()
        self.assertFalse(self.submit(c,d,DB))
        job=d.pump()
        self.assertIsNotNone(job)
        self.assertEqual(job.request.attempt,2)
        self.assertFalse(d.deliver(d.execute(job),None))
        self.assertEqual(json.loads(job.request.repair_data)["error"]["code"],"copy-literal-label-case")
        self.assert_idle_unmodified(c,d,before,"copy-literal-label-case",2)
        self.assertTrue(w.ready)
        self.assertEqual(len(w.calls),3)
