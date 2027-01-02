"""The production dispatch path with an inert, correlated Gemma transport."""
import contextlib
import io
import json
import os
import py_compile
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
from unittest.mock import patch
import unittest

from drawvoice.app import options
from drawvoice.controller import Controller
from drawvoice.endpoint_canvas import panel_for
from drawvoice.gemma_wire import (AUTHORED_SYMBOLIC_CONNECT_KIND, EXACT_EXISTING_CONNECT_KIND,
                                  GEMMA_COMMAND_KIND, check_worker_message, exact_existing_literals)
from drawvoice.voice import VoiceEvent
from drawvoice.planner import LocalPlanner
from drawvoice import npu_worker
from drawvoice.runtime_watchdog import _ChildObservation
from endpoint_dispatch import EndpointDispatch
from endpoint_entry import Frame


class InertWorker:
    ready = True
    def __init__(self):
        self.calls = []
        self.reply = None
    def endpoint_epoch(self):
        return 1
    def publish_if_current(self, epoch, callback):
        return bool(self.ready and epoch==self.endpoint_epoch() and callback())
    def _infer_endpoint(self, payload, *, epoch, deadline, admit, write_gate):
        check_worker_message(payload)
        assert epoch == 1 and admit()
        write_gate(lambda: None)
        self.calls.append(payload)
        return json.dumps({"CONNECT": self.reply})
    def infer(self, request, *, timeout):
        self.calls.append(request)
        return '{"v":"none","ops":[]}'


def frame(seq):
    return Frame(11, 1, seq, True, (11, 12))


def setup(*labels):
    c = Controller(clock=lambda: 0.)
    if labels:
        c.board.apply({"revision": 0, "ops": [
            {"op": "add", "id": f"n{i}", "kind": "box", "label": name}
            for i, name in enumerate(labels, 1)]})
    c.set_architecture(True)
    c.begin(42)
    c.receive(VoiceEvent(42, "ready"))
    w = InertWorker()
    return c, w, EndpointDispatch(c, w)


