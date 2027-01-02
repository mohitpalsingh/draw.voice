"""Detached controller proof; actual app pump/submit methods with inert view."""
import ast
import json
import queue
import sys
from unittest.mock import patch
from pathlib import Path
from types import SimpleNamespace, MethodType
import unittest
from drawvoice.app import _runtime_controller, options
from drawvoice.controller import Controller
from drawvoice.board import Board
from drawvoice.planner_contract import messages
from drawvoice.planner_contract import PROMPT_BYTES
from drawvoice.voice import VoiceEvent

def packet(*ops,v='plan'):return json.dumps({'v':v,'ops':ops})

def view(c):
    f=Path(__file__).resolve().parents[1]/'drawvoice/app.py'
    names=('_clear_approval','busy_for_host','fence_unseen_draft','file_action','on_deactivate','pump','stop',
           'submit','sync_mic','take_endpoint_results','tick')
    canvas=next(n for n in ast.walk(ast.parse(f.read_text())) if isinstance(n,ast.ClassDef) and n.name=="Canvas")
    methods=[node for node in canvas.body if isinstance(node,ast.FunctionDef)
             and node.name in names and node.args.args[0].arg=='self']
    assert sorted(m.name for m in methods)==list(names)
    s=SimpleNamespace(draft='',endpoint_job=None,worker_notice=None,input_rejected=False,review_turn=None,
                      owned_export_panel=False,focus_generation=0,
                      focused=True,capture=True,ptt_finishing=False,ptt_deadline=None,gesture=None)
    s.voice_events=[]
    s.endpoint_result=queue.SimpleQueue()
    def poll():
        pending=s.voice_events[:];s.voice_events.clear();return pending
    def fake_pump():
        s.results.append(c.route(c.advance(),worker_ready=True))
    endpoint=SimpleNamespace(pump=fake_pump,deliver=lambda receipt,frame:c.model_result(*receipt),
                             receive_while_busy=c.receive,voice=lambda event,frame:c.receive(event))
    ns={'ctl':c,'voice':SimpleNamespace(poll=poll,stop=lambda:None),'endpoint':endpoint,
        'endpoint_result':s.endpoint_result,'result':queue.SimpleQueue(),'observe_frame':lambda _:None,'queue':queue,'planner':None,'Path':Path}
    exec(compile(ast.Module(body=methods,type_ignores=[]),str(f),'exec'),ns)
    for name in names:setattr(s,name,MethodType(ns[name],s))
    s.results=[];s.painted=[];s.enqueue_endpoint=lambda _:None
    s.dispatch=lambda job:s.results.append(c.route(job,worker_ready=True))
    s.refresh_strip=lambda:None
    s.refresh_selection=lambda:None
    s.refresh_reveal=lambda:None
    s.draw_idle_frame=lambda:s.painted.append((c.status,s.draft))
    return s

def make_review():
    c=_runtime_controller(options(['--review-voice'])); c.clock=lambda:1.
    c.begin(91); c.receive(VoiceEvent(91,'ready'))
    return c,view(c)

def final(c,v,seq,s):
    c.receive(VoiceEvent(91,'final',seq,s));v.pump()

