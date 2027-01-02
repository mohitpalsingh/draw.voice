"""Tests only the public software lane, never the native focus safeguards."""
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import subprocess
import sys
import unittest

HERE = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location('probe',HERE/'m6_background_lane.py')
probe = importlib.util.module_from_spec(spec)
spec.loader.exec_module(probe)
REPO = Path(os.getenv('M6_BACKGROUND_TEST_REPO', HERE.parent)).resolve()


class BackgroundLane(unittest.TestCase):
    def test_no_desktop_or_tty_dependency(self):
        env = dict(os.environ, M6_PUBLIC_NATIVE_SCOUT='1', DRAWVOICE_TEST_M6_PRIVATE_NATIVE='1')
        env.pop('DISPLAY',None)
        r = subprocess.run([sys.executable, '-I','-S','-B', str(HERE/'m6_background_lane.py'),
                            '--repo', str(REPO), '--profile','smoke'],
                           env=env, stdin=subprocess.DEVNULL, start_new_session=True,
                           capture_output=True,text=True,timeout=20)
        self.assertEqual(r.returncode,0,r.stdout+r.stderr)
        events = [json.loads(x) for x in r.stdout.splitlines()]
        self.assertEqual([e['event'] for e in events],['start','cell','end'])
        self.assertEqual(events[0]['provenance'],events[-1]['provenance'])
        self.assertEqual(events[0]['provenance']['test_launcher_sha256'],
                         hashlib.sha256((HERE/'m6_background_lane.py').read_bytes()).hexdigest())
        self.assertIn('native_matrix.py',events[0]['provenance']['public_support_sha256'])
        for e in events:
            self.assertEqual(e['lane'],'public-injected-structural-only')
            self.assertTrue(all(e[k] is False for k in probe.NON_CREDIT))
        self.assertEqual((events[2]['passed'],events[2]['failed'],events[2]['unrun']),(1,0,0))

    def test_refuses_ambient_foreground_observation_and_input_routes(self):
        # No access to app activation/focus in this lane. Do not manufacture an
        # actual OS blur event or claim this simulates the stock app deactivating.
        for event,args in (('import',('AppKit',)),('import',('Quartz.CoreGraphics',)),
                           ('ctypes.dlopen',('/System/Library/Frameworks/AppKit.framework/AppKit',)),
                           ('subprocess.Popen',('open',)),('os.system',('osascript',)),
                           ('socket.connect',('not-connected',))):
            with self.subTest(event=event), self.assertRaises(RuntimeError):
                probe.no_interaction(event,args)

    def score(self):
        return {'kind':'injected-controller-geometry-only','channel':'typed','size':(800,450),
                'failure':None,'recovery':dict.fromkeys(('undo','roundtrip','svg'),True),
                'score':{'design':'sample','script':'forward','topology_only':False,'scheduled':1,'public_graph_exact':True,
                         'first_nonpass':None,'unrun':0,'turns':[{'turn':1,'status':'exact','exact':True,'errors':[]}]}}
    def check(self,r):
        return probe.qualified_structural(r,'sample','forward','typed',(800,450),1)
    def test_rejects_partial_or_incorrect_results(self):
        self.assertTrue(self.check(self.score()))
        for path,val in ((('failure',),{'phase':'not-finished'}),(('kind',),'real-model'),
                         (('score','first_nonpass'),1),(('score','turns'),[]),(('score','unrun'),1),
                         (('score','public_graph_exact'),False),(('recovery','roundtrip'),False),
                         (('recovery','svg'),1),(('channel',),'injected_final'),(('size',),(1280,720)),
                         (('score','design'),'wrong'),(('score','script'),'alternate'),
                         (('score','turns',0,'turn'),True),(('score','turns',0,'status'),'failed'),
                         (('score','topology_only'),True),(('score','turns',0,'errors'),['missing-arrow'])):
            r=self.score(); section=r
            for elem in path[:-1]:section=section[elem]
            section[path[-1]]=val
            with self.subTest(path=path,val=val):self.assertFalse(self.check(r))

    def test_matrix_rejects_missing_duplicate_replaced_or_reordered(self):
        rows = [(d,v,c,z) for d in ('youtube','uber','vllm','ray','netflix','stripe')
                for v in ('forward','alternate') for c in ('typed','injected_final')
                for z in ((800,450),(1280,720))]
        probe.check_matrix(rows)
        for bad in (rows[:-1], rows[:-1]+rows[:1], list(reversed(rows)),
                    rows+[rows[0]], rows[:-1]+[('unknown',*rows[-1][1:])]):
            with self.assertRaises(RuntimeError):probe.check_matrix(bad)

    def test_exception_or_interrupt_never_report_false_completion(self):
        one=({'id':'sample','scripts':{'forward':['one']}},'forward','typed',(800,450))
        plan=[one,one]
        for fault in (ValueError('stopped'),KeyboardInterrupt()):
            records=[]
            def fail(*a,**kw):raise fault
            def save(kind,**kw):records.append((kind,kw))
            if isinstance(fault,KeyboardInterrupt):
                with self.assertRaises(KeyboardInterrupt):probe.run_plan(plan,'test',fail,lambda:'one',save)
                self.assertEqual([row[0] for row in records], ['start'])
            else:
                self.assertEqual(probe.run_plan(plan,'test',fail,lambda:'one',save),1)
                self.assertEqual([row[0] for row in records],['start','cell','end'])
                self.assertEqual([records[-1][1][k] for k in ('passed','failed','unrun')],[0,1,1])
        pins=iter(['first','different']); records=[]
        with self.assertRaises(RuntimeError):
            probe.run_plan([one],'test',lambda *a,**kw:self.score(),lambda:next(pins),save)
        self.assertNotIn('end',[r[0] for r in records])

    def test_refuses_native_or_private_profile(self):
        for prof in ('native','private','holdout'):
            r = subprocess.run([sys.executable,'-I','-S','-B',str(HERE/'m6_background_lane.py'),
                                 '--profile',prof],capture_output=True,text=True,timeout=10)
            self.assertNotEqual(r.returncode,0)
            self.assertNotIn('"passed":',r.stdout)


if __name__ == '__main__':
    unittest.main()
