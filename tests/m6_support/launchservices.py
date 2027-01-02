"""Test-only, one-use LaunchServices handoff for a public native matrix cell.

No UI/model is opened by import or wrapper preparation. The foreground app
execs the reviewed venv Python in the same LaunchServices PID. The parent
never signals a numeric application/model PID (or process group). Ambiguous
cleanup leaves a durable matrix launch claim and stops further launches.
"""
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import datetime, timezone
from hashlib import sha256
from pathlib import Path
import fcntl
import json
import math
import os
import plistlib
import re
import secrets
import stat
import subprocess
import sys
import threading
import time

OPT_IN = "DRAWVOICE_TEST_M6_NATIVE_MATRIX"
CANCEL_GRACE = 15.0
MAX_REPORT_BYTES = 32 * 1024 * 1024
_ACTIVE = None


def _json_bytes(value):
    return (json.dumps(value, sort_keys=True, separators=(",", ":"),
                       ensure_ascii=False, allow_nan=False) + "\n").encode()


def _digest(value):
    return sha256(value).hexdigest()


def _utc():
    return datetime.now(timezone.utc).isoformat()


def _read_file(path, maximum):
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    with os.fdopen(fd, "rb") as stream:
        before = os.fstat(stream.fileno())
        if (not stat.S_ISREG(before.st_mode) or before.st_uid != os.getuid()
                or before.st_nlink!=1 or before.st_mode & 0o022 or not 0 < before.st_size <= maximum):
            raise ValueError("Invalid handoff artifact")
        data = stream.read(maximum+1)
        after = os.fstat(stream.fileno())
    if (len(data) != before.st_size or
            (before.st_ino,before.st_size,before.st_mtime_ns,before.st_ctime_ns) !=
            (after.st_ino,after.st_size,after.st_mtime_ns,after.st_ctime_ns)):
        raise ValueError("Changed handoff artifact")
    return data


def _decode(data):
    def unique(items):
        result = {}
        for key,value in items:
            if key in result:
                raise ValueError("Repeated handoff field")
            result[key] = value
        return result
    def invalid(_):
        raise ValueError("Invalid handoff number")
    obj = json.loads(data,object_pairs_hook=unique,parse_constant=invalid)
    if type(obj) is not dict:
        raise ValueError("Invalid handoff object")
    return obj


def _create(path, data):
    fd=os.open(path,os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW,0o600)
    with os.fdopen(fd,"wb") as stream:
        stream.write(data)
        stream.flush()
        os.fsync(stream.fileno())


def _record(path, value):
    _create(path,_json_bytes(value))


def _valid_pid(value):
    return type(value) is int and 1 < value <= 2**31-1


def _absent_pid(pid):
    if not _valid_pid(pid):
        return False
    # Signal zero is only an existence probe. A recycled/foreign live PID is
    # conservatively unverified; never attempt to identify then kill it.
    try:
        os.kill(pid,0)
    except ProcessLookupError:
        return True
    except (OSError,PermissionError):
        return False
    return False


def _cstr(value):
    """One C source string literal, not a shell or format string."""
    data=str(value).encode("utf-8")
    if b"\0" in data:
        raise ValueError("NUL in wrapper input")
    return '"'+"".join(chr(c) if 32<=c<=126 and c not in (34,92)
                       else "\\"+format(c,"03o") for c in data)+'"'


