"""State-machine controls only: no foreground window, microphone or model launch."""
from copy import deepcopy
from contextlib import ExitStack
from hashlib import sha256
from time import monotonic_ns
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace as NS
from unittest import TestCase
from unittest.mock import patch

from PIL import Image, ImageDraw

from drawvoice import ui_theme
from drawvoice.controller import Controller, ModelDiagnostic
from drawvoice.geometry import build_geometry
from drawvoice.viewport import from_scene
from endpoint_entry import Frame
from m6_support.native_matrix import (NativeJourney, _matrix, _safe_to_continue,
                                      exact_preview, expected_link, main, preview_pixels,
                                      _require_launch_fingerprint, run_cell, run_matrix,
                                      _watchdog_ok, _watchdog_journal_ok, _verify_png,
                                      _artifact_seal, _controller_observers)
from m6_support.native_smoke import InjectedVoice
from m6_support.replay import _reply
from m6_support.scoring import PUBLIC, load_corpus, expected_state, youtube_slice

PIN="a"*64
MEMORY={"pressure_level":1,"physical_bytes":48*1024**3,
        "host_nonfile_proxy_bytes":39*1024**3,"host_headroom_proxy_bytes":9*1024**3,"swap_used_bytes":0}
SIZE=(800,450)
SYNTHETIC_PIN={"source_sha256":PIN,"artifact_inventory_sha256":"b"*64,
               "model_expected_sha256":"c"*64,"model_path":"/synthetic/model",
               "model_bytes":123,"fixture_manifest_sha256":sha256((PUBLIC/"SHA256SUMS").read_bytes()).hexdigest(),
               "harness_sha256":{key:"d"*64 for key in ("native_matrix.py","scoring.py","native_smoke.py","launchservices.py","__init__.py","reflow_evidence.py")}}


class Text:
    def __init__(self,text,x,y,width=None,height=.15):
        self.text=text;self.x=x;self.y=y;self.w=width or max(.09,len(text)*.075);self.h=height
    def get_left(self):return (self.x-self.w/2,self.y,0)
    def get_right(self):return (self.x+self.w/2,self.y,0)
    def get_top(self):return (self.x,self.y+self.h/2,0)
    def get_bottom(self):return (self.x,self.y-self.h/2,0)
    def get_center(self):return (self.x,self.y,0)


class FakeCanvas:
    """Stock Controller behind fake UI observations. Never used by native runner."""
    def __init__(self,voice,channel):
        self.voice=voice
        self.controller=Controller(clock=lambda:0.)
        self.controller.reserve_repair_window=True
        self.proc=NS(pid=123,returncode=None)
        self.planner=NS(ready=True,pid=123,proc=self.proc,memory_receipt={
            "samples":1,"peak_worker_rss_bytes":1000,"min_host_headroom_proxy_bytes":MEMORY["host_headroom_proxy_bytes"],
            "max_swap_growth_bytes":0,"reason":None,"released":True,"cleanup_unconfirmed":False,
            "finished":False,"retiring":False,"recent_samples":[{"worker_rss_bytes":1000,
                "elapsed_ms":1,"host_headroom_proxy_bytes":MEMORY["host_headroom_proxy_bytes"],
                "pressure_level":1,"swap_growth_bytes":0}]})
        def forbidden(*args,**kwargs):
            raise AssertionError("matrix harness may not reap or signal worker")
        self.proc.wait=self.proc.poll=self.proc.terminate=self.proc.kill=forbidden
        self.endpoint_dispatch=NS(planner=self.planner)
        view=NS(bounds=lambda:NS(size=NS(width=SIZE[0],height=SIZE[1])))
        self.window=NS(size=SIZE,default_size=SIZE,_window=NS(context=NS(_nscontext=NS(view=lambda:view))))
        self.backing=SIZE
        self.endpoint_job=self.shown_endpoint_panel=self.shown_proposal=None
        self.approval_press=None
        self.capture=self.capture_ready=self.presenting=self.input_rejected=False
        self.draft=""
        self.quit_interaction=False
        self.drawn=NS(submobjects=[])
        self.chrome=NS(submobjects=[])
        self.buttons={}
        self.focus=True
        self.seq=0
        self.channel=channel
    def paste_text(self,text):
        self.controller.description_draft_started()
        self.draft=text
    def submit(self):
        self.controller.submit(self.draft);self.draft=""
    def stop(self,reason):
        self.voice.stop();self.controller.cancel(reason)
        # The fake STOCK owner retires the process. The harness may only observe.
        self.proc.returncode=0
        self.planner.memory_receipt.update(finished=True,retiring=True)
        self.capture=self.capture_ready=False
    def on_mouse_press(self,point,button,mods):
        self.approval_press=None
        x,y,_=point
        name=next(k for k,(l,r,b,t) in self.buttons.items() if l<=x<=r and b<=y<=t)
        if name=="mic":
            self.controller.begin(self.voice.start());self.capture=True
        elif name=="approve":
            self.approval_press=self.shown_proposal
        elif name=="undo":
            self.controller.undo_from_ui()
    def on_mouse_release(self,point,button,mods):
        pressed,self.approval_press=self.approval_press,None
        if pressed is not None and pressed is self.shown_proposal and button==1:
            self.controller.approve_proposal(pressed)
    def advance(self,driver,text_to_plan):
        c=self.controller
        for event in self.voice.poll():
            c.receive(event)
            if event.kind=="ready":self.capture_ready=True
        request=c.route(c.advance(),worker_ready=True)
        if request:
            driver.observe_call(request)
            driver.observe_return(request)  # synthetic result boundary, no live worker
            reply=text_to_plan[request.transcript]
            c.model_result(request,json.dumps(reply if isinstance(reply,dict) else {"v":"plan","ops":[reply]}))
        if c.staged:c.ack(c.staged[0])
        self.shown_proposal=c.reviewable_proposal()
        c.proposal_presented(self.shown_proposal)
        self.paint()
        self.seq+=1
    def observe(self):
        if self.focus:
            return Frame(1,1,self.seq,True,(1,2,3,*self.backing))
        return None
    def paint(self):
        self.buttons={"mic":(5,6,3.4,3.9),"undo":(3.5,4.7,-3.51,-2.99)}
        self.chrome.submobjects=[Text("draw.voice",-5.7,3.6)]
        if self.shown_proposal:
            self.buttons["approve"]=(.08,1.98,-3.51,-2.99)
            self.chrome.submobjects.append(Text("Approve",1.03,-3.25))
            for i,row in enumerate(("Proposed only",)+self.shown_proposal.rows):
                w=max(.09,len(row)*.075)
                self.chrome.submobjects.append(Text(row,ui_theme.CHROME_TEXT_LEFT+w/2,-2.89-i*.29,w))
        elif self.controller.last_diagnostic and self.controller.last_diagnostic.reason in {"abstain","clarify"}:
            from drawvoice.controller import UNRECOGNIZED_REQUEST
            w=5.5
            self.chrome.submobjects.append(Text(UNRECOGNIZED_REQUEST,ui_theme.CHROME_TEXT_LEFT+w/2,-3.40,w))
        from drawvoice.viewport import Viewport
        layout=self.layout=build_geometry(self.controller.board)
        self.view=Viewport()
        self.drawn.submobjects=[]
        from drawvoice.viewport import to_scene
        for item in [label for n in layout.nodes.values() for label in n.labels]+[
                e.label for e in layout.edges.values() if e.label]:
            x,y,_=to_scene(layout.pt((item.x,item.y)))
            self.drawn.submobjects.append(Text(item.value,x,y,item.width*layout.scale/90.,item.size*layout.scale*.90/90.))
    def image(self):
        image=Image.new("RGB",self.backing,"white")
        draw=ImageDraw.Draw(image)
        for item in self.drawn.submobjects+self.chrome.submobjects:
            l,t=from_scene((item.get_left()[0],item.get_top()[1]))
            r,b=from_scene((item.get_right()[0],item.get_bottom()[1]))
            draw.line((round(l*self.backing[0]/1280)+1,round(t*self.backing[1]/720)+1,
                       round(r*self.backing[0]/1280)-1,round(b*self.backing[1]/720)-1),fill="black")
        # Make this deliberately synthetic diagram image depend on topology.
        # Native tests use actual GL readback; this fake is only orchestration.
        for idx,_ in enumerate(self.controller.board.edges):
            draw.line((20,200+idx*3,40,200+idx*3),fill="black")
        return image


