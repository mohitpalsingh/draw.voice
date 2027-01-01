"""Local Gemma transport. Does not route, apply, retry, or cold-start on inference."""
from __future__ import annotations

import json
import os
from pathlib import Path
import platform
import queue
import selectors
import subprocess
import threading
import time

from .board import Rejected
from .planner_contract import messages, response_schema
from .gemma_wire import (GEMMA_COMMAND_KIND, ENDPOINT_KINDS, check_endpoint_response,
                         check_worker_message, EndpointWriteRevoked, AUTHORED_SYMBOLIC_CONNECT_KIND, EXACT_EXISTING_CONNECT_KIND)
from .runtime_guard import require_admission

MAX_LINE = 32768
STDERR_LIMIT = 65536
_WORKER = Path(__file__).with_name("npu_worker.py")


class LocalPlanner:
    def __init__(self, python, model, cache, *, benchmark=False, stderr_path=None):
        self.python, self.model, self.cache = map(str, (python, model, cache))
        self.benchmark = bool(benchmark)
        self.stderr_path = stderr_path
        self.lock = threading.Lock()
        self.proc = self.responses = None
        self._state = "cold"
        self._epoch = 0
        self._retiring = 0
        self.last_metrics = {}

    @property
    def pid(self):
        with self.lock:
            return self.proc.pid if self.proc and self.proc.poll() is None else None

    @property
    def ready(self):
        return self.state == "ready"

    @property
    def state(self):
        with self.lock:
            if self.proc is not None and self._state=="ready" and self.proc.poll() is not None:
                return "failed"
            return self._state

    @staticmethod
    def _read(proc, inbox):
        try:
            while True:
                line = proc.stdout.readline(MAX_LINE+1)
                if not line or len(line)>MAX_LINE or not line.endswith(b"\n"):
                    break
                inbox.put_nowait(line)
        except (OSError, ValueError, queue.Full):
            pass
        try:
            inbox.put_nowait(None)
        except queue.Full:
            pass

    @staticmethod
    def _drain(stream, sink):
        # Keep draining after the cap so native diagnostic output never blocks inference.
        with sink:
            written=0
            while True:
                try:
                    data=stream.read(4096)
                except (ValueError,OSError):
                    return
                if not data: return
                if written<STDERR_LIMIT:
                    chunk=data[:STDERR_LIMIT-written]
                    try:
                        sink.write(chunk); sink.flush(); written+=len(chunk)
                    except OSError:
                        written=STDERR_LIMIT

    @staticmethod
    def _receive(inbox, timeout):
        try:
            line=inbox.get(timeout=max(timeout,0))
        except queue.Empty as exc:
            raise Rejected("Local inference timed out; previous drawing unchanged.") from exc
        if line is None:
            raise Rejected("Local NPU worker exited without a result.")
        try:
            result=json.loads(line)
        except (UnicodeError,ValueError,RecursionError) as exc:
            raise Rejected("Invalid local worker response.") from exc
        if type(result) is not dict:
            raise Rejected("Invalid local worker response.")
        return result

    def _retire_locked(self,proc):
        if proc is None: return
        self._retiring+=1
        def reap():
            try:
                if proc.poll() is None:
                    proc.terminate()
                    try: proc.wait(timeout=1)
                    except subprocess.TimeoutExpired:
                        proc.kill(); proc.wait(timeout=2)
            except (OSError,subprocess.SubprocessError):
                pass
            finally:
                for stream in (proc.stdin,proc.stdout,proc.stderr):
                    if stream is not None:
                        try: stream.close()
                        except OSError: pass
                with self.lock: self._retiring-=1
        threading.Thread(target=reap,daemon=True).start()

    def _invalidate_locked(self,state):
        self._epoch+=1
        proc,self.proc=self.proc,None
        inbox,self.responses=self.responses,None
        self._state=state
        if inbox is not None:
            try: inbox.put_nowait(None)
            except queue.Full: pass
        self._retire_locked(proc)

    def start(self):
        """Explicit, blocking prewarm. Caller must use a background thread."""
        with self.lock:
            if self._state=="closed": raise Rejected("Local planner is closed.")
            if self.proc is not None and self.proc.poll() is None and self._state=="ready": return
            if self._state in ("starting","busy") or self._retiring:
                raise Rejected("Local planner is busy.")
            if self.proc is not None: self._invalidate_locked("cold")
            self._epoch+=1
            epoch,self._state=self._epoch,"starting"
        proc=None; sink=None
        try:
            if platform.system()!="Darwin" or platform.machine() not in ("arm64","aarch64"):
                raise Rejected("The NPU backend requires Apple silicon macOS.")
            require_admission(Path(self.model).stat().st_size)
            if self.stderr_path is not None:
                sink=os.fdopen(os.open(self.stderr_path, os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600),"wb")
            inbox=queue.Queue(maxsize=2)
            with self.lock:
                if epoch!=self._epoch: raise Rejected("Local startup was cancelled.")
                proc=subprocess.Popen([self.python,"-u",str(_WORKER),
                    self.model,self.cache,"1" if self.benchmark else "0"],
                    stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.PIPE if sink else subprocess.DEVNULL,
                    bufsize=0)
                self.proc,self.responses=proc,inbox
            if sink is not None:
                threading.Thread(target=self._drain,args=(proc.stderr,sink),daemon=True).start()
                sink=None
            threading.Thread(target=self._read,args=(proc,inbox),daemon=True).start()
            r=self._receive(inbox,180)
            if r!={"ready":True}: raise Rejected("Local NPU initialization failed.")
            with self.lock:
                if epoch!=self._epoch: raise Rejected("Local startup was cancelled.")
                self._state="ready"
        except Exception as exc:
            with self.lock:
                if self._epoch==epoch: self._invalidate_locked("failed")
            if isinstance(exc,Rejected): raise
            raise Rejected(f"Local worker admission or startup failed: {exc}") from exc
        finally:
            if sink: sink.close()

    def infer(self, request, timeout=1.0):
        """A bounded single call on a ready worker only. Never queues another request."""
        if not (type(timeout) in (float,int) and 0 < timeout <= 45):
            raise Rejected("Invalid inference time budget.")
        begin=time.monotonic()
        system,user=messages(request)
        payload={"kind":GEMMA_COMMAND_KIND,"request_id":request.request_id,
                 "system":system,"user":user,"schema":response_schema(request)}
        return self._exchange(payload,begin,timeout)

    def endpoint_epoch(self):
        """A ready epoch for an opt-in logical sequence. Never starts another worker."""
        with self.lock:
            if self._state!="ready" or self.proc is None or self.proc.poll() is not None:
                raise Rejected("Local worker is not ready; no model call made.")
            return self._epoch

    def _infer_endpoint(self,payload,*,epoch,deadline,admit,write_gate):
        """Transport hook for the detached one-shot endpoint phase owner only."""
        begin=time.monotonic()
        if (type(payload) is not dict or payload.get("kind") not in ENDPOINT_KINDS
                or type(epoch) is not int or type(deadline) not in (int,float)
                or not begin<deadline<=begin+2 or not callable(admit) or not callable(write_gate)):
            raise Rejected("Invalid endpoint inference budget or phase.")
        check_worker_message(payload)
        return self._exchange(payload,begin,deadline-begin,endpoint_epoch=epoch,admit=admit,
                              write_gate=write_gate)

    def _exchange(self,payload,begin,timeout,*,endpoint_epoch=None,admit=None,write_gate=None):
        endpoint=endpoint_epoch is not None
        authored=endpoint and payload.get("kind") in (AUTHORED_SYMBOLIC_CONNECT_KIND,EXACT_EXISTING_CONNECT_KIND)
        wire=(json.dumps(payload,ensure_ascii=False,separators=(",",":"))+"\n").encode()
        with self.lock:
            if self._state!="ready" or self.proc is None or self.proc.poll() is not None:
                raise Rejected("Local worker is not ready; no model call made.")
            if endpoint and (endpoint_epoch!=self._epoch or time.monotonic()-begin>=timeout or not admit()):
                raise Rejected("Stale or expired endpoint dispatch.")
            self._state="busy"; epoch=self._epoch; proc=self.proc; inbox=self.responses
            self.last_metrics={}
        emitted=0
        try:
            # A wedged worker must not strand a writer past the interactive deadline.
            # Handle partial writes once; never resend an inference.
            fd=proc.stdin.fileno()
            os.set_blocking(fd,False)
            rest=memoryview(wire)
            def checked_write():
                with self.lock:
                    if (self._epoch!=epoch or self.proc is not proc
                            or self._state!="busy" or time.monotonic()-begin>=timeout):
                        raise EndpointWriteRevoked("Endpoint worker epoch or deadline changed.")
                    return os.write(fd,rest)
            with selectors.DefaultSelector() as poll:
                poll.register(fd,selectors.EVENT_WRITE)
                while rest:
                    if endpoint:
                        write_gate(None)
                    remaining=timeout-(time.monotonic()-begin)
                    if remaining<=0 or not poll.select(remaining):
                        if endpoint:
                            write_gate(None)
                        raise Rejected("Local inference timed out.")
                    try:
                        n=write_gate(checked_write) if endpoint else os.write(fd,rest)
                    except BlockingIOError:
                        continue
                    if not n: raise Rejected("Local inference input was closed.")
                    emitted+=n
                    rest=rest[n:]
            if authored:
                # Avoid waiting on a displaced owner after a completed write.
                # This is still a check of the same lease, not a second RPC.
                write_gate(None)
            result=self._receive(inbox,timeout-(time.monotonic()-begin))
            if "error" in result:
                raise Rejected("Local model failed: "+str(result["error"])[:96])
            if result.get("request_id")!=payload["request_id"]:
                raise Rejected("Local worker response did not match this drawing request.")
            if type(result.get("text")) is not str or type(result.get("metrics",{})) is not dict:
                raise Rejected("Local worker supplied no text result.")
            if endpoint:
                check_endpoint_response(payload,result["text"])
            if authored:
                write_gate(None)
            with self.lock:
                if epoch!=self._epoch or (authored and self.proc is not proc):
                    raise Rejected("Stale local inference result.")
                elapsed=time.monotonic()-begin
                if elapsed>timeout or (endpoint and elapsed>=timeout): raise Rejected("Local inference timed out.")
                self._state="ready"
                self.last_metrics=dict(result.get("metrics",{}),host_inference_s=time.monotonic()-begin)
            return result["text"]
        except EndpointWriteRevoked as exc:
            # Zero bytes leaves the already-ready worker clean for an unrelated
            # request. Any incomplete frame requires retiring this epoch, not
            # queuing a second body behind the truncated JSON.
            with self.lock:
                if self._epoch==epoch:
                    if authored and self.proc is not proc:
                        # A pathological same-epoch replacement must never
                        # be retired by this stale authored exchange. Retire
                        # only its captured old process if it has an input
                        # prefix/undrained request; otherwise leave uncertain
                        # ownership untouched. Ordinary cleanup unchanged.
                        if emitted:
                            self._retire_locked(proc)
                    elif emitted==0 and self.proc is proc and proc.poll() is None:
                        self._state="ready"
                    else:
                        self._invalidate_locked("failed")
            raise Rejected("Endpoint write was revoked.") from exc
        except Exception as exc:
            with self.lock:
                if self._epoch==epoch:
                    if authored and self.proc is not proc:
                        if emitted:
                            self._retire_locked(proc)
                    else:
                        self._invalidate_locked("failed")
            if isinstance(exc,Rejected): raise
            raise Rejected("Local inference failed; previous drawing unchanged.") from exc

    def cancel(self):
        """Preempt startup/inference without waiting for model shutdown on the UI thread."""
        with self.lock:
            if self._state in ("busy","starting"): self._invalidate_locked("cold")

    def close(self):
        with self.lock:
            if self._state!="closed": self._invalidate_locked("closed")