_C = r'''
#include <sys/types.h>
#include <sys/stat.h>
#include <fcntl.h>
#include <unistd.h>
#include <stdio.h>
#include <string.h>
#include <stdlib.h>
int main(int argc, char **argv) {
    int first=1;
    /* LaunchServices can prepend a legacy process serial argument. */
    if (argc==4 && !strncmp(argv[1],"-psn_",5) && argv[1][5] &&
        strspn(argv[1]+5,"0123456789_")==strlen(argv[1]+5)) first=2;
    if (argc!=first+2 || strcmp(argv[first],"--run-once") || strcmp(argv[first+1],TOKEN)) return 125;
    umask(077);
    int marker=open(ROOT "/launch.pid",O_WRONLY|O_CREAT|O_EXCL|O_NOFOLLOW,0600);
    if (marker<0) return 125;
    if (dprintf(marker,"%ld\n",(long)getpid())<=0 || fsync(marker)<0) {close(marker);return 125;}
    close(marker);
    int out=open(ROOT "/stdout.log",O_WRONLY|O_CREAT|O_EXCL|O_NOFOLLOW,0600);
    int err=open(ROOT "/stderr.log",O_WRONLY|O_CREAT|O_EXCL|O_NOFOLLOW,0600);
    int input=open("/dev/null",O_RDONLY);
    if (out<0 || err<0 || input<0) return 125;
    if (dup2(out,STDOUT_FILENO)<0 || dup2(err,STDERR_FILENO)<0 || dup2(input,STDIN_FILENO)<0) return 125;
    close(out);close(err);close(input);
    if (chdir(REPO)<0) return 125;
    /* -B alone bars writes, but still permits stale same-size/mtime
       bytecode reads. This unique empty private directory has no caches. */
    char *const args[]={PYTHON,"-B","-X","pycache_prefix=" PYCACHE,"-c",BOOT,NULL};
    char *env[32]={ENVIRONMENT,NULL};
    size_t count=0;
    while (env[count]) count++;
    const char *keys[]={"__CFBundleIdentifier","__CF_USER_TEXT_ENCODING","XPC_SERVICE_NAME","SECURITYSESSIONID"};
    char values[4][1024];
    for (size_t i=0;i<4;i++) {
        const char *value=getenv(keys[i]);
        if (!value) continue;
        if (i==0 && strcmp(value,BUNDLE_ID)) return 125;
        int n=snprintf(values[i],sizeof values[i],"%s=%s",keys[i],value);
        if (n<0 || (size_t)n>=sizeof values[i] || count>=31) return 125;
        env[count++]=values[i];
    }
    env[count]=NULL;
    execve(PYTHON,args,env);
    perror("execve");return 125;
}
'''


@dataclass(frozen=True)
class Wrapper:
    root: Path
    bundle: Path
    config: dict
    config_sha: str
    manifest: dict


def _file_manifest(root, names):
    return {name:_digest(_read_file(root/name,MAX_REPORT_BYTES)) for name in names}


def _private_empty_cache(config):
    """The per-cell cache path must never contain any bytecode."""
    root=Path(config["root"])
    cache=Path(config["pycache_prefix"])
    if cache!=root/"pycache" or not cache.is_absolute() or root.resolve()!=root:
        raise ValueError("Unbound child bytecode cache")
    info=cache.lstat()
    if (not stat.S_ISDIR(info.st_mode) or info.st_uid!=os.getuid()
            or stat.S_IMODE(info.st_mode)!=0o700 or any(cache.iterdir())):
        raise ValueError("Child bytecode cache is not private and empty")
    return cache


def require_parent_no_bytecode():
    """Parent imports are source-pinned too; /dev/null cannot hold a pyc."""
    if (sys.pycache_prefix!="/dev/null" or not sys.flags.dont_write_bytecode
            or not sys.dont_write_bytecode or not stat.S_ISCHR(Path("/dev/null").stat().st_mode)):
        raise RuntimeError("Use Python -B -X pycache_prefix=/dev/null for the matrix parent")


def _verify_manifest(wrapper):
    _private_empty_cache(wrapper.config)
    if (_digest(_json_bytes(wrapper.config))!=wrapper.config_sha
            or _read_file(wrapper.root/"config.json",131072)!=_json_bytes(wrapper.config)
            or _file_manifest(wrapper.root,wrapper.manifest)!=wrapper.manifest
            or _read_file(wrapper.root/"wrapper-manifest.json",131072)!=_json_bytes(wrapper.manifest)):
        raise ValueError("Wrapper inventory changed")