class Entrypoint(unittest.TestCase):
 def test_first_review_keeps_edited_draft_and_newest_asr_waits(self):
    c,v=make_review()
    final(c,v,1,'Draw a box labeled CPU.')
    original=c.review
    self.assertEqual(v.draft,'Draw a box labeled CPU.')
    c.description_draft_started();v.draft='  Draw a box labeled Cache.  '
    final(c,v,2,'Draw a box labeled RAM.')
    final(c,v,3,'Draw a box labeled Router.')
    self.assertIs(c.review,original);self.assertEqual(v.draft,'  Draw a box labeled Cache.  ')
    v.submit()
    q=v.results[-1];self.assertIsNotNone(q)
    self.assertEqual(q.transcript,'  Draw a box labeled Cache.  ')
    v.pump();self.assertIsNone(c.review)
    self.assertTrue(c.model_result(q,packet('BOX Cache')));v.pump();self.assertIsNone(c.review)
    self.assertTrue(c.ack(c.staged[0]));v.pump()
    self.assertEqual(v.draft,'Draw a box labeled Router.')
    v.submit();self.assertEqual(v.results[-1].transcript,'Draw a box labeled Router.')
 def test_invalid_finals_dont_replace_or_retime_first_review(self):
    for invalid in ('', ' '*5, 'x'*501, None):
     with self.subTest(invalid=invalid):
      c,v=make_review();c.clock=lambda:1.
      final(c,v,1,'Draw a box labeled CPU.')
      first=c.review
      v.draft='Draw a box labeled Cache.'; c.description_draft_started()
      final(c,v,2,invalid)
      self.assertIs(c.review,first);self.assertEqual(v.draft,'Draw a box labeled Cache.')
      c.clock=lambda:30.;v.submit()
      self.assertEqual(v.results[-1].transcript,'Draw a box labeled Cache.')
      self.assertTrue(c.model_result(v.results[-1],packet('BOX Cache')))
 def test_review_miss_preserves_newest_second_review_and_stop_fences(self):
    c,v=make_review()
    final(c,v,1,'Draw a box labeled CPU.');final(c,v,2,'Draw a box labeled RAM.')
    v.submit();q=v.results[-1]
    self.assertFalse(c.model_result(q,packet(v='none')))
    self.assertTrue(c.showing_repeat_notice);v.pump();self.assertEqual(v.draft,'Draw a box labeled RAM.')
    v.submit();q=v.results[-1]
    final(c,v,3,'Draw a box labeled Cache.')
    self.assertFalse(c.model_result(q,packet('BOX RAM')));self.assertIsNone(c.staged)
    c.cancel();v.pump();self.assertIsNone(c.review);self.assertFalse(c.pending)
 def test_approved_export_uses_modal_before_held_review(self):
    for outcome in ('cancel','accept','revoked'):
     with self.subTest(outcome=outcome):
      c,v=make_review();final(c,v,1,'export svg');final(c,v,2,'Draw a box labeled RAM.')
      v.submit();q=v.results[-1];self.assertFalse(c.model_result(q,packet('CONTROL EXPORT')))
      p=c.reviewable_proposal();self.assertIsNotNone(p);v.pump()
      c.proposal_presented(p);self.assertTrue(c.approve_proposal(p))
      v.pump();self.assertIsNone(c.review);self.assertEqual(v.draft,'')
      # These are actual tick/file_action/busy/stop/deactivate bodies; fake only AppKit.
      names=[];chosen=[]
      def modal():
        self.assertTrue(v.owned_export_panel)
        self.assertIsNone(c.review);self.assertIsNone(c.session)
        v.on_deactivate()
        if outcome=='revoked':c.cancel()
        return 0 if outcome=='cancel' else 1
      panel=SimpleNamespace(setNameFieldStringValue_=names.append,runModal=modal,
                            URL=lambda:SimpleNamespace(path=lambda:'/no-file-written.svg'))
      appkit=SimpleNamespace(NSSavePanel=SimpleNamespace(savePanel=lambda:panel),NSOpenPanel=None,
                            NSModalResponseOK=1,NSAlert=None,NSAlertSecondButtonReturn=1)
      v.file_chosen=lambda action,path:chosen.append((action,path))
      v.voice_events.append(VoiceEvent(91,'final',3,'Draw a box labeled Router.'))
      with patch.dict(sys.modules,{'AppKit':appkit}):v.tick()
      self.assertFalse(c.request_export);self.assertEqual(names,['diagram.svg'])
      self.assertEqual(chosen,[('export',Path('/no-file-written.svg'))] if outcome=='accept' else [])
      if outcome != 'revoked':
        self.assertEqual(v.draft,'Draw a box labeled RAM.')
        self.assertEqual(c.review.source,'voice')
        self.assertIsNone(c.model_request)
        v.submit();self.assertEqual(v.results[-1].transcript,'Draw a box labeled RAM.')
      else:self.assertIsNone(c.review)
 def test_dropped_final_keeps_edited_first_but_fences_buffered_audio(self):
    for after_return in (False,True):
     with self.subTest(after_return=after_return):
      c,v=make_review();final(c,v,1,'Draw a box labeled CPU.');final(c,v,2,'Draw a box labeled RAM.')
      visited=c.review;v.draft='Draw a box labeled Cache.'
      c.description_draft_started()
      if after_return:v.submit();q=v.results[-1]
      v.voice_events.append(VoiceEvent(91,'turn_dropped',3))
      v.tick()
      self.assertEqual(c.last_final,3)
      if after_return:
        self.assertFalse(c.model_result(q,packet('BOX Cache')));self.assertIsNone(c.review)
      else:
        self.assertIs(c.review,visited);self.assertEqual(v.draft,'Draw a box labeled Cache.')
        v.submit();q=v.results[-1]
        self.assertEqual(q.transcript,'Draw a box labeled Cache.')
        self.assertTrue(c.model_result(q,packet('BOX Cache')));self.assertTrue(c.ack(c.staged[0]))
      v.pump();self.assertIsNone(c.review);self.assertFalse(c.pending);self.assertIsNone(c.staged)
 def test_terminal_repeat_paints_alongside_held_review_and_does_not_leak(self):
    c,v=make_review();final(c,v,1,'Draw a box labeled CPU.');final(c,v,2,'Draw a box labeled RAM.')
    v.submit();q=v.results[-1]
    job=SimpleNamespace(request=q);v.endpoint_job=job
    v.endpoint_result.put((job,(q,packet(v='none'),None),False))
    v.tick()
    status,draft=v.painted[-1]
    self.assertIn('Please repeat that.',status)
    self.assertEqual(draft,'Draw a box labeled RAM.')
    self.assertIsNone(c.model_request)
    v.submit();q=v.results[-1]
    self.assertNotIn('Please repeat that.',c.status)
    self.assertEqual(q.transcript,'Draw a box labeled RAM.')
 def test_default_gemma_only_and_history_noop(self):
    for describe in (False,True):
     c=Controller(clock=lambda:1.)
     c.set_architecture(describe)
     self.assertTrue(c.submit('Undo'));q=c.route(c.advance(),worker_ready=True)
     self.assertIsNotNone(q);self.assertEqual(q.transcript,'Undo')
     status=c.status
     self.assertFalse(c.undo_from_ui());self.assertFalse(c.redo_from_ui())
     self.assertIs(c.model_request,q);self.assertEqual(c.status,status)
     c.model_result(q,packet('CONTROL UNDO') if not describe else packet(v='none'))
     p=c.reviewable_proposal()
     if not describe:
      self.assertIsNotNone(p);self.assertFalse(c.undo_from_ui());self.assertFalse(c.redo_from_ui())
      self.assertIs(c.reviewable_proposal(),p)
     c.cancel()
     self.assertFalse(c.undo_from_ui());self.assertEqual(c.status,'Nothing to undo.')
     self.assertFalse(c.redo_from_ui());self.assertEqual(c.status,'Nothing to redo.')
     self.assertFalse(c.model_result(q,packet('BOX Cache')))
 def test_cjk_previously_valid_and_exact_admission_edge(self):
    # A legal serialized context can contain 80-character Unicode labels.
    # This is a prompt byte-budget test, not a request to render those labels.
    b=Board();b.apply({'revision':0,'ops':[dict(op='add',kind='box',id=f'n{i+1}',label=f'Box {i+1}')
                                            for i in range(4)]})
    for i,x in enumerate('一二三四'): b.nodes[f'n{i+1}']['label']=x*80
    c=Controller(board=b,clock=lambda:1.)
    self.assertTrue(c.submit('Draw a box labeled CPU.'));q=c.route(c.advance(),worker_ready=True)
    self.assertIsNotNone(q);system,user=messages(q)
    self.assertEqual(user,'Draw a box labeled CPU.')
    spare=PROMPT_BYTES-len(system.encode())
    s='字'*(spare//3)+'x'*(spare%3)
    self.assertTrue(c.submit(s));q=c.route(c.advance(),worker_ready=True);self.assertIsNotNone(q)
    self.assertEqual(sum(len(v.encode()) for v in messages(q)),PROMPT_BYTES)
    self.assertTrue(c.submit(s+'x'))
    self.assertIsNone(c.route(c.advance(),worker_ready=True))
    self.assertIsNone(c.model_request);self.assertIsNone(c.staged)
