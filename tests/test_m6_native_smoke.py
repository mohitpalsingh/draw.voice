"""Opt-in stock-app smoke; no microphone and no live run during normal tests."""
import builtins
from contextlib import ExitStack
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import sys
from unittest import TestCase, skipUnless
from unittest.mock import patch

from m6_support.native_smoke import NativeSmoke, InjectedVoice, graph_matches, exact_link_preview


class NativeSmokeAdapterTests(TestCase):
    def test_reply_receipt_is_bounded_and_only_for_current_public_fixture(self):
        from tempfile import TemporaryDirectory
        from types import SimpleNamespace as NS
        good={"pressure_level":1,"host_headroom_proxy_bytes":10**10,"swap_used_bytes":0}
        with TemporaryDirectory() as folder:
            driver=NativeSmoke(InjectedVoice(),Path(folder),memory_probe=lambda:good)
            driver.observe_public_reply(NS(transcript="unrelated private text",attempt=1),"secret")
            self.assertFalse(driver.public_replies)
            driver.observe_public_reply(NS(transcript="draw a box labelled ram",attempt=1),"x"*1500)
            self.assertEqual(len(driver.public_replies[0]["reply"]),1024)
            self.assertTrue(driver.public_replies[0]["truncated"])

    def test_step_timeout_records_only_structured_state(self):
        import json,time
        from tempfile import TemporaryDirectory
        from types import SimpleNamespace as NS
        from endpoint_entry import Frame
        from drawvoice.controller import ModelDiagnostic
        good={"pressure_level":1,"host_headroom_proxy_bytes":10**10,"swap_used_bytes":0}
        proc=NS(pid=5,returncode=0)
        with TemporaryDirectory() as folder:
            driver=NativeSmoke(InjectedVoice(),Path(folder),memory_probe=lambda:good)
            driver.bind_worker(proc)
            driver.step_started=time.monotonic()-13
            driver.owner_frame=Frame(1,1,1,True,(1,2,3,8,8))
            diag=ModelDiagnostic("commands",1,"deadline","typed")
            ctl=NS(model_request=None,staged=None,reviewable_proposal=lambda:None,
                   last_diagnostic=diag,last_model_diagnostic=diag,board=NS(revision=2))
            canvas=NS(controller=ctl,endpoint_dispatch=NS(planner=NS(proc=proc,pid=5,state="ready")),
                      draft="private draft must not be logged",input_rejected=False,stop=lambda _:None,
                      window=NS(size=(8,8)),build_identity=NS(build_id="test",receipt=lambda:{}))
            with patch("drawvoice.endpoint_canvas.observe_frame",return_value=Frame(1,1,2,True,(1,2,3,8,8))), \
                 patch.object(driver,"capture"):
                driver.tick(canvas)
            raw=(Path(folder)/"report.json").read_text()
            report=json.loads(raw)
            self.assertEqual(report["failure"],"step-timeout")
            self.assertEqual(report["failure_detail"]["diagnostic"]["reason"],"deadline")
            self.assertTrue(report["failure_detail"]["draft_present"])
            self.assertNotIn("private draft",raw)

    def test_graph_check_rejects_extra_and_wrong_direction(self):
        from drawvoice.board import Board
        b=Board()
        b.apply({"revision":0,"ops":[{"op":"add","id":"n1","kind":"box","label":"ram"},
            {"op":"add","id":"n2","kind":"box","label":"DB","instances":3},
            {"op":"connect","id":"e1","from":"n1","to":"n2","label":"Arrow"}]})
        self.assertTrue(graph_matches(b,(("ram",1),("DB",3)),(("ram","DB"),)))
        self.assertFalse(graph_matches(b,(("ram",1),("DB",3)),(("DB","ram"),)))
        self.assertFalse(graph_matches(b,(("ram",1),),()))

    def test_fake_voice_never_opens_a_device(self):
        v=InjectedVoice(); session=v.start()
        self.assertEqual(v.poll()[0].kind,"ready")
        v.final(1,"Draw a box")
        self.assertEqual(v.poll()[0].session,session)
        v.stop()
        self.assertFalse(v.poll())

    def test_driver_state_machine_with_injected_controller_and_fake_frames(self):
        # Orchestration only: no native frame, model or microphone.
        import json
        from contextlib import nullcontext
        from itertools import count
        from types import SimpleNamespace as NS
        from PIL import Image
        from drawvoice.controller import Controller
        from endpoint_entry import Frame
        voice=InjectedVoice(); ctl=Controller(clock=lambda:0.)
        proc=NS(pid=123,returncode=0)
        watch={"finished":True,"released":True,"retiring":True,"reason":None,
               "cleanup_unconfirmed":False,"samples":1,"peak_worker_rss_bytes":1024,
               "min_host_headroom_proxy_bytes":10**10,"max_swap_growth_bytes":0,
               "recent_samples":[{"elapsed_ms":100,"host_headroom_proxy_bytes":10**10,
                                  "swap_growth_bytes":0,"pressure_level":1,"worker_rss_bytes":1024}]}
        planner=NS(ready=True,pid=123,state="ready",proc=proc,memory_receipt=watch)
        class Canvas:
            controller=ctl
            endpoint_dispatch=NS(planner=planner)
            build_identity=NS(build_id="test-only",receipt=lambda: {})
            window=NS(size=(8,8))
            shown_proposal=None
            approval_press=None
            quit_interaction=False
            draft=""
            buttons={"approve":(0,1,0,1),"undo":(2,3,0,1)}
            def get_image():
                image=Image.new("RGB",(8,8)); image.putpixel((0,0),(255,0,0)); return image
            camera=NS(get_image=get_image)
            def paste_text(self,text):
                ctl.description_draft_started(); self.draft=text
            def submit(self):
                ctl.submit(self.draft); self.draft=""
            def on_mouse_press(self,point,button,modifiers):
                self.approval_press=None
                if point[0]<1: self.approval_press=self.shown_proposal
                else: ctl.undo_from_ui()
            def on_mouse_release(self,point,button,modifiers):
                pressed,self.approval_press=self.approval_press,None
                if pressed is not None and pressed is self.shown_proposal and button==1 and point[0]<1:
                    ctl.approve_proposal(pressed)
            def stop(self,reason): voice.stop(); ctl.cancel(reason)
            def toggle_mic(self): ctl.begin(voice.start())
        canvas=Canvas()
        plans={"draw a box labelled ram":"BOX ram",
               "draw a stacked box with label DB":"STACK DB",
               "Connect ram to DB.":"CONNECT ram -> DB"}
        seq=count(1)
        def frame(_):
            return Frame(1,1,next(seq),True,(1,2,3,8,8))
        memory=lambda: {"pressure_level":1,"physical_bytes":48<<30,
                        "host_headroom_proxy_bytes":10**10,"swap_used_bytes":0}
        with tempfile.TemporaryDirectory() as folder:
            driver=NativeSmoke(voice,Path(folder),memory_probe=memory); driver.bind_worker(proc)
            with patch("drawvoice.endpoint_canvas.observe_frame",side_effect=frame), \
                 patch("m6_support.native_smoke.read_front_frame",side_effect=lambda c,f:c.camera.get_image()):
                for _ in range(200):
                    for event in voice.poll(): ctl.receive(event)
                    request=ctl.route(ctl.advance(),worker_ready=True)
                    if request:
                        ctl.model_result(request,json.dumps({"v":"plan","ops":[plans[request.transcript]]}))
                    if ctl.staged: ctl.ack(ctl.staged[0])
                    canvas.shown_proposal=ctl.reviewable_proposal()
                    ctl.proposal_presented(canvas.shown_proposal)
                    driver.tick(canvas)
                    if driver.done: break
            self.assertTrue(driver.done)
            self.assertIsNone(driver.failure)
            self.assertTrue(driver.confirm_cleanup())
            report=json.loads((Path(folder)/"report.json").read_text())
            self.assertTrue(report["complete"])
            self.assertEqual(len(report["records"]),20)
            self.assertFalse(ctl.board.nodes)

    def test_retry_invalid_pixels_memory_and_worker_replacement_are_rejected(self):
        import json,time
        from pathlib import Path
        from tempfile import TemporaryDirectory
        from types import SimpleNamespace as NS
        from PIL import Image
        from drawvoice.board import Board
        from drawvoice.controller import ModelDiagnostic
        from endpoint_entry import Frame
        good={"pressure_level":1,"host_headroom_proxy_bytes":10**10,"swap_used_bytes":0}
        with TemporaryDirectory() as folder:
            with self.assertRaises(RuntimeError):
                NativeSmoke(InjectedVoice(),Path(folder),memory_probe=lambda:dict(good,pressure_level=2))
            driver=NativeSmoke(InjectedVoice(),Path(folder),memory_probe=lambda:good)
            proc=NS(pid=5,returncode=0)
            driver.bind_worker(proc)
            with self.assertRaises(RuntimeError): driver.bind_worker(proc)
            frame=lambda n:Frame(1,1,n,True,(1,2,3,8,8))
            canvas=NS(camera=NS(get_image=lambda:Image.new("RGB",(8,8))),window=NS(size=(8,8)),
                      build_identity=NS(build_id="test",receipt=lambda:{}),stop=lambda _:None)
            with patch("m6_support.native_smoke.read_front_frame",return_value=Image.new("RGB",(8,8))):
                with self.assertRaises(ValueError): driver.capture(canvas,frame(1),"blank")
            board=Board()
            board.apply({"revision":0,"ops":[{"op":"add","id":"n1","kind":"box","label":"ram"}]})
            ctl=NS(board=board,last_diagnostic=ModelDiagnostic("commands",2,"frame-acknowledged","typed"),
                   reviewable_proposal=lambda:None)
            canvas.controller=ctl
            canvas.endpoint_dispatch=NS(planner=NS(proc=proc,pid=5,state="ready",ready=True,
                                                    memory_receipt={}))
            driver.step_started=time.monotonic();driver.owner_frame=frame(1);driver.issued_frame=frame(1)
            driver.issued=True
            with patch("drawvoice.endpoint_canvas.observe_frame",return_value=frame(2)):
                driver.tick(canvas)
            self.assertEqual(driver.failure,"missing-first-attempt-frame-receipt")
            with patch("m6_support.native_smoke.CLEANUP_GRACE",0):
                self.assertFalse(driver.confirm_cleanup())
            self.assertFalse(json.loads((Path(folder)/"report.json").read_text())["complete"])

    def test_same_revision_and_unrequested_position_changes_are_rejected(self):
        import time
        from types import SimpleNamespace as NS
        from tempfile import TemporaryDirectory
        from drawvoice.board import Board
        from endpoint_entry import Frame
        good={"pressure_level":1,"host_headroom_proxy_bytes":10**10,"swap_used_bytes":0}
        with TemporaryDirectory() as folder:
            driver=NativeSmoke(InjectedVoice(),Path(folder),memory_probe=lambda:good)
            proc=NS(pid=5,returncode=0);driver.bind_worker(proc)
            b=Board()
            b.apply({"revision":0,"ops":[{"op":"add","id":"n1","kind":"box","label":"ram"}]})
            old=b.snapshot();driver.previous_graph=(old["nodes"],old["edges"])
            driver.last_revision=b.revision
            b.nodes["n1"]["x"]+=1  # illegal same-revision change
            canvas=NS(controller=NS(board=b),endpoint_dispatch=NS(planner=NS(proc=proc,pid=5)),
                      stop=lambda _:None,window=NS(size=(8,8)),
                      build_identity=NS(build_id="test",receipt=lambda:{}))
            frame=Frame(1,1,2,True,(1,2,3,8,8))
            driver.step_started=time.monotonic();driver.owner_frame=frame
            with patch("drawvoice.endpoint_canvas.observe_frame",return_value=frame):
                driver.tick(canvas)
            self.assertEqual(driver.failure,"silent-board-mutation")

    def test_abort_after_finish_and_reused_ids_never_credit(self):
        import json
        from types import SimpleNamespace as NS
        from tempfile import TemporaryDirectory
        from drawvoice.board import Board
        good={"pressure_level":1,"host_headroom_proxy_bytes":10**10,"swap_used_bytes":0}
        with TemporaryDirectory() as folder:
            driver=NativeSmoke(InjectedVoice(),Path(folder),memory_probe=lambda:good)
            driver.bind_worker(NS(returncode=0))
            b=Board()
            b.apply({"revision":0,"ops":[{"op":"add","id":"n1","kind":"box","label":"ram"}]})
            self.assertTrue(driver._stable_ids(b))
            self.assertTrue(driver._stable_ids(Board()))
            self.assertFalse(driver._stable_ids(b))
            canvas=NS(stop=lambda _:None,window=NS(size=(8,8)),
                      build_identity=NS(build_id="fake",receipt=lambda:{}))
            driver.channel=2;driver.finish(canvas)
            driver.abort("RuntimeError")
            self.assertFalse(driver.confirm_cleanup())
            report=json.loads((Path(folder)/"report.json").read_text())
            self.assertFalse(report["complete"])
            self.assertEqual(report["failure"],"adapter-error:RuntimeError")

    def test_cleanup_passively_waits_and_quarantines_unresolved_exact_worker(self):
        import json,threading,time
        from types import SimpleNamespace as NS
        from tempfile import TemporaryDirectory
        from unittest.mock import Mock
        good={"pressure_level":1,"physical_bytes":48<<30,
              "host_headroom_proxy_bytes":10**10,"swap_used_bytes":0}
        receipt={"finished":True,"released":True,"retiring":True,"reason":None,
                 "cleanup_unconfirmed":False,"samples":1,"peak_worker_rss_bytes":1024,
                 "min_host_headroom_proxy_bytes":10**10,"max_swap_growth_bytes":0,
               "recent_samples":[{"elapsed_ms":100,"host_headroom_proxy_bytes":10**10,
                                  "swap_growth_bytes":0,"pressure_level":1,"worker_rss_bytes":1024}]}
        for reaped in (True,False):
            for report_present in (True,False):
                with self.subTest(reaped=reaped,report_present=report_present),TemporaryDirectory() as folder:
                    path=Path(folder)/"report.json"
                    if report_present:path.write_text(json.dumps({"failure":None,"smoke_passed":True,
                                "worker_cleanup_verified":False,"complete":False}))
                    forbidden={name:Mock(side_effect=AssertionError("Harness must never reap or signal"))
                               for name in ("poll","wait","terminate","kill")}
                    worker=NS(pid=123,returncode=0 if reaped else None,**forbidden)
                    owner=NS(memory_receipt=receipt,close=Mock())
                    driver=NativeSmoke(InjectedVoice(),Path(folder),memory_probe=lambda:good)
                    driver.bind_planner(owner);driver.bind_worker(worker)
                    with self.assertRaises(RuntimeError):driver.bind_planner(NS())
                    result=[]
                    with patch("m6_support.native_smoke.CLEANUP_GRACE",0):
                        thread=threading.Thread(target=lambda:result.append(driver.confirm_cleanup()),daemon=True)
                        thread.start()
                        try:
                            if not reaped:
                                deadline=time.monotonic()+2
                                while not owner.close.called and time.monotonic()<deadline:time.sleep(.01)
                                owner.close.assert_called_once_with()
                                self.assertTrue(thread.is_alive())
                                if report_present:
                                    failed=json.loads(path.read_text())
                                    self.assertFalse(failed["complete"])
                                    self.assertFalse(failed["worker_cleanup_verified"])
                                    self.assertEqual(failed["failure"],"worker-cleanup-timeout")
                                worker.returncode=0  # only simulated stock reaper changes state
                            thread.join(2)
                            self.assertFalse(thread.is_alive())
                            self.assertEqual(result,[reaped and report_present])
                            for method in forbidden.values():method.assert_not_called()
                            if reaped:owner.close.assert_not_called()
                            if report_present:
                                self.assertEqual(json.loads(path.read_text())["complete"],reaped)
                        finally:
                            worker.returncode=0
                            thread.join(2)

    def test_invalid_watchdog_receipts_cannot_pass(self):
        import json
        from copy import deepcopy
        from tempfile import TemporaryDirectory
        from types import SimpleNamespace as NS
        good={"pressure_level":1,"physical_bytes":48<<30,"host_headroom_proxy_bytes":10**10,"swap_used_bytes":0}
        valid={"finished":True,"released":True,"retiring":True,"reason":None,"cleanup_unconfirmed":False,
               "samples":1,"peak_worker_rss_bytes":1024,"min_host_headroom_proxy_bytes":10**10,
               "max_swap_growth_bytes":0,"recent_samples":[{"elapsed_ms":100,
               "host_headroom_proxy_bytes":10**10,"swap_growth_bytes":0,"pressure_level":1,"worker_rss_bytes":1024}]}
        faults=[("reason",None),("max_swap_growth_bytes",False),("samples",True),
                ("extra","unknown"),("recent_samples",[]),("peak_worker_rss_bytes",-1)]
        for key,value in faults:
            with self.subTest(key=key),TemporaryDirectory() as folder:
                receipt=deepcopy(valid)
                if key=="reason":del receipt[key]
                else:receipt[key]=value
                driver=NativeSmoke(InjectedVoice(),Path(folder),memory_probe=lambda:good)
                driver.bind_planner(NS(memory_receipt=receipt));driver.bind_worker(NS(returncode=0))
                path=Path(folder)/"report.json"
                path.write_text(json.dumps({"failure":None,"smoke_passed":True,"complete":False}))
                with patch("m6_support.native_smoke.CLEANUP_GRACE",0):
                    self.assertFalse(driver.confirm_cleanup())
                self.assertFalse(json.loads(path.read_text())["complete"])

    def test_atomic_spawn_closing_fence_and_interrupted_quarantine(self):
        import json,threading,time
        from tempfile import TemporaryDirectory
        from types import SimpleNamespace as NS
        from unittest.mock import Mock
        good={"pressure_level":1,"physical_bytes":48<<30,"host_headroom_proxy_bytes":10**10,"swap_used_bytes":0}
        with TemporaryDirectory() as folder:
            driver=NativeSmoke(InjectedVoice(),Path(folder),memory_probe=lambda:good)
            self.assertFalse(driver.confirm_cleanup())  # no worker; fence is still closed
            factory=Mock()
            with self.assertRaises(RuntimeError):driver.bind_worker(NS(returncode=0))
            with self.assertRaises(RuntimeError):driver.bind_planner(NS())
            with self.assertRaises(RuntimeError):driver.spawn_worker(factory)
            factory.assert_not_called()

        with TemporaryDirectory() as folder:
            driver=NativeSmoke(InjectedVoice(),Path(folder),memory_probe=lambda:good)
            owner=NS(memory_receipt={},close=Mock(side_effect=KeyboardInterrupt))
            driver.bind_planner(owner)
            forbidden={k:Mock(side_effect=AssertionError("No harness worker calls"))
                       for k in ("poll","wait","terminate","kill")}
            worker=NS(returncode=None,**forbidden)
            started=threading.Event();release=threading.Event()
            def factory():
                started.set()
                if not release.wait(2):raise AssertionError("Synthetic spawn timed out")
                return worker
            launch=threading.Thread(target=lambda:driver.spawn_worker(factory),daemon=True)
            launch.start();self.assertTrue(started.wait(1))
            path=Path(folder)/"report.json"
            path.write_text(json.dumps({"failure":None,"smoke_passed":True,"complete":False}))
            result=[]
            with patch("m6_support.native_smoke.CLEANUP_GRACE",0):
                cleanup=threading.Thread(target=lambda:result.append(driver.confirm_cleanup()),daemon=True)
                cleanup.start()
                try:
                    time.sleep(.03)
                    self.assertTrue(cleanup.is_alive()) # pending Popen registration must be observed
                    release.set();launch.join(1)
                    deadline=time.monotonic()+2
                    while not owner.close.called and time.monotonic()<deadline:time.sleep(.01)
                    owner.close.assert_called_once_with()
                    self.assertTrue(cleanup.is_alive()) # KeyboardInterrupt from close did not escape
                    report=json.loads(path.read_text())
                    self.assertEqual(report["failure"],"worker-cleanup-timeout")
                    self.assertFalse(report["complete"])
                    with self.assertRaises(RuntimeError):driver.spawn_worker(Mock())
                    worker.returncode=0
                    cleanup.join(2)
                    self.assertEqual(result,[False])
                    for method in forbidden.values():method.assert_not_called()
                finally:
                    release.set();worker.returncode=0;cleanup.join(2);launch.join(2)

    def test_cleanup_fence_interrupt_latches_failure_even_when_worker_reaped(self):
        import json
        from tempfile import TemporaryDirectory
        from types import SimpleNamespace as NS
        class InterruptedLock:
            def __init__(self):self.calls=0
            def __enter__(self):
                self.calls+=1
                if self.calls==1:raise KeyboardInterrupt
            def __exit__(self,*args):pass
        good={"pressure_level":1,"physical_bytes":48<<30,"host_headroom_proxy_bytes":10**10,"swap_used_bytes":0}
        valid={"finished":True,"released":True,"retiring":True,"reason":None,"cleanup_unconfirmed":False,
               "samples":1,"peak_worker_rss_bytes":1024,"min_host_headroom_proxy_bytes":10**10,
               "max_swap_growth_bytes":0,"recent_samples":[{"elapsed_ms":100,
               "host_headroom_proxy_bytes":10**10,"swap_growth_bytes":0,"pressure_level":1,"worker_rss_bytes":1024}]}
        for prior in (None,"previous-failure"):
            with self.subTest(prior=prior),TemporaryDirectory() as folder:
                driver=NativeSmoke(InjectedVoice(),Path(folder),memory_probe=lambda:good)
                driver.bind_planner(NS(memory_receipt=valid));driver.bind_worker(NS(returncode=0))
                driver._worker_lock=InterruptedLock()
                path=Path(folder)/"report.json"
                path.write_text(json.dumps({"failure":prior,"smoke_passed":True,"complete":False}))
                self.assertFalse(driver.confirm_cleanup())
                report=json.loads(path.read_text())
                self.assertTrue(report["worker_cleanup_verified"])
                self.assertFalse(report["complete"])
                self.assertEqual(report["failure"],prior or "worker-cleanup-interrupted")
                self.assertTrue(driver._worker_closing)

    def test_front_read_uses_backing_dimensions_and_restores_gl_state(self):
        import ctypes
        import types
        from endpoint_entry import Frame
        from m6_support.native_smoke import read_front_frame
        frame=Frame(1,1,3,True,(1,2,3,4,2))
        gl=types.SimpleNamespace(GLint=ctypes.c_int,GLubyte=ctypes.c_ubyte,
            GL_READ_FRAMEBUFFER_BINDING=1,GL_READ_BUFFER=2,GL_PACK_ALIGNMENT=3,
            GL_PIXEL_PACK_BUFFER_BINDING=4,GL_READ_FRAMEBUFFER=5,GL_FRONT=6,
            GL_PIXEL_PACK_BUFFER=7,GL_RGBA=8,GL_UNSIGNED_BYTE=9,GL_NO_ERROR=0,
            GL_PACK_ROW_LENGTH=10,GL_PACK_SKIP_ROWS=11,GL_PACK_SKIP_PIXELS=12)
        calls=[]
        def get(k,p): ctypes.cast(p,ctypes.POINTER(ctypes.c_int))[0]={1:12,2:13,3:4,4:14,10:90,11:2,12:3}[k]
        gl.glGetIntegerv=get
        gl.glBindFramebuffer=lambda *a:calls.append(("fbo",*a))
        gl.glReadBuffer=lambda *a:calls.append(("read",*a))
        gl.glBindBuffer=lambda *a:calls.append(("pack-buffer",*a))
        gl.glPixelStorei=lambda *a:calls.append(("pack",*a))
        def pixels(x,y,w,h,fmt,kind,data):
            calls.append(("pixels",w,h));data[0]=255
        gl.glReadPixels=pixels;gl.glGetError=lambda:0
        pyglet=types.ModuleType("pyglet");pyglet.gl=gl
        with patch.dict(sys.modules,{"pyglet":pyglet}), \
             patch("drawvoice.endpoint_canvas.observe_frame",side_effect=[frame,frame]):
            img=read_front_frame(object(),frame)
        self.assertEqual(img.size,(4,2))
        self.assertIn(("pixels",4,2),calls)
        self.assertEqual(calls[-7:],[("pack",3,4),("pack",10,90),("pack",11,2),("pack",12,3),
                                      ("pack-buffer",7,14),("fbo",5,12),("read",13)])
        with patch.dict(sys.modules,{"pyglet":pyglet}), \
             patch("drawvoice.endpoint_canvas.observe_frame",side_effect=[frame,None]):
            with self.assertRaises(ValueError): read_front_frame(object(),frame)

    def test_reversed_rows_wrong_handle_and_invalid_frames_fail_closed(self):
        from types import SimpleNamespace as NS
        from drawvoice.board import Board
        b=Board()
        b.apply({"revision":0,"ops":[{"op":"add","id":"n1","kind":"box","label":"ram"},
                                   {"op":"add","id":"n2","kind":"box","label":"DB"}]})
        import json
        op={"op":"connect","id":"e1","from":"n1","to":"n2","heads":"end","label":"Arrow"}
        p=NS(document=json.dumps({"revision":b.revision,"ops":[op]}),
             rows=("Existing box: ram","Existing box: DB","Arrow: ram → DB"))
        self.assertTrue(exact_link_preview(b,p))
        p.rows=("Existing box: DB","Existing box: ram","Arrow: DB → ram")
        self.assertFalse(exact_link_preview(b,p))
        p.rows=("Existing box: ram","Existing box: DB","Arrow: ram → DB")
        op["label"]="Wrong"; p.document=json.dumps({"revision":b.revision,"ops":[op]})
        self.assertFalse(exact_link_preview(b,p))