def _prepare(name, folder, source_sha, launch_pin, timeout, *, repo=None, python=None,
             home=None, run=subprocess.run):
    """Compile and ad-hoc sign a new private wrapper; never open it."""
    repo=(Path(__file__).resolve().parents[2] if repo is None else Path(repo).resolve())
    python=repo/".venv/bin/python" if python is None else Path(python)
    home=Path.home().resolve() if home is None else Path(home).resolve()
    folder=Path(folder)
    if (folder.exists() or not folder.is_absolute() or folder.parent.resolve()!=folder.parent
            or type(name) is not str or name.replace("/","-")!=folder.name
            or not re.fullmatch(r"[a-z0-9_-]+/[a-z0-9_-]+/(typed|injected_final)/(800x450|1280x720)",name)
            or not re.fullmatch(r"[0-9a-f]{64}",source_sha)
            or type(launch_pin) is not dict or launch_pin.get("source_sha256")!=source_sha
            or type(timeout) not in (int,float) or not math.isfinite(timeout) or not 1<=timeout<=1800
            or not python.is_absolute()):
        raise ValueError("Invalid matrix handoff")
    root=folder.with_name(folder.name+"-launch")
    root.mkdir(mode=0o700,exist_ok=False)
    token=secrets.token_hex(16)
    bundle_id="org.drawvoice.test.m6matrix."+secrets.token_hex(16)
    bundle=root/"DrawVoice M6 Matrix.app"
    exe=bundle/"Contents/MacOS/DrawVoiceMatrix"
    exe.parent.mkdir(parents=True)
    tmp=root/"tmp";tmp.mkdir(mode=0o700)
    cache=root/"pycache";cache.mkdir(mode=0o700)
    launch_pin=_decode(_json_bytes(launch_pin))
    argv=["--_child","--cell",name,"--evidence",str(folder),"--source-sha256",source_sha,
          "--_launch-pin",json.dumps(launch_pin,sort_keys=True,separators=(",",":"))]
    config={"schema":"drawvoice.launchservices-config/v1","root":str(root),"bundle_id":bundle_id,
            "token":token,"repo":str(repo),"python":str(python),"venv":str(repo/".venv"),
            "home":str(home),"pycache_prefix":str(cache),"evidence":str(folder),"cell":name,"source_sha256":source_sha,
            "launch_pin":launch_pin,"argv":argv,"timeout_seconds":timeout}
    encoded=_json_bytes(config); config_sha=_digest(encoded)
    _create(root/"config.json",encoded)
    bootstrap=root/"bootstrap.py"
    bootstrap_code=("from m6_support.launchservices import _bootstrap\n"
                    f"_bootstrap({str(root)!r}, {config_sha!r})\n")
    _create(bootstrap,bootstrap_code.encode())
    boot=f"import runpy; runpy.run_path({str(bootstrap)!r},run_name='__main__')"
    environment=(f"HOME={home}","PATH=/opt/homebrew/bin:/usr/bin:/bin:/usr/sbin:/sbin",
                 f"TMPDIR={tmp}/","LANG=C.UTF-8","LC_ALL=C.UTF-8","PYTHONPATH=tests",f"{OPT_IN}=1")
    defines={"ROOT":root,"REPO":repo,"PYTHON":python,"TOKEN":token,"BOOT":boot,"BUNDLE_ID":bundle_id,"PYCACHE":cache}
    source="\n".join(f"#define {k} {_cstr(v)}" for k,v in defines.items())+"\n"
    source+="#define ENVIRONMENT "+", ".join(_cstr(v) for v in environment)+"\n"+_C
    _create(root/"launcher.c",source.encode())
    info={"CFBundleDisplayName":"DrawVoice M6 Matrix","CFBundleExecutable":"DrawVoiceMatrix",
          "CFBundleIdentifier":bundle_id,"CFBundleName":"DrawVoice M6 Matrix",
          "CFBundlePackageType":"APPL","CFBundleShortVersionString":"1.0","CFBundleVersion":"1",
          "LSBackgroundOnly":False,"LSMultipleInstancesProhibited":True,
          "LSUIElement":False,"NSHighResolutionCapable":True}
    _create(bundle/"Contents/Info.plist",plistlib.dumps(info))
    run(["/usr/bin/clang","-Wall","-Wextra","-Werror","-O2",str(root/"launcher.c"),"-o",str(exe)],
        cwd=root,timeout=45,check=True,capture_output=True)
    run(["/usr/bin/codesign","--force","--sign","-",str(bundle)],
        cwd=root,timeout=30,check=True,capture_output=True)
    run(["/usr/bin/codesign","--verify","--strict",str(bundle)],
        cwd=root,timeout=30,check=True,capture_output=True)
    names=("config.json","bootstrap.py","launcher.c",str(exe.relative_to(root)),
           "DrawVoice M6 Matrix.app/Contents/Info.plist",
           "DrawVoice M6 Matrix.app/Contents/_CodeSignature/CodeResources")
    inventory=_file_manifest(root,names)
    _record(root/"wrapper-manifest.json",inventory)
    return Wrapper(root,bundle,config,config_sha,inventory)


