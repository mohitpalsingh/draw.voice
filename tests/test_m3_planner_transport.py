"""Exercise the subprocess protocol using an inert test worker, never NPU or speech."""
import contextlib
import json
from pathlib import Path
import sys
import tempfile
import threading
import time
import unittest
from unittest.mock import patch

from drawvoice.board import Board, Rejected
from drawvoice.planner import LocalPlanner
from drawvoice.planner_contract import Binding, make_gemma_request


class Transport(unittest.TestCase):
    def setUp(self):
        self.cleanup=contextlib.ExitStack()
        self.addCleanup(self.cleanup.close)
        self.dir=Path(self.cleanup.enter_context(tempfile.TemporaryDirectory()))
        self.script=self.dir/"fixture.py"
        self.check=self.dir/"fixture-mode"
        self.check.write_text("normal")
        self.script.write_text('''import json,sys,time
from pathlib import Path
mode=Path(sys.argv[1]).read_text()
if mode=="slowstart": time.sleep(.5)
print('{"ready":true}',flush=True)
for line in sys.stdin:
    if mode=="crash": break
    if mode in ("slow","slowstart"): time.sleep(.5)
    if mode=="malformed": print("oops",flush=True); continue
    wire=json.loads(line)
    print(json.dumps({"text":json.dumps({"command":"NONE"}),"metrics":{"fake_verified":True},"request_id":wire["request_id"]}), flush=True)
''')
        for target,value in [("drawvoice.planner._WORKER",self.script),
                             ("drawvoice.planner.platform.system",lambda:"Darwin"),
                             ("drawvoice.planner.platform.machine",lambda:"arm64"),
                             ("drawvoice.planner.require_admission",lambda _: {})]:
            self.cleanup.enter_context(patch(target,value))
        self.p=LocalPlanner(sys.executable,self.check,self.dir)
        self.addCleanup(self.p.close)
        self.req=make_gemma_request("Draw cache",Board(),Binding("doc",None,1,0,0))

    def test_one_request_from_ready_worker(self):
        self.p.start()
        self.assertTrue(self.p.ready)
        self.assertEqual({"command":"NONE"},json.loads(self.p.infer(self.req)))
        self.assertTrue(self.p.ready)
        self.assertTrue(self.p.last_metrics["fake_verified"])
        self.assertGreater(self.p.last_metrics["host_inference_s"],0)

    def test_timeout_and_process_failure_never_retry(self):
        for mode in ("slow","malformed","crash"):
            with self.subTest(mode=mode):
                self.check.write_text(mode)
                p=LocalPlanner(sys.executable,self.check,self.dir)
                try:
                    p.start()
                    with self.assertRaises(Rejected):p.infer(self.req,timeout=.03)
                    self.assertEqual(p.state,"failed"); self.assertIsNone(p.pid)
                    with self.assertRaisesRegex(Rejected,"not ready"):p.infer(self.req)
                finally:p.close()

    def test_superseded_request_and_busy_worker_fail_without_blocking(self):
        self.check.write_text("slow")
        self.p.start()
        result=[]
        def call():
            try: result.append(self.p.infer(self.req))
            except Rejected: result.append("cancelled")
        t=threading.Thread(target=call); t.start()
        deadline=time.monotonic()+1
        while self.p.state!="busy" and time.monotonic()<deadline:time.sleep(.001)
        with self.assertRaisesRegex(Rejected,"not ready"):self.p.infer(self.req)
        self.p.cancel()
        t.join(timeout=1)
        self.assertEqual(result,["cancelled"])
        self.assertFalse(self.p.ready)

    def test_cancelling_prewarm_does_not_publish_late_ready(self):
        self.check.write_text("slowstart")
        errors=[]
        def start():
            try:self.p.start()
            except Rejected as e:errors.append(str(e))
        t=threading.Thread(target=start); t.start()
        deadline=time.monotonic()+1
        while self.p.pid is None and time.monotonic()<deadline:time.sleep(.001)
        self.p.cancel(); t.join(timeout=1)
        self.assertTrue(errors)
        self.assertFalse(self.p.ready)
