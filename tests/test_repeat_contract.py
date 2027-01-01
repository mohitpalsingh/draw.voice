"""App entry with synthetic finalized inputs and explicitly injected model replies."""
import copy,json,unittest
from unittest.mock import patch
from drawvoice.app import _runtime_controller, options
from drawvoice.controller import UNRECOGNIZED_REQUEST
from drawvoice.voice import VoiceEvent
from drawvoice.board import Board
from drawvoice.planner_contract import messages
from test_m5_architecture import snap
SOURCE='The system includes DNS Resolver, Event Bus and Object Storage. DNS Resolver sends requests to Event Bus. Event Bus forwards requests to Object Storage.'
NOTICE='Please repeat that. I didn’t recognize the last request.'
def make(describe=True,voice=False):
 c=_runtime_controller(options([]));c.clock=lambda:1.
 c.board.apply({'revision':0,'ops':[{'op':'add','id':'n7','label':'DNS Resolver','kind':'box'}]})
 c.set_architecture(describe)
 if voice: c.begin(17);c.receive(VoiceEvent(17,'ready'))
 return c
def send(c,text,seq=1):
 if c.session is None: assert c.submit(text)
 else: c.receive(VoiceEvent(c.session,'final',seq,text))
 job=c.advance(); req=c.route(job,worker_ready=True)
 assert req is not None and messages(req)[1]==text
 return req
class Repeat(unittest.TestCase):
 def clean(self,c,base):
  self.assertIsNone(c.reviewable_proposal());self.assertIsNone(c.staged)
  self.assertEqual(snap(c.board),base)
 def test_undispatched_none_clarify_and_fresh_turn(self):
  self.assertEqual(UNRECOGNIZED_REQUEST,NOTICE)
  for mode in (True,False):
   for voice in (True,False):
    for v in ('none','clarify'):
     with self.subTest(mode=mode,voice=voice,v=v):
      c=make(mode,voice);base=snap(c.board)
      with patch('drawvoice.controller.interpret',side_effect=AssertionError),patch('drawvoice.controller.classify',side_effect=AssertionError),patch.object(Board,'stage',side_effect=AssertionError):
       r=send(c,SOURCE);self.clean(c,base)
       self.assertFalse(c.model_result(r,json.dumps({'v':v,'ops':[]})));self.clean(c,base)
       self.assertEqual(c.status,NOTICE);self.assertIsNone(c.take_model_retry())
       fresh=send(c,'Connect DNS Resolver to CPU.',2);self.assertIsNot(fresh,r);self.assertEqual(fresh.attempt,1)
 def test_invalid_repairs_and_stop(self):
  for bad in ('bad','{"v":"none","ops":["BOX CPU"]}','{"v":"plan","ops":["CONNECT DNS Resolver -> Missing"]}'):
   c=make();base=snap(c.board);q=send(c,SOURCE)
   for i in (1,2,3):
    self.assertEqual(q.attempt,i);self.assertFalse(c.model_result(q,bad));self.clean(c,base)
    q=c.take_model_retry()
    if i<3:self.assertNotEqual(c.status,NOTICE)
   self.assertIsNone(q);self.assertEqual(c.status,NOTICE)
  c=make();q=send(c,SOURCE);self.assertFalse(c.model_result(q,'bad'));q=c.take_model_retry()
  c.cancel();self.assertFalse(c.model_result(q,'{"v":"none","ops":[]}'));self.assertNotEqual(c.status,NOTICE)
 def test_runtime_errors_are_not_semantic(self):
  for error in ('worker is busy','transport failed'):
   c=make();base=snap(c.board);q=send(c,SOURCE);self.assertFalse(c.model_result(q,None,error))
   self.clean(c,base);self.assertIn('unavailable',c.status);self.assertNotEqual(c.status,NOTICE)
  c=make();base=snap(c.board);q=send(c,SOURCE);c.clock=lambda:3.;self.assertFalse(c.model_result(q,'{"v":"none","ops":[]}'));self.clean(c,base);self.assertIn('timed out',c.status)
 def test_authority_veto_and_later_positive(self):
  c=make(False);base=snap(c.board)
  q=send(c,'Draw a box labeled CPU');c.model_result(q,'{"v":"plan","ops":["BOX RAM"]}');self.clean(c,base);self.assertEqual(c.status,NOTICE)
  q=send(c,'Draw a box labeled CPU');self.assertTrue(c.model_result(q,'{"v":"plan","ops":["BOX CPU"]}'))
  self.assertEqual(snap(c.board),base);self.assertEqual(c.staged[1].nodes['n8']['label'],'CPU')
 def test_partial_packet_and_real_plan(self):
  c=make();base=snap(c.board);q=send(c,SOURCE);self.assertFalse(c.model_result(q,'{"v":"plan","ops":["BOX CPU","BOX RAM","CONNECT @1 -> $1","CONNECT $1 -> $2"]}'));self.clean(c,base);self.assertEqual(c.status,NOTICE)
  q=send(c,SOURCE);self.assertFalse(c.model_result(q,'{"v":"plan","ops":["BOX Event Bus","BOX Object Storage","CONNECT @1 -> $1","CONNECT $1 -> $2"]}'));self.assertIsNotNone(c.reviewable_proposal());self.assertIsNone(c.staged);self.assertEqual(snap(c.board),base)
 def test_ptt_notice_survives_both_orders(self):
  for order in ("result-first","result-last"):
   c=make();c.begin(72,ptt=True);c.receive(VoiceEvent(72,"ready"))
   q=send(c,SOURCE);base=snap(c.board)
   if order=="result-first":c.model_result(q,'{"v":"none","ops":[]}')
   c.receive(VoiceEvent(72,"capture_stopped"));c.receive(VoiceEvent(72,"ptt_done"))
   if order=="result-last":c.model_result(q,'{"v":"none","ops":[]}')
   self.assertEqual(c.status,NOTICE);self.assertIsNone(c.session);self.clean(c,base)
   c.cancel();self.assertNotEqual(c.status,NOTICE)
 def test_stale_callback_cannot_expire_newer_turn(self):
  c=make();r1=send(c,SOURCE);r2=send(c,SOURCE)
  c.clock=lambda:99.;old=c.status
  self.assertFalse(c.model_result(r1,'{"v":"none","ops":[]}'))
  self.assertEqual(c.status,old);self.assertIs(c.model_request,r2)
  self.assertTrue(c.expire_model());self.assertIn('timed out',c.status)
 def test_false_payload_cannot_revive_after_partial_erased(self):
  c=make(False,True);q=send(c,'Draw a box labeled CPU.');base=snap(c.board)
  c.receive(VoiceEvent(17,'partial',2,'Dr'));c.receive(VoiceEvent(17,'partial',2,''))
  before=c.status;c.model_result(q,'{"v":"plan","ops":["BOX RAM"]}')
  self.assertEqual(c.status,before);self.clean(c,base)
 def test_no_label_question_legacy_edit_on_whole_turn(self):
  from drawvoice.planner_contract import PlannerDecision
  c=make(False);r=send(c,'Draw a box');base=snap(c.board)
  with patch('drawvoice.planner_contract.resolve_response',return_value=PlannerDecision('clarify',None,'old dialog',missing_label_kind='box')):
   self.assertFalse(c.model_result(r,'{}'))
  self.assertIsNone(c.exact_label_prompt);self.assertEqual(c.status,NOTICE)
  self.assertIsNone(c.open_exact_label_field(object()));self.assertFalse(c.submit_exact_label(object(),'Cache'));self.clean(c,base)
if __name__=='__main__':unittest.main()