@contextmanager
def _launch_claim(wrapper, lock_path=None):
    """Durable claim across parent crash; operator must resolve ambiguous cleanup."""
    if lock_path is None:
        lock_path=Path("/private/tmp")/f"drawvoice-m6-matrix-{os.getuid()}.lock"
    fd=os.open(lock_path,os.O_RDWR|os.O_CREAT|os.O_NOFOLLOW,0o600)
    try:
        info=os.fstat(fd)
        if (not stat.S_ISREG(info.st_mode) or info.st_uid!=os.getuid()
                or info.st_nlink!=1 or info.st_mode&0o077):
            raise RuntimeError("Matrix launch claim not private")
        fcntl.flock(fd,fcntl.LOCK_EX|fcntl.LOCK_NB)
        if os.read(fd,1):
            raise RuntimeError("Previous matrix launch cleanup unconfirmed; inspect its retained claim")
        claim=_json_bytes({"root":str(wrapper.root),"config_sha256":wrapper.config_sha})
        os.lseek(fd,0,os.SEEK_SET)
        if os.write(fd,claim)!=len(claim):
            raise RuntimeError("Could not record matrix launch claim")
        os.fsync(fd)
        clean=[False]
        yield clean
        if clean[0]:
            os.ftruncate(fd,0)
            os.fsync(fd)
    finally:
        os.close(fd)


def _base(config, config_sha, schema, pid):
    return {"schema":schema,"token":config["token"],"bundle_id":config["bundle_id"],
            "config_sha256":config_sha,"pid":pid}


def _validate_receipts(wrapper, *, absent=_absent_pid):
    config=wrapper.config;root=wrapper.root;cfg=wrapper.config_sha
    _verify_manifest(wrapper)
    launch_raw=_read_file(root/"launch.pid",64)
    launch=launch_raw.decode()
    if not re.fullmatch(r"[1-9][0-9]{0,9}\n",launch):
        raise ValueError("Invalid launcher PID")
    pid=int(launch)
    if not _valid_pid(pid):
        raise ValueError("Invalid launcher PID")
    started_raw=_read_file(root/"exec.json",131072)
    exited_raw=_read_file(root/"exit.json",131072)
    started,exited=_decode(started_raw),_decode(exited_raw)
    expect=_base(config,cfg,"drawvoice.launchservices-exec/v1",pid)
    expect.update(python=config["python"],cwd=config["repo"],venv=config["venv"],argv=config["argv"],
                  pycache_prefix=config["pycache_prefix"],dont_write_bytecode=True)
    if (set(started)!=set(expect)|{"started_utc"} or not _valid_pid(started["pid"])
            or started["dont_write_bytecode"] is not True
            or any(started[k]!=v for k,v in expect.items())):
        raise ValueError("Unbound exec receipt")
    expect_exit=_base(config,cfg,"drawvoice.launchservices-exit/v1",pid)
    if (set(exited)!=set(expect_exit)|{"status","finished_utc","worker_pid","worker_reaped","report_sha256","cancelled"}
            or not _valid_pid(exited["pid"]) or any(exited[k]!=v for k,v in expect_exit.items())
            or type(exited["status"]) is not int or exited["status"] not in (0,1,124,125)
            or type(exited["cancelled"]) is not bool):
        raise ValueError("Unbound exit receipt")
    for receipt,field in ((started,"started_utc"),(exited,"finished_utc")):
        if type(receipt[field]) is not str:
            raise ValueError("Invalid handoff time")
        stamp=datetime.fromisoformat(receipt[field])
        if stamp.tzinfo is None or stamp.utcoffset() is None:
            raise ValueError("Invalid handoff timezone")
    if datetime.fromisoformat(exited["finished_utc"])<datetime.fromisoformat(started["started_utc"]):
        raise ValueError("Handoff time order")
    report_raw=_read_file(Path(config["evidence"])/"report.json",MAX_REPORT_BYTES)
    report=_decode(report_raw)
    worker=exited["worker_pid"]
    if (not _valid_pid(worker) or worker==pid or exited["worker_reaped"] is not True
            or exited["report_sha256"]!=_digest(report_raw)
            or not _valid_pid(report.get("app_pid")) or report["app_pid"]!=pid
            or report.get("cell")!=config["cell"] or report.get("source_pin")!=config["source_sha256"]
            or _json_bytes(report.get("launch_pin"))!=_json_bytes(config["launch_pin"])
            or not _valid_pid(report.get("worker_pid")) or report["worker_pid"]!=worker
            or report.get("worker_cleanup_verified") is not True
            or report.get("watchdog_cleanup_verified") is not True
            or not absent(pid) or not absent(worker)):
        raise ValueError("Unverified app/worker exit or report ownership")
    # A stale mix of individually valid receipts is not a handoff. Recheck
    # retained immutable bytes after all cross-file/PID checks.
    for path,maximum,data in ((root/"launch.pid",64,launch_raw),
                              (root/"exec.json",131072,started_raw),
                              (root/"exit.json",131072,exited_raw),
                              (Path(config["evidence"])/"report.json",MAX_REPORT_BYTES,report_raw)):
        if _read_file(path,maximum)!=data:
            raise ValueError("Handoff artifact changed during validation")
    _verify_manifest(wrapper)
    return {"pid":pid,"worker_pid":worker,"status":exited["status"],"cancelled":exited["cancelled"],
            "exec_sha256":_digest(started_raw),"exit_sha256":_digest(exited_raw),
            "report_sha256":_digest(report_raw),"root":str(root),"bundle_id":config["bundle_id"],
            "config_sha256":cfg,"wrapper_manifest_sha256":_digest(_json_bytes(wrapper.manifest))}


