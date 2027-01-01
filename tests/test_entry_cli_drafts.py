"""Archived standalone CLI remains disabled; simulated approval is not OS evidence."""
import json
from pathlib import Path
import runpy
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
from drawvoice.controller import Controller
D=Path(__file__).resolve().parents[1]
CLI=runpy.run_path(str(D/'tests/offline_cli_draft.py'))
def packet(*ops,v='plan'):return json.dumps({'v':v,'ops':ops})
class Fake:
    ready=True
    def __init__(self,*responses):self.responses=iter(responses);self.requests=[]
    def infer(self,q,*,timeout):
        self.requests.append(q.transcript);return next(self.responses)
class Cli(unittest.TestCase):
 def test_declined_edit_never_leaks_or_enters_history(self):
    with TemporaryDirectory() as p:
     target=Path(p)/'test.svg';target.write_text('unchanged')
     c=Controller(clock=lambda:1.);f=Fake(packet('BOX CPU'),packet('BOX RAM'))
     viewed=[]
     def publish(path,_,full):
        self.assertEqual(path,target);viewed.append(full)
        self.assertFalse(c.board.nodes) # both previews are uncommitted
        self.assertEqual(path.read_text(),'unchanged')
        return len(viewed)==2
     result=CLI['run_client'](['Draw a box labeled CPU.\n','Draw a box labeled RAM.\n'],c,f,lambda _:True,publish,target,lambda _:None)
     self.assertEqual(result,1);self.assertIn('CPU',viewed[0]);self.assertNotIn('CPU',viewed[1])
     self.assertIn('RAM',target.read_text());self.assertNotIn('CPU',target.read_text())
     self.assertEqual([v['label'] for v in c.board.nodes.values()],['RAM'])
     undo=c.board.stage_undo();self.assertFalse(undo.nodes)
 def test_approved_stop_consumes_no_more_input(self):
    f=Fake(packet('CONTROL STOP'));c=Controller(clock=lambda:1.)
    def lines():
        yield 'stop'
        self.fail('Stop did not exit before reading another line')
    def forbid(*_):self.fail('Stop may not request publication or report a failure')
    self.assertEqual(CLI['run_client'](lines(),c,f,lambda _:True,forbid,Path('not-written.svg'),forbid),0)
    self.assertEqual(f.requests,['stop']);self.assertIsNone(c.staged);self.assertIsNone(c.reviewable_proposal())
 def test_stale_publication_never_writes(self):
    with TemporaryDirectory() as p:
     target=Path(p)/'test.svg';c=Controller(clock=lambda:1.);f=Fake(packet('BOX CPU'))
     def stale(*_):c.clock=lambda:7.;return True
     self.assertEqual(CLI['run_client'](['Draw a box labeled CPU.'],c,f,lambda _:True,stale,target,lambda _:None),1)
     self.assertFalse(target.exists());self.assertFalse(c.board.nodes)
 def test_export_stale_after_consent_never_writes(self):
    for revoke in (lambda c:c.cancel(),lambda c:setattr(c,'clock',lambda:99.)):
     with self.subTest(revoke=revoke),TemporaryDirectory() as p:
      target=Path(p)/'test.svg';c=Controller(clock=lambda:1.);f=Fake(packet('CONTROL EXPORT'))
      def publish(*_):revoke(c);return True
      self.assertEqual(CLI['run_client'](['export svg'],c,f,lambda _:True,publish,target,lambda _:None),1)
      self.assertFalse(target.exists())
 def test_io_failure_does_not_leave_edit_or_undo_history(self):
    with TemporaryDirectory() as p:
     target=Path(p)/'test.svg';target.write_text('original')
     c=Controller(clock=lambda:1.);f=Fake(packet('BOX CPU'))
     def lines():
      yield 'Draw a box labeled CPU.'
      self.fail('failed I/O did not stop session')
     with patch.dict(CLI['run_client'].__globals__,{'write_atomic':lambda *_:(_ for _ in ()).throw(OSError('fake'))}):
      self.assertEqual(CLI['run_client'](lines(),c,f,lambda _:True,lambda *_:True,target,lambda _:None),2)
     self.assertEqual(target.read_text(),'original')
     self.assertFalse(c.board.nodes);self.assertIsNone(c.board.stage_undo());self.assertIsNone(c.staged)
     self.assertEqual(c.board.revision,0)
