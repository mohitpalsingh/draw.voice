"""Inert handoff controls. Never opens a LaunchServices app or model."""
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import Mock, patch
import os
import py_compile
import stat
import subprocess
import sys

from m6_support import launchservices as ls

CELL="youtube/forward/typed/800x450"
PIN={"source_sha256":"a"*64,"fixture_manifest_sha256":"b"*64}
PID,WORKER=1000,2000


def prepare(folder):
    root=Path(folder).resolve()
    repo=root/"repo";repo.mkdir()
    py=repo/".venv/bin/python";py.parent.mkdir(parents=True);py.write_bytes(b"inert")
    evidence=root/CELL.replace("/","-")
    calls=[]
    def compiler(argv,**kw):
        calls.append(argv)
        if argv[0]=="/usr/bin/clang":
            Path(argv[-1]).write_bytes(b"synthetic binary")
        elif argv[0]=="/usr/bin/codesign" and argv[1]=="--force":
            resources=Path(argv[-1])/"Contents/_CodeSignature/CodeResources"
            resources.parent.mkdir();resources.write_bytes(b"synthetic signature")
        return SimpleNamespace(returncode=0)
    wrapper=ls._prepare(CELL,evidence,PIN["source_sha256"],PIN,30,
                        repo=repo,python=py,home=root,run=compiler)
    return wrapper,calls


def receipts(w):
    cfg=w.config;root=w.root
    ls._create(root/"launch.pid",f"{PID}\n".encode())
    exe=ls._base(cfg,w.config_sha,"drawvoice.launchservices-exec/v1",PID)
    exe.update(python=cfg["python"],cwd=cfg["repo"],venv=cfg["venv"],argv=cfg["argv"],
               pycache_prefix=cfg["pycache_prefix"],dont_write_bytecode=True,
               started_utc="2027-01-01T00:00:00+00:00")
    ls._record(root/"exec.json",exe)
    evidence=Path(cfg["evidence"]);evidence.mkdir()
    report={"cell":CELL,"source_pin":PIN["source_sha256"],"launch_pin":PIN,"app_pid":PID,"worker_pid":WORKER,
            "worker_cleanup_verified":True,"watchdog_cleanup_verified":True}
    ls._record(evidence/"report.json",report)
    exit=ls._base(cfg,w.config_sha,"drawvoice.launchservices-exit/v1",PID)
    exit.update(status=0,finished_utc="2027-01-01T00:00:05+00:00",
                worker_pid=WORKER,worker_reaped=True,
                report_sha256=ls._digest((evidence/"report.json").read_bytes()),cancelled=False)
    ls._record(root/"exit.json",exit)
    return exe,exit,report


