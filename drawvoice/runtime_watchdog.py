"""Independent, epoch-local memory supervision of the app's one child.

No signals, model imports, board/text or worker RPCs. The planner owns process
retirement. Every OS probe is bounded, and missing evidence is a failure.
"""
from __future__ import annotations

from collections import deque
from dataclasses import dataclass
from datetime import datetime
import os
import subprocess
import threading
import time

from .runtime_guard import DESKTOP_RESERVE, WORKSPACE_ESTIMATE, _swap, _vm_used

INTERVAL = .25
PROBE_TIMEOUT = .75
STARTUP_SAMPLE_TIMEOUT = 3.0
MAX_SAMPLE_AGE = 3.0
MAX_SAMPLES = 32
_FIELDS = ("physical_bytes", "host_nonfile_proxy_bytes",
           "host_headroom_proxy_bytes", "swap_used_bytes", "pressure_level")


class GuardFailure(RuntimeError):
    """Fixed, non-sensitive failure category."""


class _ChildDisappearing(GuardFailure):
    """Only an empty ps selection or an exact child row with zero RSS.

    These observations are failures until the owned Popen independently
    confirms exit during deliberate retirement. Never use this category for
    malformed output, permission denied, timeout, or a different identity.
    """
    def __init__(self, identity=None):
        super().__init__("worker_identity_unavailable")
        self.identity = identity


@dataclass(frozen=True, slots=True)
class _ChildObservation:
    """The parsed positive ps row, even if Popen reports exit just afterward."""
    identity: tuple[int, int, str]
    rss: int
    exited: bool = False


def _output(argv):
    return subprocess.run(argv, capture_output=True, text=True, check=True,
                          env={"PATH": "/usr/bin:/bin:/usr/sbin:/sbin", "LC_ALL": "C"},
                          timeout=PROBE_TIMEOUT).stdout


def _host():
    raw = _output(["/usr/sbin/sysctl", "hw.memsize", "vm.swapusage",
                   "kern.memorystatus_vm_pressure_level"])
    fields = dict(s.split(": ", 1) for s in raw.splitlines() if ": " in s)
    physical = int(fields["hw.memsize"])
    used = _vm_used(_output(["/usr/bin/vm_stat"]))
    return {"physical_bytes": physical, "host_nonfile_proxy_bytes": used,
            "host_headroom_proxy_bytes": physical - used,
            "swap_used_bytes": _swap(fields["vm.swapusage"]),
            "pressure_level": int(fields["kern.memorystatus_vm_pressure_level"])}


def _validated_host(snapshot):
    try:
        now = {k: snapshot[k] for k in _FIELDS}
    except (TypeError, KeyError, IndexError):
        raise GuardFailure("invalid_host_sample") from None
    if (any(type(v) is not int or v < 0 for v in now.values()) or
            now["physical_bytes"] <= 0 or
            now["host_nonfile_proxy_bytes"] + now["host_headroom_proxy_bytes"] != now["physical_bytes"]):
        raise GuardFailure("invalid_host_sample")
    return now


def _child_identity(proc):
    """Sample only the still-owned direct child; never search or signal a PID."""
    if proc.poll() is not None:
        raise GuardFailure("worker_exited")
    try:
        try:
            text = _output(["/bin/ps", "-p", str(proc.pid),
                            "-o", "pid=", "-o", "ppid=", "-o", "lstart=", "-o", "rss="])
        except subprocess.CalledProcessError as exc:
            # ps -p returns status 1 with no selected row after the process
            # disappears. Do not treat other command failures as an exit.
            if (exc.returncode == 1 and isinstance(exc.stdout, str) and
                    isinstance(exc.stderr, str) and not exc.stdout.strip() and not exc.stderr.strip()):
                raise _ChildDisappearing() from None
            raise
        parts = text.split()
        if not parts:
            raise _ChildDisappearing()
        if len(parts) != 8:
            raise ValueError("unexpected ps layout")
        pid, parent = map(int, parts[:2])
        started = " ".join(parts[2:-1])
        datetime.strptime(started, "%a %b %d %H:%M:%S %Y")
        rss = int(parts[-1]) * 1024
        if pid != proc.pid or parent != os.getpid():
            raise GuardFailure("worker_identity_changed")
        identity = (pid, parent, started)
        if rss == 0:
            raise _ChildDisappearing(identity)
        if rss < 0:
            raise ValueError("unknown worker RSS")
        # Exit does not erase an already-observed identity or nonzero RSS.
        # The sampler must validate the row before deciding whether a
        # confirmed exit during deliberate retirement is expected.
        return _ChildObservation(identity, rss, proc.poll() is not None)
    except GuardFailure:
        raise
    except (OSError, subprocess.SubprocessError, ValueError, OverflowError):
        raise GuardFailure("worker_identity_unavailable") from None