class SingleRuntime(unittest.TestCase):
    def test_backend_overrides_are_not_command_line_options(self):
        for flag in ("--model", "--npu-python", "--cache", "--backend", "--profile"):
            with self.subTest(flag=flag), contextlib.redirect_stderr(io.StringIO()):
                with self.assertRaises(SystemExit):
                    options([flag, "other"])
        self.assertEqual(options([]).size, "1280x720")

    def test_one_worker_call_then_owned_choice_approval_and_undo(self):
        for source_ambiguous in (True, False):
            with self.subTest(source_ambiguous=source_ambiguous):
                c,w,d=setup("Shard North", "Shard South", "Router")
                original=("Shard sends requests to Router." if source_ambiguous else
                          "Router sends requests to Shard.")
                w.reply=["Shard","Router"] if source_ambiguous else ["Router","Shard"]
                before=c.board.snapshot()
                job=d.voice(VoiceEvent(42,"final",1,original),frame(1))
                self.assertIsNotNone(job)
                receipt=d.execute(job)
                rows=d.deliver(receipt,frame(2))
                self.assertTrue(rows)
                self.assertEqual([x["kind"] for x in w.calls],[AUTHORED_SYMBOLIC_CONNECT_KIND])
                self.assertEqual(c.board.snapshot(),before)
                panel=panel_for(d.entry,frame(3))
                self.assertIsNotNone(panel)
                ticket=d.entry.present(frame(3),panel.rows,panel.hits)
                role,ident,label,bounds=panel.hits[1]
                point=((bounds[0]+bounds[1])/2,(bounds[2]+bounds[3])/2)
                proposal=d.choose(ticket,frame(3),role,ident,label,point=point)
                self.assertIsNotNone(proposal)
                self.assertEqual(len(w.calls),1)
                self.assertEqual(c.board.snapshot(),before)
                self.assertFalse(d.entry.approve_arrow(proposal,frame(3)))
                self.assertTrue(d.entry.present_arrow(proposal,frame(4)))
                self.assertTrue(d.entry.approve_arrow(proposal,frame(4)))
                self.assertTrue(c.ack(c.staged[0]))
                edge=next(iter(c.board.edges.values()))
                self.assertEqual((edge["from"],edge["to"]),("n2","n3") if source_ambiguous else ("n3","n2"))
                self.assertTrue(c.undo_from_ui())
                self.assertTrue(c.ack(c.staged[0]))
                self.assertEqual(c.board.nodes,before["nodes"])
                self.assertEqual(c.board.edges,before["edges"])
                self.assertEqual(len(w.calls),1)

    def test_exact_existing_uses_same_worker_and_needs_approval(self):
        c,w,d=setup("Vector Buffer","Particle Tracker")
        text="Particle Tracker receives requests from Vector Buffer."
        w.reply=list(exact_existing_literals(text))
        before=c.board.snapshot()
        job=d.voice(VoiceEvent(42,"final",1,text),frame(1))
        self.assertIsNotNone(job)
        proposal=d.deliver(d.execute(job),frame(2))
        self.assertIsNotNone(proposal)
        self.assertEqual([x["kind"] for x in w.calls],[EXACT_EXISTING_CONNECT_KIND])
        self.assertEqual(c.board.snapshot(),before)
        self.assertTrue(d.entry.present_arrow(proposal,frame(3)))
        self.assertTrue(d.entry.approve_arrow(proposal,frame(3)))
        self.assertTrue(c.ack(c.staged[0]))
        edge=next(iter(c.board.edges.values()))
        self.assertEqual((edge["from"],edge["to"]),("n1","n2"))
        self.assertEqual(len(w.calls),1)

    def test_reversed_reply_and_stop_cannot_edit(self):
        for stop in (False,True):
            with self.subTest(stop=stop):
                c,w,d=setup("Shard North","Shard South","Router")
                w.reply=["Router","Shard"] if not stop else ["Shard","Router"]
                before=c.board.snapshot()
                job=d.voice(VoiceEvent(42,"final",1,"Shard sends requests to Router."),frame(1))
                receipt=d.execute(job)
                if stop:
                    d.stop()
                self.assertFalse(d.deliver(receipt,frame(2)))
                self.assertEqual(c.board.snapshot(),before)
                self.assertIsNone(c.staged)

    def test_worker_cannot_be_launched_directly_or_with_another_model(self):
        worker=Path(npu_worker.__file__)
        env={k:v for k,v in os.environ.items() if k!="DRAWVOICE_WORKER_FD"}
        for args in ([],["other-model","other-cache","1"]):
            with self.subTest(args=args):
                proc=subprocess.run([sys.executable,"-B",str(worker),*args],env=env,
                                    capture_output=True,text=True,timeout=5)
                self.assertNotEqual(proc.returncode,0)
                self.assertIn("draw.voice",proc.stderr) if not args else self.assertIn("no command-line options",proc.stderr)

    def test_worker_start_is_one_pinned_child(self):
        from types import SimpleNamespace
        import threading
        class Process:
            def __init__(self):
                self.stdin=io.BytesIO();self.stdout=io.BytesIO();self.stderr=None
                self.pid=99;self.dead=False;self.reaped=threading.Event()
            def poll(self):
                return 0 if self.dead else None
            def terminate(self):
                self.dead=True
            def wait(self,timeout=None):
                self.reaped.set();return 0
        proc=Process();launch=[]
        host={"physical_bytes":48<<30,"host_nonfile_proxy_bytes":20<<30,
              "host_headroom_proxy_bytes":28<<30,"swap_used_bytes":0,"pressure_level":1}
        def popen(argv,**kw):
            launch.append((argv,kw))
            proc.startup_fd=os.dup(kw["pass_fds"][0])
            self.addCleanup(os.close,proc.startup_fd)
            return proc
        with TemporaryDirectory() as tmp:
            model=Path(tmp)/"model";model.write_bytes(b"pinned")
            with patch("drawvoice.planner.model_paths",return_value=(Path(sys.executable),model,Path(tmp))), \
                 patch("drawvoice.planner.platform.system",return_value="Darwin"), \
                 patch("drawvoice.planner.platform.machine",return_value="arm64"), \
                 patch("drawvoice.planner.require_admission",return_value=host), \
                 patch("drawvoice.runtime_watchdog._host",return_value=host), \
                 patch("drawvoice.runtime_watchdog._child_identity",return_value=_ChildObservation((99,os.getpid(),"fake"),1<<30)), \
                 patch("drawvoice.planner.subprocess.Popen",side_effect=popen), \
                 patch.object(LocalPlanner,"_read",staticmethod(lambda p,q:q.put(b'{"ready":true}\n'))):
                planner=LocalPlanner()
                planner.start();planner.start()
                self.assertEqual(len(launch),1)
                self.assertEqual(len(launch[0][0]),7)
                self.assertEqual(launch[0][0][1:-1],
                                 ["-I","-B","-X","pycache_prefix=/dev/null","-u"])
                self.assertTrue(launch[0][0][-1].endswith("npu_worker.py"))
                self.assertNotIn("PYTHONPATH",launch[0][1]["env"])
                self.assertNotIn("DYLD_LIBRARY_PATH",launch[0][1]["env"])
                self.assertEqual(len(launch[0][1]["pass_fds"]),1)
                planner.close()
                self.assertTrue(proc.reaped.wait(2))

            # Exercise the actual stock argv's interpreter flags against
            # a timestamp pyc that still matches a changed source file.
            # Mimic npu_worker's isolated local import without the model.
            module=Path(tmp)/"cache_fixture.py"
            module.write_text('VALUE="old"\n')
            stamp=module.stat()
            cache=module.parent/"__pycache__"/f"cache_fixture.{sys.implementation.cache_tag}.pyc"
            py_compile.compile(str(module),cfile=str(cache),doraise=True,
                               invalidation_mode=py_compile.PycInvalidationMode.TIMESTAMP)
            module.write_text('VALUE="new"\n')
            os.utime(module,ns=(stamp.st_atime_ns,stamp.st_mtime_ns))
            self.assertEqual((module.stat().st_size,module.stat().st_mtime_ns),
                             (stamp.st_size,stamp.st_mtime_ns))
            code=f"import sys;sys.path.insert(0,{tmp!r});import cache_fixture;print(cache_fixture.VALUE)"
            def imported(flags):
                return subprocess.run([launch[0][0][0],*flags,"-c",code],check=True,
                                      capture_output=True,text=True,timeout=8).stdout.strip()
            self.assertEqual(imported(["-I","-B","-u"]),"old")
            self.assertEqual(imported(launch[0][0][1:-1]),"new")
            self.assertTrue(cache.is_file())

    def test_stock_turn_uses_same_worker(self):
        c,w,d=setup()
        c.set_architecture(False)
        self.assertTrue(c.submit("Draw a box labeled CPU."))
        job=d.pump()
        self.assertEqual(job.phase,"stock")
        receipt=d.execute(job)
        d.deliver(receipt,frame(1))
        self.assertEqual(len(w.calls),1)
        self.assertEqual(w.calls[0].kind,GEMMA_COMMAND_KIND)


if __name__=="__main__":
    unittest.main()
