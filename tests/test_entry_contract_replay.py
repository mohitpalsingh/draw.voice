"""Model-free contract replay. Frozen M4 inputs are unchanged, with injected replies."""
from hashlib import sha256
import json
from pathlib import Path
from unittest import TestCase
from unittest.mock import patch

from drawvoice.app import _runtime_controller, options
from drawvoice.board import Board, LayoutRejected
from drawvoice.controller import UNRECOGNIZED_REQUEST
from drawvoice.model_authority import compile_plan
from drawvoice.voice import VoiceEvent

def packet(*ops, v="plan"):
    return json.dumps(dict(v=v, ops=ops), ensure_ascii=False)

def request(c, text, *, speech=False):
    if speech:
        c.receive(VoiceEvent(c.session, 'final', c.last_final+1, text))
    else:
        assert c.submit(text)
    q=c.route(c.advance(), worker_ready=True)
    assert q is not None and q.transcript == text
    return q

def setup(*labels, speech=False, describe=False):
    c=_runtime_controller(options([]))
    c.clock=lambda:0.
    if labels:
        c.board.apply(dict(revision=0,ops=[
            dict(op='add',id=f'n{i+1}',kind='box',label=label) for i,label in enumerate(labels)]))
    c.set_architecture(describe)
    if speech:
        c.begin(51);c.receive(VoiceEvent(51,'ready'))
    return c

