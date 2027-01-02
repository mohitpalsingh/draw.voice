"""A watchdog-revoked stock reply or preview cannot publish a board edit."""
import json
from unittest import TestCase
from drawvoice.controller import Controller
from endpoint_dispatch import EndpointDispatch


class Worker:
    def __init__(self, *ops):
        self.epoch=1; self.ready=True; self.ops=iter(ops); self.calls=0
        self.revoke_on_publish=False; self.revoke_on_infer=False
    def endpoint_epoch(self):
        if not self.ready: raise RuntimeError("revoked")
        return self.epoch
    def infer(self, request, *, timeout):
        self.calls+=1
        out=json.dumps({"v":"plan","ops":[next(self.ops)]})
        if self.revoke_on_infer: self.epoch+=1
        return out
    def publish_if_current(self, epoch, callback):
        if self.revoke_on_publish: self.epoch+=1
        return bool(self.ready and self.epoch==epoch and callback())


class StockWorkerLease(TestCase):
    def setup(self,*ops):
        c=Controller(clock=lambda:0.)
        w=Worker(*ops)
        return c,w,EndpointDispatch(c,w)
    def execute(self,c,d,text):
        self.assertTrue(c.submit(text))
        job=d.pump()
        self.assertIsNotNone(job)
        return d.execute(job)
    def test_revoked_after_infer_or_before_delivery_never_stages(self):
        for during in (False,True):
            c,w,d=self.setup("BOX CPU")
            w.revoke_on_infer=during
            receipt=self.execute(c,d,"Draw a box named CPU.")
            if not during: w.ready=False
            self.assertFalse(d.deliver(receipt,None))
            self.assertIsNone(c.staged)
            self.assertFalse(c.board.nodes)
            self.assertEqual(c.last_diagnostic.reason,"worker-revoked")
    def test_revoked_after_stage_or_at_ack_never_publishes(self):
        for race in (False,True):
            c,w,d=self.setup("BOX CPU")
            self.assertTrue(d.deliver(self.execute(c,d,"Draw a box named CPU."),None))
            token=c.staged[0]
            if race: w.revoke_on_publish=True
            else: w.ready=False
            self.assertFalse(c.ack(token))
            self.assertFalse(c.board.nodes)
            self.assertEqual(c.last_diagnostic.reason,"worker-stale")
    def test_revoked_preview_cannot_be_approved(self):
        c,w,d=self.setup("BOX CPU","BOX DB","CONNECT CPU -> DB")
        for text in ("Draw a box named CPU.","Draw a box named DB."):
            self.assertTrue(d.deliver(self.execute(c,d,text),None))
            self.assertTrue(c.ack(c.staged[0]))
        d.deliver(self.execute(c,d,"Connect CPU to DB."),None)
        p=c.reviewable_proposal();self.assertIsNotNone(p);c.proposal_presented(p)
        w.ready=False
        self.assertFalse(c.approve_proposal(p))
        self.assertFalse(c.board.edges)
