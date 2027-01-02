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
from .runtime_watchdog import RuntimeWatchdog, GuardFailure
from .runtime_paths import model_paths

MAX_LINE = 32768
# TERM wait (1s), KILL wait (2s), plus bounded watchdog/process-lock settling.
CLOSE_TIMEOUT = 5.0
_WORKER = Path(__file__).with_name("npu_worker.py")


def _worker_environment(fd):
    """No inherited Python, dynamic-loader, proxy, or third-party package overrides."""
    env = {"HOME": str(Path.home()), "PATH": "/usr/bin:/bin:/usr/sbin:/sbin",
           "LANG": "en_US.UTF-8", "DRAWVOICE_WORKER_FD": str(fd)}
    if os.environ.get("TMPDIR"):
        env["TMPDIR"] = os.environ["TMPDIR"]
    return env


class LocalPlanner:
    def __init__(self):
        self.python, self.model, self.cache = map(str, model_paths())
        self.lock = threading.Lock()
        self._retirement = threading.Condition(self.lock)
        self.proc = self.responses = None
        self._state = "cold"
        self._epoch = 0
        self._retiring = 0
        self._watch = self._last_watch = None
        self._cleanup_unconfirmed = False
        self.last_metrics = {}

    @property
    def memory_receipt(self):
        """Bounded, non-sensitive memory telemetry for the last launched epoch."""
        with self.lock:
            watch = self._watch or self._last_watch
            cleanup_unconfirmed = self._cleanup_unconfirmed
        return ({**watch.stats(), "cleanup_unconfirmed": cleanup_unconfirmed}
                if watch is not None else {"samples": 0, "reason": "not_started",
                                            "cleanup_unconfirmed": cleanup_unconfirmed})

    def _watch_failed(self, epoch, watch, reason):
        with self.lock:
            if self._epoch == epoch and self._watch is watch:
                self._invalidate_locked("failed")

    def _require_fresh_locked(self, proc):
        watch = self._watch
        if watch is None or not watch.permits(proc) or (proc is not None and proc.poll() is not None):
            if watch is not None:
                watch.note_failure("worker_exited" if proc is not None and proc.poll() is not None
                                   else "watchdog_sample_stale")
            self._invalidate_locked("failed")
            raise Rejected("Local worker memory supervision unavailable; drawing unchanged.")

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
            if self.proc is not None and self._state == "ready":
                try:
                    self._require_fresh_locked(self.proc)
                except Rejected:
                    pass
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

    def _retire_locked(self, proc, watch=None):
        if watch is not None:
            watch.begin_retirement()
        if proc is None:
            if watch is not None:
                watch.finish()
            return
        self._retiring += 1

        signal_lock = watch.process_lock if watch is not None else threading.Lock()

        def reap():
            exited = False
            try:
                # Use the captured direct child object, never a PID from ps.
                # Popen poll/wait/send_signal guard against reaped-child reuse.
                with signal_lock:
                    running = proc.poll() is None
                    if running:
                        proc.terminate()
                if running:
                    try:
                        proc.wait(timeout=1)
                    except subprocess.TimeoutExpired:
                        with signal_lock:
                            if proc.poll() is None:
                                proc.kill()
                        proc.wait(timeout=2)
            except (OSError, subprocess.SubprocessError):
                pass
            finally:
                try:
                    with signal_lock:
                        exited = proc.poll() is not None
                except (OSError, subprocess.SubprocessError):
                    pass
                if exited:
                    for stream in (proc.stdin, proc.stdout, proc.stderr):
                        if stream is not None:
                            try:
                                stream.close()
                            except OSError:
                                pass
                    if watch is not None:
                        watch.finish()
                # If termination cannot be established, lock out any new worker
                # and leave its dedicated monitor running. Never start a second
                # child on the assumption that cleanup happened.
                with self._retirement:
                    if exited:
                        self._retiring -= 1
                    else:
                        self._cleanup_unconfirmed = True
                    self._retirement.notify_all()
        threading.Thread(target=reap, daemon=True).start()

    def _invalidate_locked(self, state):
        self._epoch += 1
        proc, self.proc = self.proc, None
        inbox, self.responses = self.responses, None
        watch, self._watch = self._watch, None
        self._state = state
        if inbox is not None:
            try:
                inbox.put_nowait(None)
            except queue.Full:
                pass
        self._retire_locked(proc, watch)

    def start(self):
        """Explicit, blocking prewarm. Caller must use a background thread."""
        with self.lock:
            if self._state == "closed":
                raise Rejected("Local planner is closed.")
            if self.proc is not None and self.proc.poll() is None and self._state == "ready":
                self._require_fresh_locked(self.proc)
                return
            if self._state in ("starting", "busy") or self._retiring:
                raise Rejected("Local planner is busy.")
            if self.proc is not None:
                self._invalidate_locked("cold")
                if self._retiring:
                    raise Rejected("Previous local worker is retiring.")
            self._epoch += 1
            epoch, self._state = self._epoch, "starting"
        proc = watch = read_fd = write_fd = None
        try:
            if platform.system() != "Darwin" or platform.machine() not in ("arm64", "aarch64"):
                raise Rejected("The NPU backend requires Apple silicon macOS.")
            model_bytes = Path(self.model).stat().st_size
            baseline = require_admission(model_bytes)
            watch = RuntimeWatchdog(baseline,
                                lambda owner, reason: self._watch_failed(epoch, owner, reason),
                                model_bytes=model_bytes)
            inbox = queue.Queue(maxsize=2)
            with self.lock:
                if epoch != self._epoch:
                    raise Rejected("Local startup was cancelled.")
                self._watch = self._last_watch = watch
                watch.start()
            # Fresh host observation before spawning, then a child RSS and
            # identity observation before releasing the worker's startup pipe.
            watch.await_sample(None)
            with self.lock:
                if epoch != self._epoch:
                    raise Rejected("Local startup was cancelled.")
                self._require_fresh_locked(None)
                read_fd, write_fd = os.pipe()
                env = _worker_environment(read_fd)
                # -B alone still reads timestamp pycs; -I also ignores
                # PYTHONPYCACHEPREFIX. /dev/null is not a directory, so the
                # worker cannot use a stale local bytecode cache or write one.
                proc = subprocess.Popen([self.python, "-I", "-B", "-X", "pycache_prefix=/dev/null",
                                         "-u", str(_WORKER)], env=env, pass_fds=(read_fd,),
                    stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, bufsize=0)
                self.proc, self.responses = proc, inbox
                watch.attach(proc)
                os.close(read_fd)
                read_fd = None
            watch.await_sample(proc)
            with self.lock:
                if epoch != self._epoch or self.proc is not proc:
                    raise Rejected("Local startup was cancelled.")
                self._require_fresh_locked(proc)
                os.set_blocking(write_fd, False)
                if watch.release(proc, write_fd) != 1:
                    raise Rejected("Local worker startup handshake failed.")
                os.close(write_fd)
                write_fd = None
            threading.Thread(target=self._read, args=(proc, inbox), daemon=True).start()
            r = self._receive(inbox, 180)
            if r != {"ready": True}:
                raise Rejected("Local NPU initialization failed.")
            with self.lock:
                if epoch != self._epoch:
                    raise Rejected("Local startup was cancelled.")
                self._require_fresh_locked(proc)
                self._state = "ready"
        except Exception as exc:
            with self.lock:
                if self._epoch == epoch:
                    self._invalidate_locked("failed")
            if isinstance(exc, Rejected):
                raise
            raise Rejected(f"Local worker admission or startup failed: {exc}") from exc
        finally:
            for fd in (read_fd, write_fd):
                if fd is not None:
                    try:
                        os.close(fd)
                    except OSError:
                        pass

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
            self._require_fresh_locked(self.proc)
            return self._epoch

    def publish_if_current(self, epoch: int, publish) -> bool:
        """Commit a bounded host-only ACK against the still-valid worker epoch.

        Callback runs under planner -> watchdog locks; no planner re-entry, I/O,
        waiting, asynchronous work or worker RPC is permitted in that callback.
        """
        if type(epoch) is not int or not callable(publish):
            return False
        with self.lock:
            if epoch != self._epoch or self._state != "ready" or self.proc is None:
                return False
            watch = self._watch
            if watch is None:
                self._invalidate_locked("failed")
                return False
            try:
                return watch.publish(self.proc, publish)
            except GuardFailure as exc:
                watch.note_failure(str(exc))
                self._invalidate_locked("failed")
                return False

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
            self._require_fresh_locked(self.proc)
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
                    self._require_fresh_locked(proc)
                    # Freshness alone is not a write lease: a watchdog fault
                    # can latch while its callback waits for this planner lock.
                    return self._watch.write_inference(proc,fd,rest)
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
                        n=write_gate(checked_write) if endpoint else checked_write()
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
                self._require_fresh_locked(proc)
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
        """Final shutdown waits boundedly for the stock-owned child retirement.

        Cancel/watchdog callbacks still retire asynchronously. Only a confirmed
        retirement may return True; an unresolved child stays marked unsafe.
        """
        with self._retirement:
            if self._state!="closed": self._invalidate_locked("closed")
            settled = self._retirement.wait_for(
                lambda: self._retiring == 0 or self._cleanup_unconfirmed,
                timeout=CLOSE_TIMEOUT)
            if not settled:
                self._cleanup_unconfirmed = True
            return self._retiring == 0 and not self._cleanup_unconfirmed
