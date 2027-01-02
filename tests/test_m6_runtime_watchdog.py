"""M6 resource-guard controls with inert process/host probes. No NPU launch."""
from __future__ import annotations

from contextlib import ExitStack
import io
import os
from pathlib import Path
import subprocess
import tempfile
import threading
import time
import unittest
from unittest.mock import patch

from drawvoice import runtime_watchdog as rw
from drawvoice import planner as p
from drawvoice.board import Rejected
from drawvoice.runtime_guard import GIB


BASE = {"physical_bytes": 48 * GIB, "host_nonfile_proxy_bytes": 20 * GIB,
        "host_headroom_proxy_bytes": 28 * GIB, "swap_used_bytes": 0, "pressure_level": 1}


class FakeChild:
    def __init__(self, pid, fd=None, *, stuck=False):
        self.pid = pid
        self.read_fd = os.dup(fd) if fd is not None else None
        self.stdin = io.BytesIO()
        self.stdout = io.BytesIO()
        self.stderr = None
        self.dead = False
        self.stuck = stuck
        self.signals = []
        self.done = threading.Event()

    def poll(self):
        return 0 if self.dead else None

    def terminate(self):
        self.signals.append("terminate")
        if not self.stuck:
            self.dead = True

    def kill(self):
        self.signals.append("kill")
        if not self.stuck:
            self.dead = True

    def wait(self, timeout):
        if not self.dead:
            raise subprocess.TimeoutExpired("inert child", timeout)
        self.done.set()
        return 0


def until(predicate, timeout=2):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if predicate():
            return True
        time.sleep(.005)
    return bool(predicate())