def _await_open(proc, wrapper, timeout):
    """Only the direct /usr/bin/open helper is ever signalled by the parent."""
    try:
        return proc.wait(timeout=timeout),False
    except subprocess.TimeoutExpired:
        try:
            _record(wrapper.root/"cancel.json",{"config_sha256":wrapper.config_sha,"token":wrapper.config["token"]})
        except FileExistsError:
            pass
        try:
            return proc.wait(timeout=CANCEL_GRACE+5),True
        except subprocess.TimeoutExpired:
            proc.terminate()  # direct Popen child, never LS app or model PID
            try:
                return proc.wait(timeout=3),True
            except subprocess.TimeoutExpired:
                proc.kill()
                return proc.wait(timeout=3),True


def launch_cell(name,folder,source_sha,launch_pin,timeout):
    """Serial one-cell LS call, whose child exit receipt is the real exit status."""
    if sys.platform!="darwin" or os.environ.get(OPT_IN)!="1":
        raise RuntimeError("LaunchServices native matrix requires explicit local opt-in")
    require_parent_no_bytecode()
    repo=Path(__file__).resolve().parents[2]
    if Path(sys.executable)!=repo/".venv/bin/python" or Path(sys.prefix).resolve()!=(repo/".venv").resolve():
        raise RuntimeError("LaunchServices matrix must use reviewed venv")
    wrapper=_prepare(name,Path(folder),source_sha,launch_pin,timeout,repo=repo,python=Path(sys.executable))
    with _launch_claim(wrapper) as claim:
        _verify_manifest(wrapper)
        command=["/usr/bin/open","-n","-W",str(wrapper.bundle),"--args","--run-once",wrapper.config["token"]]
        helper=subprocess.Popen(command,stdin=subprocess.DEVNULL,cwd=wrapper.root)
        try:
            opened,timed_out=_await_open(helper,wrapper,timeout)
        except BaseException:
            # Signal only the direct helper; leave durable claim and ask the
            # owned app to stop via its token file. Never signal a numeric PID.
            try:
                _record(wrapper.root/"cancel.json",{"config_sha256":wrapper.config_sha,"token":wrapper.config["token"]})
            except OSError:
                pass
            if helper.poll() is None:
                helper.terminate()
                try: helper.wait(timeout=3)
                except subprocess.TimeoutExpired: helper.kill();helper.wait(timeout=3)
            raise
        try:
            receipt=_validate_receipts(wrapper)
            # Even a contained failed test may be cleanly retired. Clear
            # only after exact app/worker absence and bound report receipt.
            claim[0]=True
        except (OSError,ValueError,RuntimeError,TypeError,KeyError):
            return {"returncode":None,"failure":"launch-cleanup-unverified",
                    "handoff":{"root":str(wrapper.root),"config_sha256":wrapper.config_sha}}
        if timed_out or receipt["cancelled"]:
            return {"returncode":receipt["status"],"failure":"cell-launch-timeout","handoff":receipt}
        if opened!=0 or receipt["status"] not in (0,1):
            return {"returncode":receipt["status"],"failure":"cell-launch-failed","handoff":receipt}
        return {"returncode":receipt["status"],"failure":None,"handoff":receipt}