class Replay(TestCase):
 def test_all_exact_m4_fixture_texts_in_both_injected_routes(self):
    f=Path(__file__).parent/'fixtures'/'m4-domain-boxes-v1.json'
    self.assertEqual(sha256(f.read_bytes()).hexdigest(),'3c0cf77f72c236da7bd3ecf5b53277f44c18673709fce0e3b1f13caad0e706b1')
    rows=json.loads(f.read_text())['rows']
    self.assertEqual(len(rows),67)
    for speech in (False,True):
     for row in rows:
      with self.subTest(speech=speech,text=row['text']):
       c=setup(speech=speech)
       q=request(c,row['text'],speech=speech)
       self.assertTrue(c.model_result(q,packet(*row['ops'])))
       self.assertFalse(c.board.nodes)
       self.assertTrue(c.ack(c.staged[0]))
       self.assertEqual([n['label'] for n in c.board.nodes.values()],[row['ops'][0][4:]])
       self.assertTrue(c.undo_from_ui());self.assertTrue(c.ack(c.staged[0]))
       self.assertFalse(c.board.nodes);self.assertFalse(c.board.edges)
 def test_latest_scoped_voice_turn_supersedes_instead_of_publishing_old(self):
    c=setup(speech=True)
    one=request(c,'Draw a box labeled CPU.',speech=True)
    two=request(c,'Draw a box labeled RAM.',speech=True)
    self.assertFalse(c.model_result(one,packet('BOX CPU')))
    self.assertTrue(c.model_result(two,packet('BOX RAM')))
    self.assertTrue(c.ack(c.staged[0]))
    self.assertEqual([n['label'] for n in c.board.nodes.values()],['RAM'])
 def test_busy_queue_bounds_replay_with_a_valid_positive(self):
    for speech in (False,True):
     c=setup(speech=speech)
     old=request(c,'Draw a box labeled CPU.',speech=speech)
     for when,name in ((.25,'Cache'),(.50,'RAM')):
      c.clock=lambda w=when:w
      text=f'Draw a box labeled {name}.'
      if speech:c.receive(VoiceEvent(c.session,'final',c.last_final+1,text))
      else:self.assertTrue(c.submit(text))
     c.clock=lambda:3.8
     self.assertEqual(len(c.pending),1)
     q=c.route(c.advance(),worker_ready=True)
     self.assertEqual(c.model_deadline(q),4.5)
     self.assertFalse(c.model_result(old,packet('BOX CPU')))
     self.assertTrue(c.model_result(q,packet('BOX RAM')))
     self.assertTrue(c.ack(c.staged[0]))
     self.assertEqual([n['label'] for n in c.board.nodes.values()],['RAM'])
 def test_three_repair_deadline_and_no_alias_leak_for_supported_box(self):
    c=setup()
    q1=request(c,'Draw a box labeled CPU.')
    c.clock=lambda:1.9
    self.assertFalse(c.model_result(q1,packet('BOX Cache','CONNECT $1 -> $3')))
    q2=c.take_model_retry()
    self.assertEqual(q2.board_key,q1.board_key)
    self.assertIn('forward-alias',q2.repair_data)
    c.clock=lambda:3.7
    self.assertFalse(c.model_result(q2,packet('CONNECT Cache -> CPU')))
    q3=c.take_model_retry()
    self.assertIn('unknown-reference',q3.repair_data)
    self.assertEqual(q3.attempt,3);self.assertEqual(c.model_deadline(q3),4.)
    c.clock=lambda:3.9
    self.assertTrue(c.model_result(q3,packet('BOX CPU')))
    tok, candidate,_=c.staged
    self.assertEqual([n['label'] for n in candidate.nodes.values()],['CPU'])
    c.clock=lambda:4.
    self.assertFalse(c.ack(tok));self.assertFalse(c.board.nodes);self.assertFalse(c.board.history)
    self.assertIsNone(c.take_model_retry())
 def test_same_id_mapping_in_model_compiler_without_automatic_batch_authority(self):
    c=setup('API Gateway')
    named=packet('BOX Event Bus','BOX Object Storage','CONNECT Event Bus -> Object Storage')
    aliases=packet('BOX Event Bus','BOX Object Storage','CONNECT $1 -> $2')
    self.assertEqual(compile_plan(named,c.board).document,compile_plan(aliases,c.board).document)
    before=c.board.snapshot()
    q=request(c,'Build something interesting.')
    self.assertFalse(c.model_result(q,aliases))
    self.assertIsNone(c.staged);self.assertIsNone(c.reviewable_proposal())
    self.assertEqual(before,c.board.snapshot())
 def test_structural_proposal_does_not_show_until_fit_without_board_stage(self):
    c=setup('API Gateway','CPU','RAM','DNS Resolver','Event Bus','Object Storage','Database',describe=True)
    before=c.board.snapshot()
    q=request(c,'API Gateway sends requests to Cache.')
    # Placement now wraps safely, so seven boxes no longer imply a full
    # board. Inject the real geometry refusal at the preflight boundary to
    # retain the no-stage/no-preview contract. Real overflow is tested in M6.
    with patch.object(Board,'stage',side_effect=AssertionError('Must not stage before approval.')), \
         patch.object(Board,'validate_transaction',side_effect=LayoutRejected('full')) as preflight:
     for _ in range(3):
      self.assertFalse(c.model_result(q,packet('BOX Cache','CONNECT API Gateway -> $1')))
      self.assertIsNone(c.reviewable_proposal());self.assertIsNone(c.staged)
      q=c.take_model_retry()
      if q:self.assertIn('layout-fit',q.repair_data)
    self.assertEqual(preflight.call_count,3)
    self.assertIsNone(q);self.assertTrue(c.status.startswith(UNRECOGNIZED_REQUEST))
    self.assertIn('could not fit',c.status)
    self.assertEqual(before,c.board.snapshot())
 def test_existing_default_box_is_an_exact_handle_with_review(self):
    for op,text in (('CONNECT Box -> Box 1','Connect Box to Box 1.'),
                    ('RENAME Box 1 : RAM','Rename Box 1 to RAM.')):
     for speech in (False,True):
      c=setup(speech=speech)
      for name in ('Box','Box 1'):
       q=request(c,'Draw a box.',speech=speech)
       self.assertTrue(c.model_result(q,packet('BOX @')))
       self.assertTrue(c.ack(c.staged[0]))
       self.assertIn(name,[o['label'] for o in c.board.nodes.values()])
      q=request(c,text,speech=speech)
      self.assertFalse(c.model_result(q,packet(op)))
      review=c.reviewable_proposal();self.assertIsNotNone(review)
      self.assertIsNone(c.staged)
      self.assertFalse(c.approve_proposal(review));c.proposal_presented(review)
      self.assertTrue(c.approve_proposal(review));self.assertTrue(c.ack(c.staged[0]))
      if op.startswith('CONNECT'):
       self.assertEqual((c.board.edges['e1']['from'],c.board.edges['e1']['to']),('n1','n2'))
      else:self.assertEqual(c.board.nodes['n2']['label'],'RAM')
 def test_default_handle_mismatch_duplicate_and_lookalike_are_not_witnessed(self):
    for fixtures,text,wire in (
       (('Box','Box 1'),'Connect Box to Box 1.','CONNECT Box 1 -> Box'),
       (('Box','Box 1'),'Connect Box to Box 1.','CONNECT Box -> Box 1 : Memory'),
       (('Boxx','Box 1'),'Connect Box to Box 1.','CONNECT Boxx -> Box 1'),
       (('Box','Box 1'),'Connect Box to Box one.','CONNECT Box -> Box 1'),
       (('Box','Box 1'),'Rename Box 1 to RAM.','RENAME Box : RAM')):
      c=setup(*fixtures);q=request(c,text)
      self.assertFalse(c.model_result(q,packet(wire)))
      self.assertIsNone(c.staged);self.assertIsNone(c.reviewable_proposal())
    c=setup('Box','RAM')
    c.board.nodes['n9']=dict(c.board.nodes['n1'],x=3)
    q=request(c,'Connect Box to RAM.')
    self.assertFalse(c.model_result(q,packet('CONNECT Box -> RAM')))
    self.assertIn('unique visible label',c.status)
    self.assertIsNone(c.staged);self.assertIsNone(c.reviewable_proposal())
 def test_normalization_never_previews_ambiguous_locator(self):
    def add(c,ident,source,target,label='',heads='end'):
     c.board.apply(dict(revision=c.board.revision,ops=[
         dict(op='connect',id=ident,**{'from':source,'to':target},label=label,heads=heads)]))
    for mode in ('parallel','reverse','duplicate-node','coincident-node','duplicate-arrow-label','two-headed'):
     with self.subTest(mode=mode):
      c=setup('CPU','RAM','Cache')
      add(c,'e1','n1','n2',heads='both' if mode=='two-headed' else 'end')
      if mode=='parallel':add(c,'e2','n1','n2','Bus')
      if mode=='reverse':add(c,'e2','n2','n1','Bus')
      if mode=='duplicate-node':c.board.nodes['n3']['label']='cpu'
      if mode=='coincident-node':c.board.nodes['n3']['x']=c.board.nodes['n1']['x']
      if mode=='duplicate-arrow-label':
       add(c,'e2','n1','n3','Bus');add(c,'e3','n3','n2','Bus')
      before=c.board.snapshot();q=request(c,'normalize labels')
      self.assertFalse(c.model_result(q,packet('CONTROL NORMALIZE')))
      self.assertIsNone(c.staged);self.assertIsNone(c.reviewable_proposal())
      self.assertEqual(before,c.board.snapshot())