@skipUnless(os.environ.get("DRAWVOICE_TEST_M6_NATIVE") == "1",
            "opt-in real Gemma and foreground app; synthetic speech only")
class NativeSmokeTest(TestCase):
    def test_stock_app_public_smoke(self):
        # Do not run native Cocoa initialization in the same interpreter as
        # offline geometry tests that have already initialized CoreText.
        from drawvoice.metrics import _core_text, _measure
        if _core_text.cache_info().currsize or _measure.cache_info().currsize:
            self.fail("Run the native smoke as a single test in a fresh Python process, not via discovery.")
        from drawvoice import app, planner
        if "manimlib" in sys.modules:
            self.fail("Run in a fresh process so the stock app owns Manim configuration.")
        requested=os.environ.get("DRAWVOICE_M6_EVIDENCE_DIR")
        if not requested:
            self.fail("Set DRAWVOICE_M6_EVIDENCE_DIR to a new local directory.")
        dest=Path(requested).expanduser()
        # Preflight before creating files or opening any window.
        from drawvoice.runtime_guard import host_sample, DESKTOP_RESERVE
        sample=host_sample()
        if sample["pressure_level"] != 1 or sample["host_headroom_proxy_bytes"] < DESKTOP_RESERVE:
            self.fail("Memory preflight denied the native smoke.")
        dest.mkdir(parents=True,exist_ok=False)
        voice=InjectedVoice(); driver=NativeSmoke(voice,dest,memory_probe=host_sample)
        original_import=builtins.__import__
        real_popen=subprocess.Popen
        real_infer=planner.LocalPlanner.infer
        real_start=planner.LocalPlanner.start
        hooked=False
        original_run=None
        def observed_run(canvas):
            # This opt-in test owns this temporary window. Ask it to become key
            # once at launch; subsequent focus loss still fails the run closed.
            if sys.platform == "darwin":
                canvas.window._window.activate()
            original_tick=canvas.tick
            def tick():
                original_tick()
                driver.tick(canvas)
            canvas.tick=tick
            return original_run(canvas)
        class ProcessObserver:
            def __getattr__(self,name): return getattr(subprocess,name)
            def Popen(self,args,*a,**kw):
                is_worker=isinstance(args,(list,tuple)) and len(args)>1 and Path(str(args[-1])).resolve()==planner._WORKER.resolve()
                if not is_worker:
                    raise RuntimeError("Unknown planner subprocess refused.")
                return driver.spawn_worker(real_popen,args,*a,**kw)
        def observed_start(local,*a,**kw):
            driver.bind_planner(local)
            return real_start(local,*a,**kw)
        def observed_infer(local,request,*a,**kw):
            raw=real_infer(local,request,*a,**kw)
            driver.observe_public_reply(request,raw)
            return raw
        with ExitStack() as stack:
            def import_observer(name,globals=None,locals=None,fromlist=(),level=0):
                nonlocal hooked, original_run
                module=original_import(name,globals,locals,fromlist,level)
                if name=="manimlib" and "Scene" in (fromlist or ()) and not hooked:
                    hooked=True
                    # This import must be the app's import, after its private config.
                    if len(sys.argv)!=3 or sys.argv[1]!="--config_file":
                        raise RuntimeError("Stock private Manim config not active.")
                    base=Path(sys.argv[2]).resolve().parent
                    config=sys.modules["manimlib.config"].manim_config
                    if Path(config.directories["cache"]).resolve()!=base/"glyphs":
                        raise RuntimeError("Manim cache escaped the app-owned temporary root.")
                    original_run=module.Scene.run
                    stack.enter_context(patch.object(module.Scene,"run",observed_run))
                return module
            stack.enter_context(patch.object(builtins,"__import__",import_observer))
            stack.enter_context(patch.object(planner,"subprocess",ProcessObserver()))
            stack.enter_context(patch.object(planner.LocalPlanner,"start",observed_start))
            stack.enter_context(patch.object(planner.LocalPlanner,"infer",observed_infer))
            stack.enter_context(patch.object(app,"Voice",return_value=voice))
            cleanup=False
            try:
                app.run_app(app.options(["--size",os.environ.get("DRAWVOICE_M6_SIZE","800x450")]))
                if not driver.done:
                    driver.abort("PrematureWindowClose")
            except BaseException as exc:
                driver.abort(type(exc).__name__)
                raise
            finally:
                cleanup=driver.confirm_cleanup()
        self.assertTrue(hooked,"Stock app was not observed")
        self.assertTrue(driver.done,"Native window closed before a result")
        self.assertTrue(cleanup,driver.failure or "Worker cleanup not verified")
        self.assertIsNone(driver.failure,driver.failure)
        self.assertEqual(driver.channel,2)
