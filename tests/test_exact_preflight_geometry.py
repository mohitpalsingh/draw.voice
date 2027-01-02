"""The exact same pure build_geometry as the native renderer; no Manim/window."""
import json
from unittest import TestCase
from unittest.mock import patch

from drawvoice.app import _runtime_controller, options
from drawvoice.board import Board, LayoutRejected, Rejected
from drawvoice.controller import UNRECOGNIZED_REQUEST
from drawvoice.geometry import build_geometry
from drawvoice.model_authority import compile_plan

BASE=('API Gateway','CPU','RAM','DNS Resolver','Event Bus','Object Storage')
SOURCE='API Gateway sends requests to Cache.'
PLAN=json.dumps({'v':'plan','ops':['BOX Cache','CONNECT API Gateway -> $1']})

def fixture(labels,size):
    c=_runtime_controller(options(['--size',size]))
    c.clock=lambda:0.
    c.board.apply(dict(revision=0,ops=[
        dict(op='add',id=f'n{i+1}',kind='box',label=name) for i,name in enumerate(labels)]))
    c.set_architecture(True)
    return c

def start(c):
    assert c.submit(SOURCE)
    r=c.route(c.advance(),worker_ready=True)
    assert r is not None
    return r

class Geometry(TestCase):
 def test_exact_review_capacity_failure_retains_valid_seed_both_window_profiles(self):
    for size in ('800x450','1280x720'):
     with self.subTest(size=size):
      # Actual, readable board with 23 nodes (below LIMIT), no available
      # unanchored grid cell: four full rows except one gap obstructed by
      # a fractional host drag. Do not use the obsolete one-row limit.
      c=fixture(("API Gateway","CPU","RAM","DNS","Bus","Store"),size)
      for i in range(7,25):
        c.board.apply({"revision":c.board.revision,"ops":[dict(op="add",id=f"n{i}",kind="box",label=f"Node{i}")]})
      c.board.apply({"revision":c.board.revision,"ops":[dict(op="delete",id="n14")]})
      moved=c.board.stage_drag("n13",.5,-2)
      self.assertIsNotNone(moved)
      c.board.ack(moved)
      before=c.board.snapshot()
      self.assertEqual(len(c.board.nodes),23)
      self.assertGreaterEqual(build_geometry(c.board).scale,.87)
      doc=compile_plan(PLAN,c.board).document
      with self.assertRaisesRegex(Rejected,'fit legibly'):
        build_geometry(c.board.stage(doc))
      r=start(c)
      with patch.object(Board,'stage',side_effect=AssertionError('No stage before approval.')):
       for i in range(3):
        self.assertEqual(r.attempt,i+1)
        self.assertFalse(c.model_result(r,PLAN))
        self.assertIsNone(c.reviewable_proposal());self.assertIsNone(c.staged)
        self.assertEqual(c.board.snapshot(),before)
        self.assertIn('fit',c.status)
        r=c.take_model_retry()
        if r:
          self.assertEqual(json.loads(r.repair_data)['error'],{'code':'layout-fit','operation':None})
      self.assertIsNone(r)
      self.assertTrue(c.status.startswith(UNRECOGNIZED_REQUEST))
 def test_exact_smaller_state_still_offers_then_requires_review_and_ack(self):
    for size in ('800x450','1280x720'):
     with self.subTest(size=size):
      c=fixture(BASE[:-1],size);before=c.board.snapshot()
      r=start(c)
      self.assertFalse(c.model_result(r,PLAN))
      p=c.reviewable_proposal();self.assertIsNotNone(p);self.assertIsNone(c.staged)
      self.assertIsNone(c.take_model_retry())
      self.assertEqual(c.board.snapshot(),before)
      c.proposal_presented(p);self.assertTrue(c.approve_proposal(p))
      token,candidate,_=c.staged
      self.assertGreater(build_geometry(candidate).scale,.87)
      self.assertTrue(c.ack(token))
      self.assertEqual([v['label'] for v in c.board.nodes.values()][-1],'Cache')
 def test_layout_validation_cannot_extend_absolute_retry_deadline(self):
    c=fixture(BASE,'800x450')
    before=c.board.snapshot();now=[0.];c.clock=lambda:now[0]
    r=start(c)
    def slow(_):
        now[0]=4.
        raise LayoutRejected('fake, not public')
    with patch.object(Board,'validate_transaction',side_effect=slow):
        self.assertFalse(c.model_result(r,PLAN))
    self.assertIsNone(c.take_model_retry())
    self.assertIsNone(c.reviewable_proposal());self.assertIsNone(c.staged)
    self.assertEqual(c.board.snapshot(),before)
    self.assertNotIn('fake',c.status)