class LaunchServicesTests(TestCase):
    def test_preparation_compiles_signs_and_pins_without_opening(self):
        with TemporaryDirectory() as tmp:
            w,calls=prepare(tmp)
            self.assertEqual([c[0] for c in calls],["/usr/bin/clang","/usr/bin/codesign","/usr/bin/codesign"])
            self.assertFalse(Path(w.config["evidence"]).exists())
            self.assertFalse((w.root/"launch.pid").exists())
            source=(w.root/"launcher.c").read_text()
            self.assertIn("O_EXCL|O_NOFOLLOW",source)
            self.assertIn("execve(PYTHON",source)
            self.assertIn('PYTHON,"-B","-X","pycache_prefix=" PYCACHE,"-c",BOOT,NULL',source)
            cache=Path(w.config["pycache_prefix"])
            self.assertEqual(cache,w.root/"pycache")
            self.assertEqual(stat.S_IMODE(cache.stat().st_mode),0o700)
            self.assertFalse(list(cache.iterdir()))
            self.assertNotIn("fork(",source)
            self.assertEqual(ls._digest((w.root/"config.json").read_bytes()),w.config_sha)
            self.assertEqual(w.config["launch_pin"],PIN)
            self.assertEqual(ls._file_manifest(w.root,w.manifest),w.manifest)
            with self.assertRaises(FileExistsError):ls._prepare(CELL,Path(w.config["evidence"]),PIN["source_sha256"],PIN,30,
                                   repo=Path(w.config["repo"]),python=Path(w.config["python"]),home=Path(tmp),run=Mock())

    def test_stale_same_size_mtime_cache_is_not_executed_by_wrapper_flags(self):
        with TemporaryDirectory() as tmp:
            w,_=prepare(tmp)
            source=Path(w.config["repo"])/"cache_fixture.py"
            source.write_text('VALUE="old"\n')
            old_stat=source.stat()
            # The test runner may itself use -X pycache_prefix=/dev/null. Build
            # the default adjacent timestamp pyc explicitly, not that prefix.
            cache_file=source.parent/"__pycache__"/f"cache_fixture.{sys.implementation.cache_tag}.pyc"
            py_compile.compile(str(source),cfile=str(cache_file),doraise=True,
                               invalidation_mode=py_compile.PycInvalidationMode.TIMESTAMP)
            source.write_text('VALUE="new"\n')
            os.utime(source,ns=(old_stat.st_atime_ns,old_stat.st_mtime_ns))
            self.assertEqual((source.stat().st_size,source.stat().st_mtime_ns),
                             (old_stat.st_size,old_stat.st_mtime_ns))
            code="import cache_fixture;print(cache_fixture.VALUE)"
            env={k:v for k,v in os.environ.items() if not k.startswith("PYTHON")}
            def run(*flags):
                return subprocess.run([sys.executable,*flags,"-c",code],cwd=source.parent,
                                      env=env,check=True,capture_output=True,text=True,timeout=8).stdout.strip()
            self.assertEqual(run("-B"),"old")  # real timestamp cache repro
            self.assertEqual(run("-B","-X",f"pycache_prefix={w.config['pycache_prefix']}"),"new")
            self.assertTrue(cache_file.is_file())  # no destructive cleanup
            self.assertFalse(list(Path(w.config["pycache_prefix"]).iterdir()))

    def test_nonempty_or_symlink_cache_and_missing_cache_receipt_are_refused(self):
        for fault in ("nonempty","symlink","wrong-prefix","missing-prefix","false-no-write"):
            with self.subTest(fault=fault),TemporaryDirectory() as tmp:
                w,_=prepare(tmp);exe,_,_=receipts(w)
                cache=Path(w.config["pycache_prefix"])
                if fault=="nonempty": (cache/"stale.pyc").write_bytes(b"stale")
                elif fault=="symlink":
                    cache.rmdir()
                    replacement=w.root/"replacement";replacement.mkdir(mode=0o700)
                    cache.symlink_to(replacement,target_is_directory=True)
                else:
                    if fault=="wrong-prefix":exe["pycache_prefix"]="/tmp/stale"
                    elif fault=="missing-prefix":del exe["pycache_prefix"]
                    else:exe["dont_write_bytecode"]=1
                    (w.root/"exec.json").write_bytes(ls._json_bytes(exe))
                with self.assertRaises(ValueError):ls._validate_receipts(w,absent=lambda _:True)

    def test_parent_requires_no_read_no_write_bytecode_mode(self):
        with patch.object(sys,"pycache_prefix",None):
            with self.assertRaisesRegex(RuntimeError,"pycache_prefix=/dev/null"):
                ls.require_parent_no_bytecode()
        with patch.object(sys,"pycache_prefix","/dev/null"),patch.object(sys,"dont_write_bytecode",True), \
             patch.object(sys,"flags",SimpleNamespace(dont_write_bytecode=1)):
            ls.require_parent_no_bytecode()

    def test_exact_receipt_chain_and_absent_pids(self):
        with TemporaryDirectory() as tmp:
            w,_=prepare(tmp);receipts(w)
            result=ls._validate_receipts(w,absent=lambda _:True)
            self.assertEqual((result["pid"],result["worker_pid"],result["status"]),(PID,WORKER,0))
            with self.assertRaises(ValueError):ls._validate_receipts(w,absent=lambda pid:pid!=WORKER)
            with self.assertRaises(ValueError):ls._validate_receipts(w,absent=lambda pid:pid!=PID)
            (w.root/"bootstrap.py").write_text("changed")
            with self.assertRaises(ValueError):ls._validate_receipts(w,absent=lambda _:True)

    def test_changed_malformed_or_missing_artifacts_never_complete(self):
        for fault in ("pid","token","pin","app-pid","worker","worker-cleanup","report-bytes","missing-exit","duplicate-field"):
            with self.subTest(fault=fault),TemporaryDirectory() as tmp:
                w,_=prepare(tmp);exe,exit,report=receipts(w)
                if fault=="pid":
                    exe["pid"]+=1;(w.root/"exec.json").write_bytes(ls._json_bytes(exe))
                elif fault=="token":
                    exit["token"]="wrong";(w.root/"exit.json").write_bytes(ls._json_bytes(exit))
                elif fault=="pin":
                    report["launch_pin"]=dict(PIN,fixture_manifest_sha256="c"*64)
                elif fault=="app-pid":report["app_pid"]+=1
                elif fault=="worker":exit["worker_pid"]+=1;(w.root/"exit.json").write_bytes(ls._json_bytes(exit))
                elif fault=="worker-cleanup":report["worker_cleanup_verified"]=False
                elif fault=="report-bytes":(Path(w.config["evidence"])/"report.json").write_bytes(b"{}")
                elif fault=="missing-exit":(w.root/"exit.json").unlink()
                elif fault=="duplicate-field":
                    (w.root/"exit.json").write_bytes(ls._json_bytes(exit).rstrip()[:-1]+b',"status":0}\n')
                if fault in ("pin","app-pid","worker-cleanup"):
                    data=ls._json_bytes(report);(Path(w.config["evidence"])/"report.json").write_bytes(data)
                    exit["report_sha256"]=ls._digest(data);(w.root/"exit.json").write_bytes(ls._json_bytes(exit))
                with self.assertRaises((OSError,ValueError)):
                    ls._validate_receipts(w,absent=lambda _:True)

    def test_mutating_receipt_bytes_and_hardlinked_report_are_refused(self):
        with TemporaryDirectory() as tmp:
            w,_=prepare(tmp);receipts(w)
            original=ls._read_file
            seen=0
            def changing(path,maximum):
                nonlocal seen
                data=original(path,maximum)
                if path==w.root/"exit.json":
                    seen+=1
                    if seen==2: return data+b" "
                return data
            with patch.object(ls,"_read_file",side_effect=changing):
                with self.assertRaises(ValueError):
                    ls._validate_receipts(w,absent=lambda _:True)
            report=Path(w.config["evidence"])/"report.json"
            os.link(report,Path(tmp)/"hardlink")
            with self.assertRaises(ValueError):
                ls._validate_receipts(w,absent=lambda _:True)
            (Path(tmp)/"hardlink").unlink()
            w.config["launch_pin"]["fixture_manifest_sha256"]="changed"
            with self.assertRaises(ValueError):
                ls._validate_receipts(w,absent=lambda _:True)

    def test_durable_claim_prevents_relaunch_after_uncertain_cleanup(self):
        with TemporaryDirectory() as tmp:
            w,_=prepare(tmp)
            claimed=Path(tmp)/"matrix.lock"
            with ls._launch_claim(w,claimed):
                with self.assertRaises(BlockingIOError):
                    with ls._launch_claim(w,claimed): pass
            self.assertTrue(claimed.read_bytes())
            with self.assertRaises(RuntimeError):
                with ls._launch_claim(w,claimed): pass
            clean=Path(tmp)/"clean.lock"
            with ls._launch_claim(w,clean) as state:state[0]=True
            self.assertEqual(clean.read_bytes(),b"")
            with ls._launch_claim(w,clean) as state:state[0]=True

    def test_timeout_requests_child_cancel_and_signals_only_direct_helper(self):
        with TemporaryDirectory() as tmp:
            w,_=prepare(tmp)
            helper=Mock()
            helper.wait.side_effect=[subprocess.TimeoutExpired("open",1),
                                     subprocess.TimeoutExpired("open",1),0]
            with patch.object(ls.os,"kill") as signal:
                self.assertEqual(ls._await_open(helper,w,1),(0,True))
            signal.assert_not_called()
            helper.terminate.assert_called_once_with();helper.kill.assert_not_called()
            self.assertEqual(ls._decode((w.root/"cancel.json").read_bytes()),
                             {"config_sha256":w.config_sha,"token":w.config["token"]})

    def test_child_cancel_closes_exact_planner_and_never_replaces_worker(self):
        for reaped in (True,False):
            with self.subTest(reaped=reaped),TemporaryDirectory() as tmp:
                w,_=prepare(tmp);h=ls.ChildHandoff(w.config,w.config_sha)
                planner=Mock();h.bind_planner(planner)
                worker=SimpleNamespace(pid=WORKER,returncode=0 if reaped else None,poll=Mock(side_effect=AssertionError("handoff must not reap worker")))
                spawn=Mock(return_value=worker)
                self.assertIs(h.spawn_worker(spawn,["inert"]),worker)
                with self.assertRaises(RuntimeError):h.spawn_worker(spawn,["inert"])
                spawn.assert_called_once()
                ls._record(w.root/"cancel.json",{"config_sha256":w.config_sha,"token":w.config["token"]})
                with patch.object(ls,"CANCEL_GRACE",0),patch.object(ls.os,"_exit") as terminate:
                    h.monitor()
                self.assertTrue(h.cancelled())
                planner.close.assert_called_once_with()
                worker.poll.assert_not_called()
                if reaped:
                    terminate.assert_called_once_with(124)
                    self.assertEqual(ls._decode((w.root/"exit.json").read_bytes())["status"],124)
                else:
                    terminate.assert_not_called()
                    self.assertFalse((w.root/"exit.json").exists())
                    self.assertFalse(ls._decode((w.root/"timeout-unverified.json").read_bytes())["worker_reaped"])
                with self.assertRaises(RuntimeError):h.spawn_worker(spawn,["inert"])

    def test_cancel_already_present_fences_child_before_monitor_runs(self):
        with TemporaryDirectory() as tmp:
            w,_=prepare(tmp)
            ls._record(w.root/"cancel.json",{"config_sha256":w.config_sha,"token":w.config["token"]})
            handoff=ls.ChildHandoff(w.config,w.config_sha)
            self.assertTrue(handoff.cancelled())
            with self.assertRaises(RuntimeError):handoff.bind_planner(Mock())
            with self.assertRaises(RuntimeError):handoff.spawn_worker(Mock(),["inert"])

    def test_finish_quarantines_live_worker_until_stock_reaper_sets_returncode(self):
        import threading,time
        with TemporaryDirectory() as tmp:
            w,_=prepare(tmp);h=ls.ChildHandoff(w.config,w.config_sha)
            planner=Mock();h.bind_planner(planner)
            worker=SimpleNamespace(pid=WORKER,returncode=None,
                                   poll=Mock(side_effect=AssertionError("handoff cannot reap")),
                                   wait=Mock(side_effect=AssertionError("handoff cannot reap")),
                                   terminate=Mock(side_effect=AssertionError("handoff cannot signal")),
                                   kill=Mock(side_effect=AssertionError("handoff cannot signal")))
            h.spawn_worker(lambda:worker)
            result=[]
            thread=threading.Thread(target=lambda:result.append(h.finish(0)),daemon=True)
            thread.start()
            try:
                limit=time.monotonic()+1
                while not (w.root/"timeout-unverified.json").exists() and time.monotonic()<limit:
                    time.sleep(.01)
                self.assertTrue(thread.is_alive())
                self.assertTrue(h.cancelled())
                self.assertFalse((w.root/"exit.json").exists())
                self.assertFalse(ls._decode((w.root/"timeout-unverified.json").read_bytes())["worker_reaped"])
                worker.returncode=0  # only simulated stock reaper changes state
                thread.join(2)
                self.assertFalse(thread.is_alive())
                self.assertEqual(result,[125])
                for method in (worker.poll,worker.wait,worker.terminate,worker.kill):
                    method.assert_not_called()
                self.assertEqual(ls._decode((w.root/"exit.json").read_bytes())["status"],125)
            finally:
                worker.returncode=0
                thread.join(2)

    def test_interrupted_quarantine_stays_alive_until_stock_reap(self):
        import threading,time
        real_sleep=time.sleep
        for fault in ("close","sleep","receipt"):
            with self.subTest(fault=fault),TemporaryDirectory() as tmp:
                w,_=prepare(tmp);h=ls.ChildHandoff(w.config,w.config_sha)
                planner=Mock()
                if fault=="close":planner.close.side_effect=KeyboardInterrupt
                h.bind_planner(planner)
                worker=SimpleNamespace(pid=WORKER,returncode=None,
                    **{k:Mock(side_effect=AssertionError("No competing worker owner"))
                       for k in ("poll","wait","terminate","kill")})
                h.spawn_worker(lambda:worker)
                result=[];seen=threading.Event()
                def sleep(seconds):
                    if fault=="sleep" and not seen.is_set():
                        seen.set()
                        raise KeyboardInterrupt
                    real_sleep(seconds)
                record=ls._record
                def interrupted_write(path,value):
                    if fault=="receipt" and path.name=="timeout-unverified.json":
                        seen.set()
                        raise KeyboardInterrupt
                    return record(path,value)
                with patch.object(ls.time,"sleep",side_effect=sleep),patch.object(ls,"_record",side_effect=interrupted_write):
                    thread=threading.Thread(target=lambda:result.append(h.finish(0)),daemon=True)
                    thread.start()
                    try:
                        deadline=time.monotonic()+2
                        while (not seen.is_set() if fault in ("sleep","receipt")
                               else not (w.root/"timeout-unverified.json").exists()) and time.monotonic()<deadline:
                            real_sleep(.01)
                        self.assertTrue(seen.is_set() if fault in ("sleep","receipt")
                                        else (w.root/"timeout-unverified.json").exists())
                        self.assertTrue(thread.is_alive())
                        self.assertTrue(h.cancelled())
                        self.assertFalse((w.root/"exit.json").exists())
                        worker.returncode=0
                        thread.join(2)
                        self.assertFalse(thread.is_alive())
                        self.assertEqual(result,[125])
                        receipt=ls._decode((w.root/"exit.json").read_bytes())
                        self.assertEqual(receipt["status"],125)
                        self.assertTrue(receipt["cancelled"])
                        self.assertTrue(receipt["worker_reaped"])
                        for method in (worker.poll,worker.wait,worker.terminate,worker.kill):method.assert_not_called()
                    finally:
                        worker.returncode=0
                        thread.join(2)

    def test_interrupted_finish_fence_never_credits_reaped_worker(self):
        class InterruptedLock:
            def __init__(self):self.calls=0
            def __enter__(self):
                self.calls+=1
                if self.calls==1:raise KeyboardInterrupt
            def __exit__(self,*args):pass
        for fence in ("_lock","_finish_lock"):
            with self.subTest(fence=fence),TemporaryDirectory() as tmp:
                w,_=prepare(tmp);h=ls.ChildHandoff(w.config,w.config_sha)
                h.bind_planner(Mock());h.spawn_worker(lambda:SimpleNamespace(pid=WORKER,returncode=0))
                setattr(h,fence,InterruptedLock())
                self.assertEqual(h.finish(0),125)
                receipt=ls._decode((w.root/"exit.json").read_bytes())
                self.assertTrue(receipt["cancelled"])
                self.assertTrue(receipt["worker_reaped"])
                self.assertEqual(receipt["status"],125)

    def test_matrix_never_launches_next_cell_without_handoff_cleanup(self):
        from m6_support import native_matrix as matrix
        from m6_support.scoring import load_corpus
        corpus=load_corpus();selected=list(matrix._matrix(corpus).values())[:2]
        memory={"physical_bytes":48*1024**3,"host_nonfile_proxy_bytes":20*1024**3,
                "host_headroom_proxy_bytes":28*1024**3,"pressure_level":1,"swap_used_bytes":0}
        with TemporaryDirectory() as tmp,patch.dict(os.environ,{ls.OPT_IN:"1"}), \
             patch.object(matrix,"_launch_fingerprint",return_value=PIN), \
             patch.object(matrix,"host_sample",return_value=memory), \
             patch.object(matrix,"launch_cell",return_value={"returncode":None,
                 "failure":"launch-cleanup-unverified","handoff":{"root":"inert"} }) as launch:
            dest=Path(tmp)/"matrix"
            self.assertFalse(matrix.run_matrix(selected,corpus,dest,PIN["source_sha256"]))
            launch.assert_called_once()
            report=ls._decode((dest/"matrix.json").read_bytes())
            self.assertEqual(report["stop_reason"],"launch-cleanup-unverified")
            self.assertEqual([r["status"] for r in report["cells"]],["failed","unrun"])
            self.assertFalse(report["all_complete"])

    def test_direct_child_and_inexact_handoff_rejected(self):
        with TemporaryDirectory() as tmp:
            w,_=prepare(tmp)
            with patch.object(ls,"_ACTIVE",None):
                with self.assertRaises(RuntimeError):
                    ls.child_handoff(CELL,Path(w.config["evidence"]),PIN["source_sha256"],PIN)
            h=ls.ChildHandoff(w.config,w.config_sha)
            with patch.object(ls,"_ACTIVE",h):
                self.assertIs(ls.child_handoff(CELL,Path(w.config["evidence"]),PIN["source_sha256"],PIN),h)
                with self.assertRaises(RuntimeError):
                    ls.child_handoff(CELL,Path(w.config["evidence"]),PIN["source_sha256"],dict(PIN,changed=True))