class ChildHandoff:
    """Exact owner of the one planner/Popen; in-process cancellation only."""
    def __init__(self,config,cfg):
        self.config,self.cfg=config,cfg
        self.root=Path(config["root"])
        self.pid=os.getpid()
        self.deadline=time.monotonic()+config["timeout_seconds"]
        self._lock=threading.Lock()
        self._cancel=threading.Event()
        self._done=threading.Event()
        self.worker=self.planner=None
        self._closing=False
        self._finish_lock=threading.Lock()

    def cancelled(self):
        # Also fence synchronously at entry/worker/paint boundaries. A parent
        # cancel may predate this Python process or arrive before the monitor
        # thread's first bounded wait.
        if time.monotonic()>=self.deadline or (self.root/"cancel.json").exists():
            self._cancel.set()
        return self._cancel.is_set()

    def bind_planner(self,planner):
        with self._lock:
            if self._closing or self.cancelled() or self.planner is not None:
                raise RuntimeError("Handoff planner unavailable")
            self.planner=planner

    def spawn_worker(self,factory,*args,**kwargs):
        # Register exactly once at Popen boundary; cancellation cannot race
        # past an unrecorded worker. Planner owns all worker signalling.
        with self._lock:
            if self._closing or self.cancelled() or self.worker is not None or self.planner is None:
                raise RuntimeError("Handoff worker launch refused")
            self.worker=factory(*args,**kwargs)
            return self.worker

    def _exit_fields(self,status):
        with self._lock:
            worker=self.worker
        # The stock reaper is the only owner of worker wait/poll/signal.
        # Reading Popen.returncode is enough; our monitor must not reap a
        # PID between the stock reaper's poll and signal operation.
        reaped=worker is None or type(worker.returncode) is int
        report=Path(self.config["evidence"])/"report.json"
        try: report_hash=_digest(_read_file(report,MAX_REPORT_BYTES))
        except (OSError,ValueError): report_hash=None
        receipt=_base(self.config,self.cfg,"drawvoice.launchservices-exit/v1",self.pid)
        receipt.update(status=status,finished_utc=_utc(),worker_pid=getattr(worker,"pid",None),
                       worker_reaped=reaped,report_sha256=report_hash,cancelled=self.cancelled())
        return receipt

    def _quarantine(self,worker,planner):
        # Do not let interpreter teardown kill the sole stock reaper/watchdog
        # thread while its exact Popen is unresolved. The parent has its own
        # bounded timeout and durable claim; staying alive here is deliberate.
        self._cancel.set()
        if planner is not None:
            try: planner.close()
            except BaseException: pass  # interrupted close cannot orphan worker
        try: _record(self.root/"timeout-unverified.json",self._exit_fields(125))
        except BaseException: pass  # receipt failure must not unwind worker owner
        while True:
            try:
                if type(worker.returncode) is int:break
                time.sleep(.10)
            except BaseException: continue  # do not orphan the worker
        # Completion after quarantine is a failed launch, never a successful
        # report or an allowance to continue the parent matrix.
        return 125

    def finish(self,status):
        # Interruptions while waiting for either closing fence cannot be
        # allowed to unwind bootstrap while a Popen remains unregistered/live.
        # Latch failure before retry so an interrupted finish cannot pass.
        while True:
            try:
                with self._finish_lock:
                    with self._lock:
                        self._closing=True
                        worker,planner=self.worker,self.planner
                    if worker is not None and type(worker.returncode) is not int:
                        status=self._quarantine(worker,planner)
                    if self.cancelled() and status==0:
                        status=124
                    try:
                        _record(self.root/"exit.json",self._exit_fields(status))
                    finally:
                        self._done.set()
                    return status
            except BaseException as exc:
                # Ordinary receipt/filesystem errors fail closed. The worker
                # has already been passively reaped before exit recording.
                # An asynchronous interruption before that point retries the
                # closing fences with failure latched and no direct signals.
                if isinstance(exc,Exception) or self._done.is_set():
                    raise
                self._cancel.set()
                status=125

    def monitor(self):
        while not self._done.wait(.1):
            if time.monotonic()<self.deadline and not (self.root/"cancel.json").exists():
                continue
            self._cancel.set()
            with self._lock: planner=self.planner
            if planner is not None:
                try:
                    planner.close()  # stock owned watchdog/reaper; no external PID
                except BaseException:
                    # Never manufacture cleanup from a failing retirement hook.
                    try: _record(self.root/"timeout-unverified.json",self._exit_fields(124))
                    except BaseException: pass
                    return
            if self._done.wait(CANCEL_GRACE):
                return
            # On a blocked UI, do not orphan an unresolved worker. Only exit
            # our own process if the exact child has already been reaped; if
            # Python/GIL or cleanup is stuck the parent retains the launch
            # claim, reports unverified cleanup, and stops the sweep.
            with self._lock: worker=self.worker
            if worker is None or type(worker.returncode) is int:
                try: self.finish(124)
                except FileExistsError: return
                os._exit(124)
            try: _record(self.root/"timeout-unverified.json",self._exit_fields(124))
            except FileExistsError: pass
            return

    def start(self):
        threading.Thread(target=self.monitor,daemon=True,name="m6-launch-deadline").start()