def _confirmed_retiring_exit(proc):
    """Wait briefly for the exact child's exit status, never infer it from ps.

    Popen.poll can temporarily return None while another thread is reaping
    this same child in Popen.wait. A bounded wait resolves that transition
    without treating a live worker with unknown RSS as safely retired.
    Called only during retirement and under process_lock.
    """
    try:
        proc.wait(timeout=INTERVAL)
        return proc.poll() is not None
    except (OSError, subprocess.SubprocessError):
        return False


class RuntimeWatchdog:
    """One daemon per worker epoch, started before a child can receive its handshake.

    All probes happen outside the watchdog lock. The callback never runs under
    that lock. The caller must only wait for observations outside its own lock.
    """

    def __init__(self, baseline, on_failure, *, model_bytes):
        self.initial = _validated_host(baseline)
        if type(model_bytes) is not int or model_bytes <= 0:
            raise GuardFailure("invalid_model_reservation")
        self._reservation = model_bytes + WORKSPACE_ESTIMATE
        if 4 * self._reservation > 3 * self.initial["physical_bytes"]:
            raise GuardFailure("model_reservation_limit")
        self._check_host(self.initial)
        self._check_projected(self.initial)
        self.on_failure = on_failure
        self._lock = threading.Lock()
        self.process_lock = threading.Lock()
        self._event = threading.Event()
        self._wake = threading.Event()
        self._done = threading.Event()
        self._finished = threading.Event()
        self._sampling = False
        self._notified = False
        self._proc = None
        self._identity = None
        self._thread = None
        self._begin = time.monotonic()
        self._last_host = self._last_worker = None
        self._retiring = False
        self._released = False
        self._reason = None
        self._samples = deque(maxlen=MAX_SAMPLES)
        self._count = 0
        self._min_headroom = self.initial["host_headroom_proxy_bytes"]
        self._peak_rss = None
        self._max_swap_growth = 0

    def _check_host(self, now):
        if now["physical_bytes"] != self.initial["physical_bytes"]:
            raise GuardFailure("host_size_changed")
        if now["pressure_level"] != 1:
            raise GuardFailure("host_pressure")
        if now["host_headroom_proxy_bytes"] < DESKTOP_RESERVE:
            raise GuardFailure("desktop_reserve")
        if now["swap_used_bytes"] > self.initial["swap_used_bytes"]:
            raise GuardFailure("swap_growth")

    def _check_projected(self, now):
        if now["host_headroom_proxy_bytes"] - self._reservation < DESKTOP_RESERVE:
            raise GuardFailure("projected_desktop_reserve")

    def start(self):
        with self._lock:
            if self._thread is not None or self._done.is_set():
                raise GuardFailure("invalid_watchdog_lifecycle")
            self._thread = threading.Thread(target=self._run, daemon=True)
            self._thread.start()

    def attach(self, proc):
        with self._lock:
            if self._reason or self._done.is_set() or self._retiring or self._proc is not None:
                raise GuardFailure(self._reason or "invalid_watchdog_lifecycle")
            self._proc = proc
            self._last_worker = None
            self._event.clear()
        self._wake.set()

    def release(self, proc, startup_fd=None):
        """Authorize and optionally send the one nonblocking startup byte atomically."""
        with self._lock:
            if self._released or proc is None or not self._fresh_locked(proc):
                raise GuardFailure(self._reason or "invalid_watchdog_lifecycle")
            if startup_fd is not None and os.get_blocking(startup_fd):
                raise GuardFailure("invalid_watchdog_lifecycle")
            self._released = True
            if startup_fd is not None:
                return os.write(startup_fd, b"W")

    def publish(self, proc, publish):
        """Linearize a short host-only acknowledgment against a failure latch.

        Caller holds the planner lock. The callback must not call the planner,
        block, perform I/O, or execute a model/worker operation.
        """
        with self._lock:
            if proc is None or proc.poll() is not None:
                self._latch_locked("worker_exited")
                raise GuardFailure(self._reason)
            if not self._released or not self._fresh_locked(proc):
                self._latch_locked("watchdog_sample_stale")
                raise GuardFailure(self._reason)
            return publish()

    def write_inference(self, proc, fd, data):
        """Linearize one nonblocking transport write against the failure latch.

        The planner holds its epoch lock and owns the input pipe, so no other
        planner operation can close it or switch its worker in this interval.
        Do not wait for pipe capacity, retry, or perform worker RPCs here.
        """
        with self._lock:
            if proc is None or proc.poll() is not None:
                self._latch_locked("worker_exited")
                raise GuardFailure(self._reason)
            if not self._released or not self._fresh_locked(proc):
                self._latch_locked("watchdog_sample_stale")
                raise GuardFailure(self._reason)
            if os.get_blocking(fd):
                self._latch_locked("invalid_watchdog_lifecycle")
                raise GuardFailure(self._reason)
            return os.write(fd, data)

    def begin_retirement(self):
        with self._lock:
            self._retiring = True
            self._event.set()
        self._wake.set()

    def finish(self):
        # Signal stop immediately, but don't report finished until a running
        # observation has settled and its fault, if any, is in the receipt.
        with self._lock:
            self._done.set()
            self._event.set()
            if self._thread is None and not self._sampling:
                self._finished.set()
        self._wake.set()

    def _fresh_locked(self, proc):
        now = time.monotonic()
        t = self._last_host if proc is None else self._last_worker
        return (not self._reason and not self._done.is_set() and not self._retiring
                and self._proc is proc and t is not None and now - t <= MAX_SAMPLE_AGE)

    def permits(self, proc):
        with self._lock:
            return self._fresh_locked(proc)

    def _latch_locked(self, reason):
        """Revoke every permit with the same lock used to validate observations."""
        if self._reason is None:
            self._reason = reason
        self._last_host = self._last_worker = None
        self._event.set()

    def _latch(self, reason):
        with self._lock:
            self._latch_locked(reason)

    def note_failure(self, reason):
        """Caller already owns retirement. Do not re-enter its planner lock."""
        with self._lock:
            if self._reason is None:
                self._notified = True
            self._latch_locked(reason)

    def await_sample(self, proc):
        deadline = time.monotonic() + STARTUP_SAMPLE_TIMEOUT
        while True:
            with self._lock:
                if self._fresh_locked(proc):
                    return
                if self._reason or self._done.is_set() or self._retiring or self._proc is not proc:
                    raise GuardFailure(self._reason or "watchdog_cancelled")
                self._event.clear()
            remaining = deadline - time.monotonic()
            if remaining <= 0 or not self._event.wait(remaining):
                self.note_failure("watchdog_sample_timeout")
                raise GuardFailure("watchdog_sample_timeout")

    def _sample(self):
        with self._lock:
            if self._done.is_set():
                return
            if self._sampling:
                self._latch_locked("watchdog_internal_failure")
                raise GuardFailure("watchdog_internal_failure")
            self._sampling = True
            proc = self._proc
        try:
            try:
                raw = _host()
            except GuardFailure as exc:
                self._latch(str(exc))
                raise
            except (OSError, subprocess.SubprocessError, ValueError, KeyError, OverflowError):
                self._latch("host_counters_unavailable")
                raise GuardFailure("host_counters_unavailable") from None
            stamp = time.monotonic()
            with self._lock:
                try:
                    now = _validated_host(raw)
                    self._count += 1
                    headroom = now["host_headroom_proxy_bytes"]
                    growth = now["swap_used_bytes"] - self.initial["swap_used_bytes"]
                    self._min_headroom = min(self._min_headroom, headroom)
                    self._max_swap_growth = max(self._max_swap_growth, growth)
                    row = {"elapsed_ms": round(1000 * (stamp-self._begin)),
                           "host_headroom_proxy_bytes": headroom,
                           "swap_growth_bytes": growth, "pressure_level": now["pressure_level"],
                           "worker_rss_bytes": None}
                    self._samples.append(row)
                    self._check_host(now)
                    if not self._released and not self._retiring:
                        self._check_projected(now)
                except GuardFailure as exc:
                    # Record the bad sample and revoke authorization as one
                    # transaction. Never expose a recorded violation beside an
                    # older good permission, even before _run sends its callback.
                    self._latch_locked(str(exc))
                    raise
                except Exception:
                    self._latch_locked("watchdog_internal_failure")
                    raise GuardFailure("watchdog_internal_failure") from None

            child = None
            retiring_at_probe = False
            if proc is not None:
                # Prevent a monitor poll from reaping the completed child
                # between retirement's own poll and Popen signal operation.
                with self.process_lock:
                    with self._lock:
                        retiring_at_probe = self._retiring
                    try:
                        child = _child_identity(proc)
                    except _ChildDisappearing as exc:
                        # A normal shutdown may produce no ps row or a zero
                        # RSS row before Popen publishes its exit status. Only
                        # a retirement probe with matching prior identity (if
                        # available) and independently confirmed child exit
                        # may omit the final RSS. Every other case stays red.
                        with self._lock:
                            previous = self._identity
                        if (exc.identity is not None and previous is not None and
                                exc.identity != previous):
                            self._latch("worker_identity_changed")
                            raise GuardFailure("worker_identity_changed") from None
                        if retiring_at_probe and _confirmed_retiring_exit(proc):
                            return
                        self._latch(str(exc))
                        raise
                    except GuardFailure as exc:
                        if str(exc) == "worker_exited" and retiring_at_probe:
                            # An expected exit in a probe that began during
                            # deliberate retirement is not a resource failure.
                            return
                        self._latch(str(exc))
                        raise
                    except Exception:
                        self._latch("watchdog_internal_failure")
                        raise GuardFailure("watchdog_internal_failure") from None

            with self._lock:
                try:
                    if proc is not None:
                        if (type(child) is not _ChildObservation or type(child.rss) is not int
                                or child.rss <= 0 or type(child.exited) is not bool):
                            raise GuardFailure("worker_identity_unavailable")
                        identity, rss = child.identity, child.rss
                        row["worker_rss_bytes"] = rss
                        self._peak_rss = max(self._peak_rss or 0, rss)
                        if self._identity is not None and identity != self._identity:
                            raise GuardFailure("worker_identity_changed")
                        self._identity = identity
                        if 4 * rss > 3 * now["physical_bytes"]:
                            raise GuardFailure("worker_rss_limit")
                        if child.exited:
                            if not retiring_at_probe:
                                raise GuardFailure("worker_exited")
                            # Only a valid observed row at or below cap can
                            # coexist with a successfully confirmed exit.
                            return
                    # A detached, finished or failed epoch never reacquires a
                    # lease even when a subsequent numeric observation is good.
                    if not self._reason and not self._retiring and not self._done.is_set() and self._proc is proc:
                        self._last_host = stamp
                        if proc is not None:
                            self._last_worker = stamp
                    self._event.set()
                except GuardFailure as exc:
                    self._latch_locked(str(exc))
                    raise
                except Exception:
                    self._latch_locked("watchdog_internal_failure")
                    raise GuardFailure("watchdog_internal_failure") from None
        except GuardFailure:
            raise
        except Exception:
            self._latch("watchdog_internal_failure")
            raise GuardFailure("watchdog_internal_failure") from None
        finally:
            with self._lock:
                self._sampling = False
                if self._thread is None and self._done.is_set():
                    self._finished.set()

    def _fail(self, reason):
        # Faults are latched by _sample before it raises. Dispatch once, even
        # if finish/retirement has since occurred; the planner checks the epoch.
        with self._lock:
            self._latch_locked(reason)
            if self._notified:
                return
            self._notified = True
            reason = self._reason
        self.on_failure(self, reason)

    def _run(self):
        try:
            while not self._done.is_set():
                self._wake.clear()
                try:
                    self._sample()
                except GuardFailure as exc:
                    self._fail(str(exc))
                except Exception:
                    self._fail("watchdog_internal_failure")
                # Continue during retirement until the captured child exits.
                self._wake.wait(INTERVAL)
        finally:
            self._finished.set()

    def stats(self):
        with self._lock:
            return {"samples": self._count, "reason": self._reason,
                    "peak_worker_rss_bytes": self._peak_rss,
                    "min_host_headroom_proxy_bytes": self._min_headroom,
                    "max_swap_growth_bytes": self._max_swap_growth,
                    "recent_samples": [dict(row) for row in self._samples],
                    "released": self._released, "retiring": self._retiring,
                    "finished": self._finished.is_set()}