def tiny_captioned():
    d=deepcopy(load_corpus()["youtube"])
    d["scripts"]={"forward":d["scripts"]["forward"][:3]}
    state=expected_state(d,d["scripts"]["forward"])
    d["nodes"]=list(state["nodes"].values());d["edges"]=list(state["edges"].values())
    d["critical_paths"]=[];d["forbidden"]=[]
    return d


def parent_receipt(report):
    return {"before":deepcopy(MEMORY),"after":deepcopy(MEMORY),"app_pid":report["app_pid"],
            "started_ns":0,"finished_ns":monotonic_ns()}


def checked(value,driver,folder, *, parent=None):
    # Feed the actual candidate report file so structural adversarial checks
    # are exercised even when an attacker reseals a modified inert fixture.
    (Path(folder)/"report.json").write_text(json.dumps(value))
    return _safe_to_continue(value,driver.cell,PIN,SYNTHETIC_PIN,design=driver.design,evidence_dir=folder,
                             parent_receipt=parent or parent_receipt(value))


class NativeMatrixTests(TestCase):
    def setup_driver(self,folder,design,channel="typed"):
        voice=InjectedVoice()
        canvas=FakeCanvas(voice,channel)
        driver=NativeJourney((design["id"],"forward",channel,SIZE),design,voice,folder,PIN,
                             launch_pin=SYNTHETIC_PIN,memory_probe=lambda:MEMORY, clock=lambda:0.)
        driver.bind_worker(canvas.proc)
        def checked(_):
            driver.build={"source_sha256":PIN,"artifact_inventory_complete":True,
                          "artifact_inventory_sha256":"b"*64,"model_expected_sha256":"c"*64,
                          "worker_verified_model_sha256":"c"*64,"schema":"drawvoice.diagnostic/v1",
                          "mode":"commands","model_state":"ready","stage":"startup","reason":"worker-ready",
                          "model_path":"/synthetic/model","model_bytes":123}
            return True
        driver._check_build=checked   # bypass provenance only in test adapter
        return canvas,driver

    def run_fake(self,canvas,driver,*,fault=None,overrides=None):
        plans={t["text"]:_reply(driver.design,t) for t in driver.turns}
        plans.update(overrides or {})
        with ExitStack() as stack:
            stack.enter_context(patch("drawvoice.endpoint_canvas.observe_frame",side_effect=lambda c:c.observe()))
            stack.enter_context(patch("m6_support.native_matrix.read_front_frame",side_effect=lambda c,f:c.image()))
            _controller_observers(stack,driver)
            for _ in range(150):
                canvas.advance(driver,plans)
                if fault is not None:fault(canvas,driver)
                driver.tick(canvas)
                if driver.done:break
        self.assertTrue(driver.done)

    def test_exact_cartesian_matrix_and_explicit_opt_in(self):
        cells=_matrix(load_corpus())
        self.assertEqual(len(cells),48)
        self.assertIn("stripe/alternate/injected_final/1280x720",cells)
        with TemporaryDirectory() as folder,patch.dict("os.environ",{"DRAWVOICE_TEST_M6_NATIVE_MATRIX":"0"}):
            dest=Path(folder)/"never"
            with self.assertRaises(SystemExit):
                main(["--all","--source-sha256",PIN,"--evidence",str(dest)])
            self.assertFalse(dest.exists())

    def test_injected_fake_state_machine_both_channels_with_captioned_preview_and_undo(self):
        for channel in ("typed","injected_final"):
            with self.subTest(channel=channel),TemporaryDirectory() as folder:
                canvas,driver=self.setup_driver(folder,tiny_captioned(),channel)
                self.run_fake(canvas,driver)
                self.assertIsNone(driver.failure,driver.failure)
                self.assertTrue(driver.confirm_cleanup())
                report=json.loads((Path(folder)/"report.json").read_text())
                self.assertTrue(report["complete"])
                self.assertTrue(checked(report,driver,folder))
                self.assertTrue(report["watchdog_cleanup_verified"])
                self.assertEqual(report["visual_review"],"pending")
                self.assertEqual(len(report["worker_calls"]),3)
                self.assertEqual(len(report["records"]),4)
                self.assertTrue(report["records"][2]["preview"]["approved"])
                self.assertEqual(len(report["records"][2]["preview"]["rows_pixels"]),4)
                self.assertTrue(all(report["recovery"].values()))
                self.assertEqual(len(canvas.controller.board.edges),0)

    def test_preview_authorship_checks_and_pixels(self):
        d=tiny_captioned();step=d["scripts"]["forward"][2]
        with TemporaryDirectory() as folder:
            canvas,driver=self.setup_driver(folder,d)
            board=canvas.controller.board
            board.apply({"revision":0,"ops":[
                dict(op="add",id="n1",kind="box",label=d["nodes"][0]["label"]),
                dict(op="add",id="n2",kind="box",label=d["nodes"][1]["label"])]})
            bindings={n["id"]:f"n{i+1}" for i,n in enumerate(d["nodes"])}
            doc,rows=expected_link(board,d,step,bindings)
            p=NS(document=json.dumps(doc),rows=rows)
            self.assertTrue(exact_preview(p,board,d,step,bindings))
            for key,value in (("caption","data: invented"),("heads","both"),("label","Wrong"),("from","n2")):
                bad=deepcopy(doc);bad["ops"][0][key]=value;p.document=json.dumps(bad)
                self.assertFalse(exact_preview(p,board,d,step,bindings))
            p.document=json.dumps(doc);p.rows=(rows[1],rows[0],rows[2])
            self.assertFalse(exact_preview(p,board,d,step,bindings))
            p.rows=rows;canvas.shown_proposal=p;canvas.paint()
            recs,button=preview_pixels(canvas,p,canvas.image())
            self.assertEqual(len(recs),4); self.assertEqual(button["text"],"Approve")
            canvas.chrome.submobjects[-1].text="Caption not actually painted"
            with self.assertRaises(ValueError):preview_pixels(canvas,p,canvas.image())
            canvas.paint()
            with self.assertRaises(ValueError):preview_pixels(canvas,p,Image.new("RGB",SIZE,"white"))

    def test_focus_worker_retry_missing_content_refused_without_acceptance(self):
        def lose(c,d):
            if d.issued:c.focus=False
        def replace(c,d):
            if d.issued:c.planner.proc=NS(pid=456)
        def retry(c,d):
            if d.issued and c.controller.board.revision==1:
                c.controller.last_diagnostic=ModelDiagnostic("commands",2,"frame-acknowledged","typed")
        def pixels(c,d):
            if d.issued and c.controller.board.revision==1:
                c.drawn.submobjects=[]
        def alternate_lane(c,d):
            if d.issued:
                d.observe_endpoint_call({"kind":"exact-existing","request_id":"unexpected"})
        for fault,reason in ((lose,"focus-or-frame-lost"),(replace,"worker-identity"),
                              (retry,"missing-first-attempt-frame-receipt"),(pixels,"frame-capture"),
                              (alternate_lane,"unexpected-endpoint-lane")):
            with self.subTest(reason=reason),TemporaryDirectory() as folder:
                canvas,driver=self.setup_driver(folder,tiny_captioned())
                self.run_fake(canvas,driver,fault=fault)
                self.assertEqual(driver.failure,reason)
                driver.confirm_cleanup()
                report=json.loads((Path(folder)/"report.json").read_text())
                self.assertFalse(report["complete"])
                self.assertFalse(checked(report,driver,folder))

    def test_failure_before_approval_does_not_click(self):
        def wrong_rows(c,d):
            p=c.shown_proposal
            if p is not None:
                # Mismatch the actually painted text while leaving the
                # Controller proposal and expected document unchanged.
                next(o for o in c.chrome.submobjects if o.text==p.rows[-1]).text="invented"
        with TemporaryDirectory() as folder:
            canvas,driver=self.setup_driver(folder,tiny_captioned())
            self.run_fake(canvas,driver,fault=wrong_rows)
            self.assertEqual(driver.failure,"frame-capture")
            self.assertFalse(canvas.controller.board.edges)
            self.assertFalse(driver.preview["approved"])

    def test_cleanup_does_not_compete_with_stock_reaper_or_credit_live_worker(self):
        with TemporaryDirectory() as folder:
            canvas,driver=self.setup_driver(folder,tiny_captioned())
            self.run_fake(canvas,driver)
            # Simulate a contradictory finished receipt while Popen remains live.
            canvas.proc.returncode=None
            with patch("m6_support.native_matrix.time.monotonic",side_effect=[0.,6.]):
                self.assertFalse(driver.confirm_cleanup())
            report=json.loads((Path(folder)/"report.json").read_text())
            self.assertEqual(report["failure"],"worker-cleanup-timeout")
            self.assertFalse(report["worker_cleanup_verified"])
            self.assertFalse(report["watchdog_cleanup_verified"])
            self.assertFalse(report["complete"])

    def test_memory_denial_and_second_model_worker_rejected(self):
        with TemporaryDirectory() as folder:
            voice=InjectedVoice()
            with self.assertRaises(RuntimeError):
                NativeJourney(("youtube","forward","typed",SIZE),tiny_captioned(),voice,folder,PIN,
                              memory_probe=lambda:dict(MEMORY,pressure_level=2))
            canvas,driver=self.setup_driver(folder,tiny_captioned())
            with self.assertRaises(RuntimeError):driver.bind_worker(NS(pid=456))

    def test_guard_failure_cannot_be_credited_even_after_correct_frames(self):
        with TemporaryDirectory() as folder:
            canvas,driver=self.setup_driver(folder,tiny_captioned())
            self.run_fake(canvas,driver)
            self.assertIsNone(driver.failure)
            canvas.planner.memory_receipt["reason"]="host_pressure"
            self.assertFalse(driver.confirm_cleanup())
            report=json.loads((Path(folder)/"report.json").read_text())
            self.assertFalse(report["complete"])
            self.assertFalse(report["watchdog_cleanup_verified"])
            self.assertEqual(report["failure"],"watchdog-cleanup-unverified")

    def test_history_redo_and_allocator_tampering_cannot_be_credited(self):
        faults=(lambda b:b.history.clear(),
                lambda b:b.redo_history.append(b.snapshot()),
                lambda b:b.next_ids.update(n=99),
                lambda b:b.next_labels.update(Arrow=99))
        for fault in faults:
            with TemporaryDirectory() as folder:
                canvas,driver=self.setup_driver(folder,tiny_captioned())
                def tamper(c,d):
                    if d.issued and c.controller.board.revision==1:
                        fault(c.controller.board)
                self.run_fake(canvas,driver,fault=tamper)
                self.assertEqual(driver.failure,"wrong-transaction-ledger")
                driver.confirm_cleanup()
                self.assertFalse(json.loads((Path(folder)/"report.json").read_text())["complete"])

    def test_only_verified_nonmutating_model_abstention_can_continue_matrix(self):
        with TemporaryDirectory() as folder:
            canvas,driver=self.setup_driver(folder,tiny_captioned())
            self.run_fake(canvas,driver,overrides={driver.turns[0]["text"]:{"v":"none","ops":[]}})
            self.assertEqual(driver.failure,"first-attempt:abstain")
            self.assertTrue(driver.confirm_cleanup())
            report=json.loads((Path(folder)/"report.json").read_text())
            self.assertTrue(checked(report,driver,folder))
            for reason in ("worker-unavailable","worker-not-ready","deadline","frame-failed",
                           "frame-expired","frame-stale","validation-error","proposal-unwitnessed"):
                bad=deepcopy(report);bad["failure"]="first-attempt:"+reason
                bad["records"][-1]["diagnostic"]["reason"]=reason
                self.assertFalse(checked(bad,driver,folder,parent=parent_receipt(report)))
            for key in ("diagnostic","model_calls","ledger_after"):
                bad=deepcopy(report);bad["records"][-1].pop(key)
                self.assertFalse(checked(bad,driver,folder,parent=parent_receipt(report)))

    def test_all_first_visible_outcomes_reject_coherent_late_model_and_ack(self):
        def continuous_guard(value,delay):
            value['child_clock']['reported_ns']=delay
            template=value['watchdog_rows'][0]
            history=[{**template,'elapsed_ms':t+1} for t in range(0,delay//1_000_000+1,250)]
            value['watchdog_rows']=history
            value['watchdog_memory_receipt'].update(samples=len(history),recent_samples=history[-32:])
            self.assertTrue(_watchdog_journal_ok(history,value['watchdog_memory_receipt'],MEMORY['physical_bytes'],value['child_clock']))
        def shifted(value,delay,slow_model):
            bad=deepcopy(value)
            first=bad['worker_calls'][0]
            if slow_model:
                first['returned_ns']+=delay
                for row in first['responses']:
                    row['received_ns']+=delay;row['reported_ns']+=delay
            for call in bad['worker_calls'][1:]:
                call['observed_ns']+=delay;call['returned_ns']+=delay
                for k in call['dispatch']:call['dispatch'][k]+=delay
                for row in call['responses']:
                    row['received_ns']+=delay;row['reported_ns']+=delay
                for row in call['validation']:
                    for k in ('started_ns','ended_ns','controller_deadline_ns'):row[k]+=delay
            for image in bad['images'][1:]:image['observed_ns']+=delay
            for i,record in enumerate(bad['records']):
                if i:record['issued_ns']+=delay
                record['frame']['observed_ns']+=delay
                preview=record.get('preview')
                if preview:
                    preview['observed_ns']+=delay
                    for k in preview['host_timing']:preview['host_timing'][k]+=delay
            continuous_guard(bad,delay)
            return bad
        with TemporaryDirectory() as folder:
            canvas,driver=self.setup_driver(folder,tiny_captioned())
            self.run_fake(canvas,driver);self.assertTrue(driver.confirm_cleanup())
            report=json.loads((Path(folder)/'report.json').read_text())
            self.assertTrue(checked(report,driver,folder))
            for slow_model in (True,False):
                # Positive control: all later calls/frames/budgets shift with a
                # genuine continuous watch journal; no unrelated chain failure.
                on_time=shifted(report,1_000_000_000,slow_model)
                self.assertTrue(checked(on_time,driver,folder))
                late=shifted(report,5_000_000_000,slow_model)
                self.assertFalse(checked(late,driver,folder))
            slow_return=shifted(report,2_500_000_000,True)
            timely_ack=shifted(report,2_500_000_000,False)
            self.assertFalse(checked(slow_return,driver,folder))
            self.assertTrue(checked(timely_ack,driver,folder))
        with TemporaryDirectory() as folder:
            canvas,driver=self.setup_driver(folder,tiny_captioned())
            self.run_fake(canvas,driver,overrides={driver.turns[0]['text']:{'v':'none','ops':[]}})
            self.assertTrue(driver.confirm_cleanup());report=json.loads((Path(folder)/'report.json').read_text())
            self.assertTrue(checked(report,driver,folder))
            for delay,expected in ((1_000_000_000,True),(5_000_000_000,False)):
                bad=deepcopy(report);bad['records'][0]['settled_ns']=delay
                bad['records'][0]['refusal_frame']['observed_ns']=delay;bad['images'][-1]['observed_ns']=delay
                continuous_guard(bad,delay)
                self.assertEqual(checked(bad,driver,folder),expected)
            bad=deepcopy(report);bad['records'][0]['refusal_frame']['status_pixels']['text']='Forged refusal'
            self.assertFalse(checked(bad,driver,folder))

    def test_watchdog_receipt_rejects_malformed_rows_and_independent_cap(self):
        with TemporaryDirectory() as folder:
            canvas,driver=self.setup_driver(folder,tiny_captioned())
            self.run_fake(canvas,driver)
            self.assertTrue(driver.confirm_cleanup())
            report=json.loads((Path(folder)/"report.json").read_text())
            receipt=report["watchdog_memory_receipt"]
            physical=MEMORY["physical_bytes"]
            def ok(row):
                return _watchdog_ok(row,finished=True,physical_bytes=physical)
            self.assertTrue(ok(receipt))
            for field,value in (("peak_worker_rss_bytes",36*1024**3+1),
                                ("samples",2),("peak_worker_rss_bytes",1),
                                ("min_host_headroom_proxy_bytes",physical+1),
                                ("recent_samples",[{}]),("recent_samples",[]),
                                ("samples",True),("reason","host_pressure")):
                with self.subTest(field=field,value=value):
                    bad=deepcopy(receipt);bad[field]=value
                    self.assertFalse(ok(bad))
            for field,value in (("worker_rss_bytes",999*1024**3),("worker_rss_bytes",None),
                                ("pressure_level",2),("swap_growth_bytes",1),
                                ("host_headroom_proxy_bytes",1),("elapsed_ms",-1)):
                bad=deepcopy(receipt);bad["recent_samples"][0][field]=value
                self.assertFalse(ok(bad))
            self.assertFalse(_watchdog_ok(receipt,finished=True,physical_bytes=0))

    def test_complete_cell_refuses_missing_records_and_tampered_chain(self):
        with TemporaryDirectory() as folder:
            canvas,driver=self.setup_driver(folder,tiny_captioned())
            self.run_fake(canvas,driver)
            self.assertTrue(driver.confirm_cleanup())
            report=json.loads((Path(folder)/"report.json").read_text())
            def valid(value):
                return checked(value,driver,folder,parent=parent_receipt(report))
            self.assertTrue(valid(report))
            self.assertFalse(_safe_to_continue(report,driver.cell,PIN))
            for key,value in (("records",[]),("images",[]),("recovery",{}),
                              ("recovery_artifacts",{}),("initial_frame",None),
                              ("score",{"public_graph_exact":True}),("worker_pid",None),
                              ("memory",[]),("schema","drawvoice.public-native-cell/v1")):
                bad=deepcopy(report);bad[key]=value
                self.assertFalse(valid(bad),key)
            for mutate in (
                lambda d:d["records"][0].update(text="invented"),
                lambda d:d["records"][0]["ledger_after"].update(sha256="0"*64),
                lambda d:d["records"][1].update(issued_frame=0),
                lambda d:d["records"][2]["preview"].update(approved=False),
                lambda d:d["records"][2]["preview"]["rows_pixels"][0].update(sha256="0"*64),
                lambda d:d["records"][2]["preview"].update(approve_hit=[0,0,0,0]),
                lambda d:d["records"][-1]["graph"].update(revision=7),
                lambda d:d["worker_calls"][1].update(id=d["worker_calls"][0]["id"]),
                lambda d:d["worker_calls"][0].update(text_sha256="0"*64),
                lambda d:d["images"][0].update(frame=999),
                lambda d:d["score"].update(first_nonpass=1),
            ):
                bad=deepcopy(report);mutate(bad)
                self.assertFalse(valid(bad))

    def test_actual_artifact_hash_and_bytes_are_required(self):
        with TemporaryDirectory() as folder:
            canvas,driver=self.setup_driver(folder,tiny_captioned())
            self.run_fake(canvas,driver)
            self.assertTrue(driver.confirm_cleanup())
            root=Path(folder)
            report=json.loads((root/"report.json").read_text())
            def valid(value):
                return checked(value,driver,folder,parent=parent_receipt(report))
            self.assertTrue(valid(report))
            for file in ("initial.png","turn-03-preview.png","undo.png","final.drawvoice.json","final.svg"):
                path=root/file; original=path.read_bytes()
                path.write_bytes(b"not the recorded artifact")
                self.assertFalse(valid(report),file)
                # Even a rehashed broken PNG or saved artifact must fail.
                bad=deepcopy(report); digest=sha256(path.read_bytes()).hexdigest()
                if file.endswith(".png"):
                    next(row for row in bad["images"] if row["file"]==file)["sha256"]=digest
                else:
                    key="svg" if file.endswith(".svg") else "saved_board"
                    bad["recovery_artifacts"][key].update(sha256=digest,bytes=path.stat().st_size)
                self.assertFalse(valid(bad),file)
                path.write_bytes(original)
                self.assertTrue(valid(report),file)
            path=root/"initial.png"; backup=root/"preserved-png"
            path.rename(backup);path.symlink_to(backup)
            self.assertFalse(valid(report))
            path.unlink();backup.rename(path)
            extra=root/"unaccounted.png";extra.write_bytes(b"extra")
            self.assertFalse(valid(report))
            extra.unlink()
            self.assertTrue(valid(report))

    def test_safe_refusal_requires_correct_observed_prefix_and_artifacts(self):
        with TemporaryDirectory() as folder:
            canvas,driver=self.setup_driver(folder,tiny_captioned())
            self.run_fake(canvas,driver,overrides={driver.turns[-1]["text"]:{"v":"none","ops":[]}})
            self.assertEqual(driver.failure,"first-attempt:abstain")
            self.assertTrue(driver.confirm_cleanup())
            report=json.loads((Path(folder)/"report.json").read_text())
            self.assertTrue(checked(report,driver,folder))
            bad=deepcopy(report);bad["records"][0]["graph"]["nodes"].clear()
            self.assertFalse(checked(bad,driver,folder,parent=parent_receipt(report)))

    def test_invalid_native_score_keeps_actual_drawn_object_denominator(self):
        with TemporaryDirectory() as folder:
            canvas,driver=self.setup_driver(folder,tiny_captioned())
            def wrong_extra(c,d):
                if d.issued and c.controller.board.revision==1:
                    c.controller.board.apply({"revision":1,"ops":[
                        {"op":"add","id":"n99","kind":"box","label":"Unexpected RAM cache"}]})
            self.run_fake(canvas,driver,fault=wrong_extra)
            self.assertEqual(driver.failure,"unexpected-extra-edit")
            report=json.loads((Path(folder)/"report.json").read_text())
            row=report["score"]["turns"][0]
            self.assertEqual(row["nodes"]["drawn"],2)
            self.assertEqual(row["nodes"]["matched"],0)
            self.assertEqual(row["nodes"]["precision"],0.0)
            self.assertFalse(report["complete"])

    def test_launch_inventory_changed_fails_before_child_popen_and_before_stock_app(self):
        corpus=load_corpus();cell=next(iter(_matrix(corpus).values()))
        pin={"source_sha256":PIN,"artifact_inventory_sha256":"b"*64,
             "fixture_manifest_sha256":"c"*64,"harness_sha256":{"scoring.py":"d"*64}}
        changed=deepcopy(pin);changed["harness_sha256"]["scoring.py"]="e"*64
        with patch("m6_support.native_matrix._launch_fingerprint",return_value=changed):
            with self.assertRaises(RuntimeError):_require_launch_fingerprint(PIN,pin)
            with TemporaryDirectory() as folder,patch.dict("os.environ",{"DRAWVOICE_TEST_M6_NATIVE_MATRIX":"1"}), \
                 patch("drawvoice.app.run_app") as app, patch("subprocess.Popen") as spawn:
                dest=Path(folder)/"child"
                with self.assertRaises(RuntimeError):run_cell(cell,corpus[cell[0]],dest,PIN,pin)
                self.assertFalse(dest.exists());app.assert_not_called();spawn.assert_not_called()
        # Parent first pin and pre-cell pin agree, then helper/scorer/fixture
        # change before Popen. No child may be launched.
        with TemporaryDirectory() as folder,patch.dict("os.environ",{"DRAWVOICE_TEST_M6_NATIVE_MATRIX":"1"}), \
             patch("m6_support.native_matrix._launch_fingerprint",side_effect=[pin,pin,changed,changed]), \
             patch("m6_support.native_matrix.host_sample",return_value=MEMORY),patch("subprocess.Popen") as spawn:
            dest=Path(folder)/"matrix"
            self.assertFalse(run_matrix([cell],corpus,dest,PIN))
            spawn.assert_not_called()
            result=json.loads((dest/"matrix.json").read_text())
            self.assertEqual(result["stop_reason"],"launch-inventory-changed")
            self.assertEqual(result["cells"][0]["status"],"unrun")

    def test_retina_actual_cocoa_logical_backing_and_stable_scale(self):
        with TemporaryDirectory() as folder:
            canvas,driver=self.setup_driver(folder,tiny_captioned())
            canvas.backing=canvas.window.size=(1600,900)
            self.run_fake(canvas,driver)
            self.assertIsNone(driver.failure);self.assertTrue(driver.confirm_cleanup())
            report=json.loads((Path(folder)/"report.json").read_text())
            self.assertTrue(checked(report,driver,folder))
            self.assertEqual(report["native_viewport"]["logical"],list(SIZE))
            self.assertEqual(report["native_viewport"]["backing"],[1600,900])
            self.assertTrue(all(row["size"]==[1600,900] for row in report["images"]))
            bad=deepcopy(report);bad["native_viewport"].update(scale=1)
            self.assertFalse(checked(bad,driver,folder,parent=parent_receipt(report)))
            path=Path(folder)/"non-native-aspect.png"
            pic=Image.new("RGB",(16,9),"white");pic.putpixel((0,0),(0,0,0));pic.save(path)
            with self.assertRaises(ValueError):
                _verify_png(Path(folder),{"file":path.name,"sha256":sha256(path.read_bytes()).hexdigest(),
                                         "size":[16,9],"frame":1,"worker_pid":123,"observed_ns":0},
                            driver.cell,path.name,1)
        with TemporaryDirectory() as folder:
            canvas,driver=self.setup_driver(folder,tiny_captioned())
            def resized(c,d):
                if d.issued:c.backing=c.window.size=(1600,900)
            self.run_fake(canvas,driver,fault=resized)
            self.assertEqual(driver.failure,"focus-or-frame-lost")

    def test_crop_verification_canonical_rgb_for_live_rgba_and_saved_png(self):
        from m6_support.native_matrix import _crop_evidence,_verify_crop,_pixel_box
        # GL front capture is RGBA; the saved parent PNG is decoded to RGB.
        # The same producer-owned crop, dimensions and visible RGB bytes
        # must be verified identically in either case.
        label=Text("PREVIEW ONLY",0,0,2.,.25)
        rgb=Image.new("RGB",(1600,900),"white")
        bounds=_pixel_box(label,rgb.size)
        l,t,r,b=bounds
        ImageDraw.Draw(rgb).rectangle((l+2,t+2,r-3,b-3),fill=(32,36,31))
        rgba=rgb.convert("RGBA")
        rgba.putalpha(Image.linear_gradient("L").resize(rgba.size))
        receipt=_crop_evidence(rgba,label.text,label)
        self.assertEqual(receipt,_crop_evidence(rgb,label.text,label))
        self.assertEqual(receipt["sha256"],sha256(rgb.crop(bounds).tobytes()).hexdigest())
        self.assertNotEqual(receipt["sha256"],sha256(rgba.crop(bounds).tobytes()).hexdigest())
        for image in (rgb,rgba):
            with self.subTest(valid_mode=image.mode):
                _verify_crop(image,receipt)
                _verify_crop(image,{**receipt,"object_id":"n1"},object_id=True)
                tampered=image.copy()
                pixel=(163,61,45,255) if image.mode=="RGBA" else (163,61,45)
                tampered.putpixel((l+3,t+3),pixel)
                with self.assertRaisesRegex(ValueError,"Crop hash or contrast mismatch"):
                    _verify_crop(tampered,receipt)
                with self.assertRaisesRegex(ValueError,"Invalid crop bounds"):
                    _verify_crop(image,{**receipt,"pixel_bounds":[-1,t,r,b]})
                with self.assertRaisesRegex(ValueError,"Crop hash or contrast mismatch"):
                    _verify_crop(image,{**receipt,"sha256":"0"*64})
        # Alpha-only contrast must not stand in for visible RGB text. Even
        # a correctly resealed uniform RGB crop remains a missing-glyph failure.
        alpha_only=Image.new("RGBA",rgba.size,(244,241,233,255))
        ImageDraw.Draw(alpha_only).rectangle((l+2,t+2,r-3,b-3),fill=(244,241,233,0))
        self.assertGreater(max(hi-lo for lo,hi in alpha_only.crop(bounds).getextrema()),20)
        blank={**receipt,"sha256":sha256(alpha_only.crop(bounds).convert("RGB").tobytes()).hexdigest()}
        with self.assertRaisesRegex(ValueError,"Crop hash or contrast mismatch"):
            _verify_crop(alpha_only,blank)
        with self.assertRaisesRegex(ValueError,"No contrast"):
            _crop_evidence(alpha_only,label.text,label)

    def test_wrapped_label_lines_count_capture_and_exact_receipt(self):
        from dataclasses import replace
        from drawvoice.board import Board
        from m6_support.native_matrix import graph_pixels,_verify_graph_image
        canvas=FakeCanvas(InjectedVoice(),"typed")
        board=canvas.controller.board
        board.apply({"revision":0,"ops":[
            {"op":"add","id":"n1","kind":"box","label":"Transcoding Workers","instances":3},
            {"op":"add","id":"n2","kind":"box","label":"Transcoding Worker Pool"},
        ]})
        canvas.paint()
        self.assertEqual([l.value for l in canvas.layout.nodes["n1"].labels],
                         ["Transcoding","Workers","×3"])
        self.assertEqual([l.value for l in canvas.layout.nodes["n2"].labels],
                         ["Transcoding","Worker Pool"])
        image=canvas.image().convert("RGB")
        rows=graph_pixels(canvas,board,image)
        want=[("n1","Transcoding"),("n1","Workers"),("n1","×3"),
              ("n2","Transcoding"),("n2","Worker Pool")]
        self.assertEqual([(r["object_id"],r["text"]) for r in rows],want)
        # Scene label omissions, substitutions, misplaced lines and extra ink
        # metadata are failures. The verifier still checks every actual Text.
        originals=canvas.drawn.submobjects
        for fault in ("missing","duplicate","wrong-count","misplaced","arbitrary-split"):
            with self.subTest(live=fault):
                texts=deepcopy(originals)
                if fault=="missing":texts.pop(1)
                elif fault=="duplicate":texts.append(deepcopy(texts[1]))
                elif fault=="wrong-count":texts[2].text="×4"
                elif fault=="misplaced":texts[1].y+=.25
                else:texts[0].text="Trans";texts[1].text="coding Workers"
                canvas.drawn.submobjects=texts
                with self.assertRaises(ValueError):graph_pixels(canvas,board,image)
        canvas.drawn.submobjects=originals
        # Even if all scene Text metadata is changed alongside a forged
        # layout, arbitrary concatenation/splitting is not a valid wrap.
        old=canvas.layout
        n=old.nodes["n1"];bad=replace(n,labels=(
            replace(n.labels[0],value="Trans"),
            replace(n.labels[1],value="coding Workers"),n.labels[2]))
        canvas.layout=replace(old,nodes={**old.nodes,"n1":bad})
        with self.assertRaisesRegex(ValueError,"lettering differs"):
            graph_pixels(canvas,board,image)
        canvas.layout=old
        # Pixel contrast is required on every distinct wrapped line.
        blank=image.copy();draw=ImageDraw.Draw(blank)
        l,t,r,b=rows[1]["pixel_bounds"];draw.rectangle((l,t,r-1,b-1),fill="white")
        with self.assertRaisesRegex(ValueError,"No contrast"):
            graph_pixels(canvas,board,blank)

        with TemporaryDirectory() as folder:
            root=Path(folder);path=root/"turn-01-ack.png";image.save(path)
            entry={"file":path.name,"frame":1,"worker_pid":123,"observed_ns":1,
                   "size":list(image.size),"sha256":sha256(path.read_bytes()).hexdigest()}
            picture={"frame":1,"observed_ns":1,"labels":rows,
                     "diagram_sha256":NativeJourney._board_pixels(image)}
            def verify(p):
                return _verify_graph_image(root,entry,("youtube","forward","typed",SIZE),
                                           path.name,p,board.snapshot())
            self.assertEqual(verify(picture),picture["diagram_sha256"])
            for fault in ("missing","duplicate","combined","wrong-id","wrong-count",
                          "reordered","same-text-wrong-object-crop","chrome-crop","bad-hash"):
                with self.subTest(parent=fault):
                    bad=deepcopy(picture);rs=bad["labels"]
                    if fault=="missing":rs.pop(1)
                    elif fault=="duplicate":rs[1]=deepcopy(rs[0])
                    elif fault=="combined":rs[0]["text"]="Transcoding Workers";rs.pop(1)
                    elif fault=="wrong-id":rs[1]["object_id"]="n2"
                    elif fault=="wrong-count":rs[2]["text"]="×4"
                    elif fault=="reordered":rs[0],rs[1]=rs[1],rs[0]
                    elif fault=="same-text-wrong-object-crop":
                        rs[0]["pixel_bounds"]=rs[3]["pixel_bounds"]
                        rs[0]["sha256"]=rs[3]["sha256"]
                    elif fault=="chrome-crop":
                        # Use a real, unrelated visible glyph with a matching
                        # crop hash to test spatial correspondence.
                        c=canvas.chrome.submobjects[0]
                        from m6_support.native_matrix import _pixel_box
                        box=list(_pixel_box(c,image.size))
                        rs[0]["pixel_bounds"]=box
                        rs[0]["sha256"]=sha256(image.crop(box).tobytes()).hexdigest()
                    else:rs[1]["sha256"]="0"*64
                    with self.assertRaises(ValueError):verify(bad)

    def test_forged_structural_svg_and_crops_to_unrelated_chrome_are_refused(self):
        from xml.etree import ElementTree as ET
        with TemporaryDirectory() as folder:
            canvas,driver=self.setup_driver(folder,tiny_captioned())
            self.run_fake(canvas,driver);self.assertTrue(driver.confirm_cleanup())
            root=Path(folder);report=json.loads((root/"report.json").read_text())
            self.assertTrue(checked(report,driver,folder))
            svg_path=root/"final.svg";old=svg_path.read_bytes()
            forged=ET.fromstring(old)
            # Preserve every expected ID, arrow marker and caption yet erase all
            # actual paths/outline geometry. The old tag-only matcher credited it.
            for elem in forged.iter():
                if elem.tag.endswith(("polyline","polygon")):elem.set("points","")
            raw=ET.tostring(forged);svg_path.write_bytes(raw)
            bad=deepcopy(report);bad["recovery_artifacts"]["svg"].update(bytes=len(raw),sha256=sha256(raw).hexdigest())
            self.assertFalse(checked(bad,driver,folder,parent=parent_receipt(report)))
            svg_path.write_bytes(old)
            for rec_index,path_name,crop_path in (
                    (0,"turn-01-ack.png",("frame","labels",0)),
                    (2,"turn-03-preview.png",("preview","rows_pixels",0))):
                bad=deepcopy(report);rec=bad["records"][rec_index]
                row=rec[crop_path[0]][crop_path[1]][crop_path[2]]
                with Image.open(root/path_name) as img:
                    box=[40,10,140,40];crop=img.crop(box).convert("RGB")
                    self.assertGreater(max(hi-lo for lo,hi in crop.getextrema()),20)
                    row["pixel_bounds"]=box;row["sha256"]=sha256(crop.tobytes()).hexdigest()
                self.assertFalse(checked(bad,driver,folder,parent=parent_receipt(report)))
            self.assertTrue(checked(report,driver,folder))

    def test_parent_memory_pid_guard_cadence_typed_recovery_and_build_binding(self):
        with TemporaryDirectory() as folder:
            canvas,driver=self.setup_driver(folder,tiny_captioned())
            self.run_fake(canvas,driver);self.assertTrue(driver.confirm_cleanup())
            report=json.loads((Path(folder)/"report.json").read_text())
            valid=lambda value,p=None:checked(value,driver,folder,parent=p or parent_receipt(report))
            self.assertTrue(valid(report))
            for mutate in (
                lambda p:p["before"].update(physical_bytes=64*1024**3,host_nonfile_proxy_bytes=55*1024**3),
                lambda p:p["after"].update(swap_used_bytes=1),
                lambda p:p.update(app_pid=p["app_pid"]+1),
                lambda p:p.update(started_ns=1),
            ):
                parent=parent_receipt(report);mutate(parent)
                self.assertFalse(valid(report,parent))
            for mutate in (
                lambda d:d["records"][-1]["graph"].update(extra="forged"),
                lambda d:d["recovery"].update(svg=1),
                lambda d:d["build"].update(artifact_inventory_complete=1),
                lambda d:d["build"].update(model_state="starting"),
                lambda d:d["build"].update(worker_verified_model_sha256="x"*64),
                lambda d:d["images"][0].update(worker_pid=456),
                lambda d:d["worker_calls"][0].update(worker_pid=456),
                lambda d:d["watchdog_rows"].clear(),
                lambda d:d["child_clock"].update(reported_ns=99_000_000_000),
            ):
                bad=deepcopy(report);mutate(bad);self.assertFalse(valid(bad))
            history=deepcopy(report["watchdog_rows"])
            history.append({**history[0],"elapsed_ms":9000})
            receipt=deepcopy(report["watchdog_memory_receipt"])
            receipt.update(samples=2,recent_samples=history)
            self.assertFalse(_watchdog_journal_ok(history,receipt,MEMORY["physical_bytes"],report["child_clock"]))

    def test_reseal_every_artifact_at_verification_boundary(self):
        from m6_support import native_matrix as m
        with TemporaryDirectory() as folder:
            canvas,driver=self.setup_driver(folder,tiny_captioned())
            self.run_fake(canvas,driver);self.assertTrue(driver.confirm_cleanup())
            root=Path(folder);report=json.loads((root/"report.json").read_text())
            self.assertTrue(checked(report,driver,folder))
            original=m._accounted_cell
            def tamper(*args,**kwargs):
                result=original(*args,**kwargs)
                self.assertTrue(result)
                # Tamper after the initial full validation, before final seal.
                (root/"turn-01-ack.png").write_bytes(b"changed following verified observation")
                return result
            with patch.object(m,"_accounted_cell",side_effect=tamper):
                self.assertFalse(checked(report,driver,folder,parent=parent_receipt(report)))