def child_handoff(cell,folder,source_sha,launch_pin):
    session=_ACTIVE
    if (session is None or session.config["cell"]!=cell or session.config["evidence"]!=str(folder)
            or session.config["source_sha256"]!=source_sha or session.config["launch_pin"]!=launch_pin
            or session.cancelled()):
        raise RuntimeError("Native matrix child must enter through exact LaunchServices handoff")
    return session


def _bootstrap(root, config_sha):
    global _ACTIVE
    root=Path(root)
    data=_read_file(root/"config.json",131072)
    if _digest(data)!=config_sha:
        raise RuntimeError("Handoff config changed")
    config=_decode(data)
    cache=_private_empty_cache(config)
    pid=os.getpid()
    marker=_read_file(root/"launch.pid",64).decode()
    if (marker!=f"{pid}\n" or config.get("schema")!="drawvoice.launchservices-config/v1"
            or config["root"]!=str(root) or Path.cwd()!=Path(config["repo"])
            or sys.executable!=config["python"] or Path(sys.prefix).resolve()!=Path(config["venv"]).resolve()
            or sys.pycache_prefix!=str(cache) or not sys.flags.dont_write_bytecode or not sys.dont_write_bytecode
            or os.environ.get(OPT_IN)!="1" or os.environ.get("PYTHONPATH")!="tests"
            or os.environ.get("HOME")!=config["home"] or Path(config["evidence"]).exists()
            or sys.argv!=[str(root/"bootstrap.py")]
            or os.environ.get("__CFBundleIdentifier",config["bundle_id"])!=config["bundle_id"]):
        raise RuntimeError("Unverified LaunchServices child identity")
    session=ChildHandoff(config,config_sha)
    _ACTIVE=session
    started=_base(config,config_sha,"drawvoice.launchservices-exec/v1",pid)
    started.update(python=sys.executable,cwd=str(Path.cwd()),venv=sys.prefix,argv=config["argv"],
                   pycache_prefix=sys.pycache_prefix,dont_write_bytecode=True,started_utc=_utc())
    _record(root/"exec.json",started)
    session.start()
    status=125
    try:
        from . import native_matrix
        status=native_matrix.main(config["argv"])
    except SystemExit as exc:
        status=exc.code if type(exc.code) is int and exc.code in (0,1) else 125
    except BaseException:
        status=125
        raise
    finally:
        status=session.finish(status)
    raise SystemExit(status)