class WatchdogTests(unittest.TestCase):
    def test_host_bounds_counter_validation_and_exact_thresholds(self):
        self.assertRaises(rw.GuardFailure, rw.RuntimeWatchdog, {}, lambda *_: None, model_bytes=GIB)
        self.assertRaises(rw.GuardFailure, rw.RuntimeWatchdog, dict(BASE, pressure_level=2), lambda *_: None, model_bytes=GIB)
        self.assertRaises(rw.GuardFailure, rw.RuntimeWatchdog, dict(BASE, host_headroom_proxy_bytes=1), lambda *_: None, model_bytes=GIB)
        self.assertRaises(rw.GuardFailure, rw.RuntimeWatchdog, dict(BASE, swap_used_bytes=True), lambda *_: None, model_bytes=GIB)
        guard = rw.RuntimeWatchdog(BASE, lambda *_: None, model_bytes=GIB)
        at_reserve = dict(BASE, host_nonfile_proxy_bytes=41*GIB, host_headroom_proxy_bytes=7*GIB)
        child = FakeChild(123)
        guard.attach(child)
        identity = (child.pid, os.getpid(), "Wed Jan 1 00:00:00 2027")
        with patch.object(rw, "_host", return_value=BASE), patch.object(rw, "_child_identity", return_value=rw._ChildObservation(identity,GIB)):
            guard._sample()
        guard.release(child)
        with patch.object(rw, "_host", return_value=at_reserve), patch.object(rw, "_child_identity", return_value=rw._ChildObservation(identity,36*GIB)):
            guard._sample()
        self.assertTrue(guard.permits(child))
        self.assertEqual(guard.stats()["peak_worker_rss_bytes"],36*GIB)
        for host, rss, code in [
            (dict(at_reserve,host_nonfile_proxy_bytes=41*GIB+1,host_headroom_proxy_bytes=7*GIB-1),36*GIB,"desktop_reserve"),
            (dict(BASE,pressure_level=2),GIB,"host_pressure"),
            (dict(BASE,swap_used_bytes=1),GIB,"swap_growth"),
            (dict(BASE,physical_bytes=49*GIB,host_headroom_proxy_bytes=29*GIB),GIB,"host_size_changed"),
            (BASE,36*GIB+1,"worker_rss_limit"),
        ]:
            with self.subTest(code=code), patch.object(rw, "_host", return_value=host), patch.object(rw, "_child_identity", return_value=rw._ChildObservation(identity,rss)):
                with self.assertRaisesRegex(rw.GuardFailure,code):
                    guard._sample()

    def test_worker_identity_probe_strict_no_matching_foreign_or_empty_ps(self):
        child = FakeChild(123)
        good = f"123 {os.getpid()} Fri Jan  1 12:34:56 2027 4096\n"
        with patch.object(rw,"_output",return_value=good) as output:
            observation=rw._child_identity(child)
            identity,rss=observation.identity,observation.rss
        self.assertEqual(identity[:2],(123,os.getpid()))
        self.assertEqual(rss,4096*1024)
        self.assertEqual(output.call_args.args[0][:3],["/bin/ps","-p","123"])
        for bad,message in [(good.replace("123 ","456 ",1),"worker_identity_changed"),
                            (good.replace(f" {os.getpid()} "," 1 "),"worker_identity_changed"),
                            ("", "worker_identity_unavailable"),(good.replace("4096","0"),"worker_identity_unavailable")]:
            with self.subTest(bad=bad), patch.object(rw,"_output",return_value=bad):
                with self.assertRaisesRegex(rw.GuardFailure,message):
                    rw._child_identity(child)
        with patch.object(rw,"_output",side_effect=PermissionError):
            with self.assertRaisesRegex(rw.GuardFailure,"worker_identity_unavailable"):
                rw._child_identity(child)
        child.dead=True
        with patch.object(rw,"_output") as output:
            with self.assertRaisesRegex(rw.GuardFailure,"worker_exited"):
                rw._child_identity(child)
        output.assert_not_called()

    def test_retirement_disappearance_requires_exact_child_exit_confirmation(self):
        good=f"123 {os.getpid()} Fri Jan 1 12:34:56 2027 4096\n"
        disappearance=("", good.replace("4096","0"),
                       subprocess.CalledProcessError(1,["ps"],output="",stderr=""))
        for observation in disappearance:
            for retiring,settles in ((True,True),(True,False),(False,True)):
                with self.subTest(observation=str(observation),retiring=retiring,settles=settles):
                    child=FakeChild(123)
                    guard=rw.RuntimeWatchdog(BASE,lambda *_:None,model_bytes=GIB)
                    guard.attach(child)
                    with patch.object(rw,"_host",return_value=BASE), patch.object(rw,"_output",return_value=good):
                        guard._sample()
                    guard.release(child)
                    if retiring:
                        guard.begin_retirement()
                    def wait(timeout):
                        self.assertGreater(timeout,0)
                        self.assertLessEqual(timeout,rw.INTERVAL)
                        if not settles:
                            raise subprocess.TimeoutExpired("inert status not published",timeout)
                        # Simulate poll() reporting None until the concurrent
                        # Popen waiter publishes the exact child's exit status.
                        child.dead=True
                        return 0
                    result={"side_effect":observation} if isinstance(observation,Exception) else {"return_value":observation}
                    with patch.object(child,"wait",side_effect=wait) as waited, \
                         patch.object(rw,"_host",return_value=BASE), patch.object(rw,"_output",**result):
                        if retiring and settles:
                            guard._sample()
                            self.assertIsNone(guard.stats()["reason"])
                            self.assertEqual(guard.stats()["peak_worker_rss_bytes"],4096*1024)
                            self.assertIsNone(guard.stats()["recent_samples"][-1]["worker_rss_bytes"])
                            guard.finish()
                            self.assertTrue(guard.stats()["finished"])
                        else:
                            with self.assertRaisesRegex(rw.GuardFailure,"worker_identity_unavailable"):
                                guard._sample()
                            self.assertEqual(guard.stats()["reason"],"worker_identity_unavailable")
                        self.assertEqual(waited.call_count,int(retiring))
                        self.assertFalse(guard.permits(child))

    def test_retirement_never_excuses_other_probe_failures(self):
        good=f"123 {os.getpid()} Fri Jan 1 12:34:56 2027 4096\n"
        failures=[(PermissionError("not permitted"),"worker_identity_unavailable"),
                  (subprocess.TimeoutExpired("inert ps",.75),"worker_identity_unavailable"),
                  (subprocess.CalledProcessError(1,["ps"],output="",stderr="denied"),"worker_identity_unavailable"),
                  ("malformed", "worker_identity_unavailable"),
                  (good.replace("4096","-1"),"worker_identity_unavailable"),
                  (good.replace("123 ","456 ",1).replace("4096","0"),"worker_identity_changed"),
                  (good.replace("12:34:56","12:34:57").replace("4096","0"),"worker_identity_changed")]
        for observation,reason in failures:
            with self.subTest(reason=reason,observation=str(observation)):
                child=FakeChild(123)
                guard=rw.RuntimeWatchdog(BASE,lambda *_:None,model_bytes=GIB)
                guard.attach(child)
                with patch.object(rw,"_host",return_value=BASE), patch.object(rw,"_output",return_value=good):
                    guard._sample()
                guard.release(child)
                guard.begin_retirement()
                result={"side_effect":observation} if isinstance(observation,Exception) else {"return_value":observation}
                with patch.object(child,"wait",return_value=0) as waited, \
                     patch.object(rw,"_host",return_value=BASE), patch.object(rw,"_output",**result):
                    with self.assertRaisesRegex(rw.GuardFailure,reason):
                        guard._sample()
                    waited.assert_not_called()
                self.assertEqual(guard.stats()["reason"],reason)
                self.assertFalse(guard.permits(child))

    def test_parsed_positive_row_checked_before_confirmed_exit_exemption(self):
        good=f"123 {os.getpid()} Fri Jan 1 12:34:56 2027 4096\n"
        at_cap=36*GIB
        over_cap=at_cap+1024  # ps reports KiB, not individual bytes.
        cases=[
            (True,good.replace("4096",str(at_cap//1024)),at_cap,None),
            (True,good.replace("4096",str(over_cap//1024)),over_cap,"worker_rss_limit"),
            (True,good.replace("12:34:56","12:34:57"),4096*1024,"worker_identity_changed"),
            (False,good,4096*1024,"worker_exited"),
            (False,good.replace("4096",str(over_cap//1024)),over_cap,"worker_rss_limit"),
            (False,good.replace("12:34:56","12:34:57"),4096*1024,"worker_identity_changed"),
        ]
        for retiring,observed,rss,reason in cases:
            with self.subTest(retiring=retiring,rss=rss,reason=reason):
                child=FakeChild(123)
                guard=rw.RuntimeWatchdog(BASE,lambda *_:None,model_bytes=GIB)
                guard.attach(child)
                with patch.object(rw,"_host",return_value=BASE), patch.object(rw,"_output",return_value=good):
                    guard._sample()
                guard.release(child)
                if retiring:
                    guard.begin_retirement()
                def ps_then_exit(_):
                    # The selected row's evidence predates exit. A later
                    # terminal Popen.poll result cannot erase that observation.
                    child.dead=True
                    return observed
                with patch.object(rw,"_host",return_value=BASE), \
                     patch.object(rw,"_output",side_effect=ps_then_exit):
                    if reason is None:
                        guard._sample()
                    else:
                        with self.assertRaisesRegex(rw.GuardFailure,reason):
                            guard._sample()
                receipt=guard.stats()
                self.assertEqual(receipt["recent_samples"][-1]["worker_rss_bytes"],rss)
                self.assertEqual(receipt["peak_worker_rss_bytes"],rss)
                self.assertEqual(receipt["reason"],reason)
                self.assertFalse(guard.permits(child))
                guard.finish()
                self.assertTrue(guard.stats()["finished"])

    def test_bounded_receipt_and_identity_changes(self):
        child=FakeChild(123)
        calls=[]
        guard=rw.RuntimeWatchdog(BASE,lambda *a:calls.append(a),model_bytes=GIB)
        guard.attach(child)
        with patch.object(rw,"_host",return_value=BASE), patch.object(rw,"_child_identity",return_value=rw._ChildObservation((123,os.getpid(),"one"),GIB)):
            for _ in range(rw.MAX_SAMPLES+10):
                guard._sample()
        stats=guard.stats()
        self.assertEqual(stats["samples"],rw.MAX_SAMPLES+10)
        self.assertEqual(len(stats["recent_samples"]),rw.MAX_SAMPLES)
        stats["recent_samples"][0]["worker_rss_bytes"]=0
        self.assertEqual(guard.stats()["recent_samples"][0]["worker_rss_bytes"],GIB)
        with patch.object(rw,"_host",return_value=BASE), patch.object(rw,"_child_identity",return_value=rw._ChildObservation((123,os.getpid(),"two"),GIB)):
            with self.assertRaisesRegex(rw.GuardFailure,"worker_identity_changed"):
                guard._sample()
        guard._fail("worker_identity_changed")
        guard._fail("host_pressure")
        self.assertEqual(len(calls),1)
        self.assertFalse(guard.permits(child))
        self.assertEqual(guard.stats()["reason"],"worker_identity_changed")

    def test_observed_fault_latched_before_callback_even_if_finish_interleaves(self):
        ident=(123,os.getpid(),"inert")
        cases=[
            (dict(BASE,pressure_level=2),None,"host_pressure"),
            (dict(BASE,swap_used_bytes=1),None,"swap_growth"),
            (dict(BASE,host_headroom_proxy_bytes=6*GIB,host_nonfile_proxy_bytes=42*GIB),None,"desktop_reserve"),
            (dict(BASE,host_headroom_proxy_bytes=11*GIB,host_nonfile_proxy_bytes=37*GIB),None,"projected_desktop_reserve"),
            ({},None,"invalid_host_sample"),
            (PermissionError("inert"),None,"host_counters_unavailable"),
            (BASE,rw.GuardFailure("worker_identity_unavailable"),"worker_identity_unavailable"),
            (BASE,rw._ChildObservation((123,os.getpid(),"changed"),GIB),"worker_identity_changed"),
            (BASE,rw._ChildObservation(ident,36*GIB+1),"worker_rss_limit"),
        ]
        for host,child_result,reason in cases:
            with self.subTest(reason=reason):
                child=FakeChild(123)
                calls=[]
                guard=rw.RuntimeWatchdog(BASE,lambda *a:calls.append(a),model_bytes=GIB)
                guard.attach(child)
                with patch.object(rw,"_host",return_value=BASE),patch.object(rw,"_child_identity",return_value=rw._ChildObservation(ident,GIB)):
                    guard._sample()
                self.assertTrue(guard.permits(child))
                detected=threading.Event()
                resume=threading.Event()
                failures=[]
                def observe():
                    try:
                        guard._sample()
                    except rw.GuardFailure as exc:
                        failures.append(str(exc))
                        detected.set()
                        resume.wait(2)
                        guard._fail(str(exc))
                host_mock={"side_effect":host} if isinstance(host,Exception) else {"return_value":host}
                child_mock=({"side_effect":child_result} if isinstance(child_result,Exception)
                            else {"return_value":child_result or rw._ChildObservation(ident,GIB)})
                with patch.object(rw,"_host",**host_mock),patch.object(rw,"_child_identity",**child_mock):
                    thread=threading.Thread(target=observe,daemon=True)
                    thread.start()
                    try:
                        self.assertTrue(detected.wait(1))
                        self.assertEqual(guard.stats()["reason"],reason)
                        self.assertFalse(guard.permits(child))
                        self.assertEqual(calls,[])
                        with self.assertRaisesRegex(rw.GuardFailure,reason):
                            guard.release(child)
                        guard.begin_retirement()
                        guard.finish()
                        self.assertEqual(guard.stats()["reason"],reason)
                        self.assertEqual(calls,[])
                    finally:
                        resume.set()
                        thread.join(2)
                self.assertFalse(thread.is_alive())
                self.assertEqual(failures,[reason])
                self.assertEqual(len(calls),1)
                self.assertEqual(calls[0][1],reason)
                self.assertEqual(guard.stats()["reason"],reason)

    def test_finish_waits_until_inflight_observed_fault_is_latched(self):
        entered=threading.Event()
        resume=threading.Event()
        calls=[]
        guard=rw.RuntimeWatchdog(BASE,lambda *a:calls.append(a),model_bytes=GIB)
        def bad_host():
            entered.set()
            resume.wait(2)
            return dict(BASE,pressure_level=2)
        with patch.object(rw,"_host",side_effect=bad_host):
            guard.start()
            try:
                self.assertTrue(entered.wait(1))
                guard.begin_retirement()
                guard.finish()
                self.assertFalse(guard.stats()["finished"])
            finally:
                resume.set()
            self.assertTrue(until(lambda:guard.stats()["finished"]))
        self.assertEqual(guard.stats()["reason"],"host_pressure")
        self.assertEqual(len(calls),1)
        self.assertFalse(guard.permits(None))


class PlannerGuardTests(unittest.TestCase):
    def setUp(self):
        self.stack=ExitStack()
        self.addCleanup(self.stack.close)
        self.temp=self.stack.enter_context(tempfile.TemporaryDirectory())
        model=Path(self.temp,"model"); model.write_bytes(b"inert fixture")
        self.host=BASE.copy()
        self.events=[]
        self.children=[]
        self.reads=[]
        self.identity_block=None
        self.identity_release=None
        self.identity_error=None
        self.stuck=False
        self.stack.enter_context(patch.object(p,"model_paths",return_value=(Path("/inert/python"),model,Path(self.temp))))
        self.stack.enter_context(patch.object(p.platform,"system",return_value="Darwin"))
        self.stack.enter_context(patch.object(p.platform,"machine",return_value="arm64"))
        self.stack.enter_context(patch.object(p,"require_admission",return_value=BASE))
        self.stack.enter_context(patch.object(rw,"INTERVAL",.01))
        self.stack.enter_context(patch.object(rw,"_host",side_effect=self.host_probe))
        self.stack.enter_context(patch.object(rw,"_child_identity",side_effect=self.child_probe))
        self.spawn=self.stack.enter_context(patch.object(p.subprocess,"Popen",side_effect=self.popen))
        self.stack.enter_context(patch.object(p.LocalPlanner,"_read",staticmethod(self.read)))
        self.owner=p.LocalPlanner()
        self.addCleanup(self.cleanup)

    def cleanup(self):
        if self.identity_release is not None:
            self.identity_release.set()
        self.owner.close()
        for child in self.children:
            if child.read_fd is not None:
                os.close(child.read_fd); child.read_fd=None
            child.dead=True
        watch=self.owner._last_watch
        if watch is not None:
            watch.finish()

    def host_probe(self):
        self.events.append("host")
        return dict(self.host)

    def child_probe(self, child):
        self.events.append("identity")
        if self.identity_block is not None:
            self.identity_block.set()
            self.identity_release.wait(1)
        if self.identity_error is not None:
            raise rw.GuardFailure(self.identity_error)
        if child.poll() is not None:
            raise rw.GuardFailure("worker_exited")
        return rw._ChildObservation((child.pid,os.getpid(),"inert"),GIB)

    def popen(self,*a,**kw):
        self.events.append("spawn")
        child=FakeChild(100+len(self.children),kw["pass_fds"][0],stuck=self.stuck)
        self.children.append(child)
        return child

    def read(self,child,inbox):
        result=os.read(child.read_fd,1)
        self.reads.append(result)
        if result==b"W":
            self.events.append("handshake")
            inbox.put(b'{"ready":true}\n')

    def test_monitor_precedes_spawn_and_handshake_stops_idle_owned_worker(self):
        self.owner.start()
        self.assertTrue(self.owner.ready)
        self.assertEqual(self.events[:4],["host","spawn","host","identity"])
        self.assertEqual(self.reads,[b"W"])
        self.assertLess(self.events.index("identity"),self.events.index("handshake"))
        self.owner.start()
        self.assertEqual(len(self.children),1)
        self.host["swap_used_bytes"]=1
        self.assertTrue(until(lambda:self.owner.state=="failed"))
        self.assertTrue(until(lambda:self.owner.memory_receipt["finished"]))
        self.assertEqual(self.children[0].signals,["terminate"])
        self.assertEqual(self.owner.memory_receipt["reason"],"swap_growth")
        self.assertEqual(self.owner.memory_receipt["max_swap_growth_bytes"],1)

    def test_unavailable_process_identity_prevents_model_start(self):
        self.identity_error="worker_identity_unavailable"
        with self.assertRaises(Rejected):
            self.owner.start()
        self.assertEqual(len(self.children),1)
        child=self.children[0]
        self.assertEqual(os.read(child.read_fd,1),b"")
        self.assertEqual(self.reads,[])
        self.assertTrue(until(lambda:child.done.is_set()))
        self.assertTrue(until(lambda:self.owner.memory_receipt["finished"]))
        self.assertEqual(self.owner.memory_receipt["reason"],"worker_identity_unavailable")

    def test_bad_baseline_no_spawn(self):
        with patch.object(p,"require_admission",return_value={}):
            with self.assertRaises(Rejected):
                self.owner.start()
        self.spawn.assert_not_called()

    def test_prelaunch_counter_failure_no_spawn(self):
        with patch.object(rw,"_host",side_effect=PermissionError):
            with self.assertRaises(Rejected):
                self.owner.start()
        self.spawn.assert_not_called()
        self.assertEqual(self.owner.memory_receipt["reason"],"host_counters_unavailable")

    def test_prelaunch_projection_rechecked_without_double_charging_running_model(self):
        self.host.update(host_headroom_proxy_bytes=11*GIB,host_nonfile_proxy_bytes=37*GIB)
        with self.assertRaises(Rejected):
            self.owner.start()
        self.spawn.assert_not_called()
        self.assertEqual(self.owner.memory_receipt["reason"],"projected_desktop_reserve")

    def test_inflight_reply_cannot_pass_after_resource_violation(self):
        self.owner.start()
        child=self.children[0]
        reader,writer=os.pipe()
        self.addCleanup(os.close,reader)
        child.stdin=os.fdopen(writer,"wb",buffering=0)
        def receive(*args):
            self.host["pressure_level"]=2
            self.assertTrue(until(lambda:self.owner.memory_receipt["reason"]=="host_pressure"))
            return {"request_id":9,"text":"inert response","metrics":{}}
        with patch.object(self.owner,"_receive",side_effect=receive):
            with self.assertRaises(Rejected):
                self.owner._exchange({"request_id":9},time.monotonic(),1.0)
        self.assertEqual(self.owner.state,"failed")
        self.assertEqual(self.owner.last_metrics,{})
        self.assertTrue(until(lambda:self.owner.memory_receipt["finished"]))
        self.assertEqual(child.signals,["terminate"])

    def test_guarded_write_rejects_fault_latched_after_planner_check(self):
        self.owner.start()
        child=self.children[0]
        guard=self.owner._watch
        reader,writer=os.pipe()
        self.addCleanup(os.close,reader)
        child.stdin.close()
        child.stdin=os.fdopen(writer,"wb",buffering=0)
        detected=threading.Event(); resume=threading.Event()
        original_fail=guard._fail
        checked=self.owner._require_fresh_locked
        def delayed_failure(reason):
            detected.set()
            resume.wait(2)
            original_fail(reason)
        def after_fresh_check(proc):
            checked(proc)
            if self.owner._state=="busy" and not detected.is_set():
                self.host["pressure_level"]=2
                self.assertTrue(detected.wait(1))
                self.assertEqual(guard.stats()["reason"],"host_pressure")
        # Let the real sampling daemon latch a bad host observation between
        # the planner freshness check and the actual write, with its callback
        # deliberately delayed. The old path sent the frame in this interval.
        with patch.object(guard,"_fail",side_effect=delayed_failure), \
             patch.object(self.owner,"_require_fresh_locked",side_effect=after_fresh_check), \
             patch.object(self.owner,"_receive",return_value={"request_id":9,"text":"inert","metrics":{}}) as receive:
            try:
                with self.assertRaises(Rejected):
                    self.owner._exchange({"request_id":9},time.monotonic(),2.0)
                self.assertTrue(detected.is_set())
                receive.assert_not_called()
            finally:
                resume.set()
            self.assertTrue(until(lambda:guard.stats()["finished"]))
        self.assertEqual(os.read(reader,256),b"")
        self.assertEqual(self.owner.state,"failed")
        self.assertEqual(self.owner.last_metrics,{})
        self.assertEqual(self.owner.memory_receipt["reason"],"host_pressure")
        self.assertEqual(child.signals,["terminate"])

    def test_cancel_during_probe_and_stale_callback_no_second_process_retired(self):
        self.identity_block=threading.Event()
        self.identity_release=threading.Event()
        errors=[]
        def start():
            try:self.owner.start()
            except Rejected:errors.append(True)
        t=threading.Thread(target=start,daemon=True)
        t.start()
        self.assertTrue(self.identity_block.wait(1))
        old=self.owner._watch; epoch=self.owner._epoch
        self.owner.cancel()
        self.identity_release.set()
        t.join(2)
        self.assertFalse(t.is_alive())
        self.assertEqual(errors,[True])
        self.assertEqual(os.read(self.children[0].read_fd,1),b"")
        self.assertTrue(until(lambda:old.stats()["finished"] and self.owner._retiring==0))
        self.identity_block=None; self.identity_release=None
        self.owner.start()
        self.owner._watch_failed(epoch,old,"swap_growth")
        self.assertTrue(self.owner.ready)
        self.assertEqual(self.children[1].signals,[])
        self.assertEqual(self.children[0].signals,["terminate"])

    def test_guarded_publish_rejects_latched_fault_before_delayed_callback(self):
        self.owner.start()
        epoch=self.owner.endpoint_epoch()
        guard=self.owner._watch
        called=[]
        self.assertTrue(self.owner.publish_if_current(epoch,lambda:called.append("ok") or True))
        self.assertFalse(self.owner.publish_if_current(epoch-1,lambda:called.append("stale") or True))
        self.assertEqual(called,["ok"])
        detected=threading.Event(); resume=threading.Event()
        original=guard._fail
        def delayed(reason):
            detected.set()
            resume.wait(2)
            original(reason)
        with patch.object(guard,"_fail",side_effect=delayed):
            self.host["pressure_level"]=2
            try:
                self.assertTrue(detected.wait(1))
                self.assertEqual(self.owner.memory_receipt["reason"],"host_pressure")
                self.assertFalse(self.owner.publish_if_current(epoch,lambda:called.append("bad") or True))
                self.assertEqual(called,["ok"])
            finally:
                resume.set()
            self.assertTrue(until(lambda:self.owner.memory_receipt["finished"]))
        self.assertEqual(self.owner.memory_receipt["reason"],"host_pressure")
        self.assertEqual(self.children[0].signals,["terminate"])

    def test_guarded_publish_linearizes_short_ack_before_later_failure(self):
        self.owner.start()
        epoch=self.owner.endpoint_epoch()
        guard=self.owner._watch
        entered=threading.Event(); sampling=threading.Event(); sampled=threading.Event()
        allow_result=threading.Event(); resume=threading.Event()
        completed=[]
        def host():
            sampling.set()
            allow_result.wait(2)
            sampled.set()
            return dict(BASE,pressure_level=2)
        def publish():
            entered.set()
            resume.wait(2)
            completed.append("acked")
            return True
        result=[]
        thread=threading.Thread(target=lambda:result.append(self.owner.publish_if_current(epoch,publish)),daemon=True)
        with patch.object(rw,"_host",side_effect=host):
            self.assertTrue(sampling.wait(1))
            thread.start()
            try:
                self.assertTrue(entered.wait(1))
                allow_result.set()
                self.assertTrue(sampled.wait(1))
                # The sample can't be classified or published while the ACK owns
                # the watchdog lock. Release this deliberately blocked test ACK.
                self.assertEqual(completed,[])
            finally:
                allow_result.set()
                resume.set()
                thread.join(2)
            self.assertFalse(thread.is_alive())
            self.assertTrue(until(lambda:guard.stats()["reason"]=="host_pressure"))
        self.assertEqual(result,[True])
        self.assertEqual(completed,["acked"])
        self.assertFalse(self.owner.publish_if_current(epoch,lambda:completed.append("late") or True))
        self.assertEqual(completed,["acked"])

    def test_failed_cleanup_keeps_guard_and_blocks_new_worker(self):
        self.stuck=True
        self.owner.start()
        self.host["pressure_level"]=2
        self.assertTrue(until(lambda:self.owner.memory_receipt["cleanup_unconfirmed"]))
        self.assertEqual(self.children[0].signals,["terminate","kill"])
        self.assertFalse(self.owner.memory_receipt["finished"])
        with self.assertRaises(Rejected):
            self.owner.start()
        self.assertEqual(len(self.children),1)
        self.assertEqual(self.owner.memory_receipt["reason"],"host_pressure")


if __name__=="__main__":
    unittest.main()
