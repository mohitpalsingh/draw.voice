"""Read-only admission and watchdog for the opt-in Apple model. All sizes are bytes."""
from __future__ import annotations

import re
import subprocess
import threading
from collections.abc import Callable


GIB = 1 << 30
DESKTOP_RESERVE = 7 * GIB
WORKSPACE_ESTIMATE = 4 * GIB


def _output(command):
    return subprocess.run(command, capture_output=True, text=True, check=True,
                          timeout=3).stdout


def _vm_used(text):
    page = re.search(r"page size of (\d+) bytes", text)
    if not page:
        raise ValueError("unknown vm_stat page size")
    # These three physical buckets are distinct. Do not add wired allocations to
    # per-process RSS or count file-backed cache as unreclaimable application RAM.
    values = [re.search(r"^" + field + r":\s*(\d+)\.", text, re.M) for field in
              ("Anonymous pages", "Pages wired down", "Pages occupied by compressor")]
    if not all(values):
        raise ValueError("unknown vm_stat fields")
    return int(page[1]) * sum(int(value[1]) for value in values)


def _swap(text):
    m = re.search(r"\bused\s*=\s*([\d.]+)([KMGT]?)\b", text)
    if not m:
        raise ValueError("unknown swapusage format")
    return round(float(m[1]) * (1024 ** (" KMGT".index(m[2]) if m[2] else 0)))


def host_sample():
    try:
        raw = _output(["/usr/sbin/sysctl", "hw.memsize", "vm.swapusage",
                       "kern.memorystatus_vm_pressure_level"])
        fields = dict(s.split(": ", 1) for s in raw.splitlines() if ": " in s)
        size = int(fields["hw.memsize"])
        used = _vm_used(_output(["/usr/bin/vm_stat"]))
        return {"physical_bytes": size, "host_nonfile_proxy_bytes": used,
                "host_headroom_proxy_bytes": size - used,
                "swap_used_bytes": _swap(fields["vm.swapusage"]),
                "pressure_level": int(fields["kern.memorystatus_vm_pressure_level"])}
    except (OSError, subprocess.SubprocessError, KeyError, ValueError) as exc:
        if isinstance(exc, PermissionError) or "permitted" in (getattr(exc,"stderr","") or "").lower():
            raise RuntimeError("Permission denied reading host memory counters.") from exc
        raise RuntimeError("Cannot verify host memory, pressure and swap counters.") from exc


def check_admission(snapshot, model_bytes):
    estimate = model_bytes + WORKSPACE_ESTIMATE
    if model_bytes <= 0 or snapshot["physical_bytes"] <= 0:
        raise RuntimeError("Missing model or host size.")
    if snapshot["pressure_level"] != 1:
        raise RuntimeError("Host memory pressure is not normal.")
    if 4 * estimate > 3 * snapshot["physical_bytes"]:
        raise RuntimeError("Estimated model stack exceeds 75% of physical memory.")
    headroom = snapshot["host_headroom_proxy_bytes"] - estimate
    if headroom < DESKTOP_RESERVE:
        raise RuntimeError("Loading the model would breach the 7 GiB desktop reserve.")
    return {**snapshot, "model_file_bytes": model_bytes, "stack_reservation_bytes": estimate,
            "projected_headroom_proxy_bytes": headroom}


def require_admission(model_bytes):
    return check_admission(host_sample(), model_bytes)


def _rss(pid):
    if pid is None:
        return None
    try:
        return int(_output(["/bin/ps", "-p", str(pid), "-o", "rss="]).strip()) * 1024
    except (OSError, subprocess.SubprocessError, ValueError):
        return None


class Watch:
    """Samples the host, terminates only the caller's model on a resource breach."""
    def __init__(self, initial, pid: Callable, stop: Callable, interval=.25):
        self.initial, self.pid, self.stop, self.interval = initial, pid, stop, interval
        self.done = threading.Event()
        self.thread = None
        self.reason = None
        self.samples = 0
        self.peak_worker_rss_bytes = None
        self.min_host_headroom_proxy_bytes = initial["host_headroom_proxy_bytes"]
        self.max_swap_growth_bytes = 0

    def _observe(self):
        now = host_sample()
        rss = _rss(self.pid())
        self.samples += 1
        if rss is not None:
            self.peak_worker_rss_bytes = max(self.peak_worker_rss_bytes or 0, rss)
        headroom = now["host_headroom_proxy_bytes"]
        self.min_host_headroom_proxy_bytes = min(self.min_host_headroom_proxy_bytes, headroom)
        change = now["swap_used_bytes"] - self.initial["swap_used_bytes"]
        self.max_swap_growth_bytes = max(self.max_swap_growth_bytes, change)
        if change > 0 or headroom < DESKTOP_RESERVE or now["pressure_level"] != 1:
            raise RuntimeError("Host swap grew, reserve breached, or pressure not normal.")
        if rss is not None and 4 * rss > 3 * now["physical_bytes"]:
            raise RuntimeError("Worker RSS exceeds 75% of physical memory.")

    def _run(self):
        while not self.done.wait(self.interval):
            try:
                self._observe()
            except Exception as exc:
                self.reason = str(exc)
                self.stop()
                break

    def __enter__(self):
        self.thread = threading.Thread(target=self._run, daemon=True)
        self.thread.start()
        return self

    def __exit__(self, *args):
        self.done.set()
        self.thread.join()
        if not self.reason:
            try:
                self._observe()
            except RuntimeError as exc:
                self.reason = str(exc)
                self.stop()

    def stats(self):
        return {k: getattr(self, k) for k in ("samples", "reason", "peak_worker_rss_bytes",
               "min_host_headroom_proxy_bytes", "max_swap_growth_bytes")}
