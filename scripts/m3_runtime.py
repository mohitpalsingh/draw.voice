"""Resource-limited, offline E2B measurement seam; never opens a microphone."""
from __future__ import annotations

import hashlib
import json
import math
import os
from pathlib import Path
import platform
import re
import subprocess
import sys
import tempfile
import time

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from drawvoice.runtime_guard import Watch, require_admission

SHA = "219d577d9d0b4c41a73af8adeb9a1762ddab1326183daaf543f8c39bc71a3772"
MODEL_NAME = "gemma-4-E2B-it_coreai_4k_32k.litertlm"
PINS = {"litert-lm-api-nightly": "0.21.0.dev20261217",
        "ai-edge-litert-sdk-apple-coreai-nightly": "2.6.0.dev20261218"}


def default_paths():
    """Only consider the two documented installs, with no download or cache mutation."""
    d = Path.home() / "Library/Caches/draw.voice"
    previous = Path.home() / ".cache/ai-pr-review"
    for path, venv in ((d, "npu-venv"), (previous, "litert-venv")):
        py, model = path / venv / "bin/python", path / "models" / MODEL_NAME
        if py.is_file() and model.is_file():
            return py, model, ROOT / ".local/npu-cache"
    raise RuntimeError("Pinned model and interpreter not found in known read-only locations.")


def digest(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def preflight(python, model, cache):
    """Does not import LiteRT, run inference, access the net, or write to the cache."""
    model, cache = Path(model), Path(cache)
    if platform.system() != "Darwin" or platform.machine() != "arm64":
        raise RuntimeError("The pinned backend requires macOS on Apple silicon.")
    macos = platform.mac_ver()[0]
    if not macos or int(macos.split(".")[0]) < 27:
        raise RuntimeError("The pinned backend requires macOS 27+.")
    observed = digest(model)
    if observed != SHA:
        raise RuntimeError("Pinned E2B checksum mismatch.")
    code = ("import importlib.metadata as m,json,platform;print(json.dumps(["
            "platform.python_version(),{n:m.version(n) for n in " + repr(tuple(PINS)) + "}]))")
    py, versions = json.loads(subprocess.check_output(
        [str(python), "-I", "-B", "-c", code], text=True, timeout=8))
    if versions != PINS:
        raise RuntimeError("Pinned LiteRT/CoreAI package versions do not match.")
    sample = require_admission(model.stat().st_size)
    return {"macos": macos, "macos_build": subprocess.check_output(
        ["/usr/bin/sw_vers", "-buildVersion"], text=True).strip(),
        "arch": platform.machine(), "chip":subprocess.check_output(
        ["/usr/sbin/sysctl","-n","machdep.cpu.brand_string"], text=True).strip(),
        "sha256": observed, "python": py, "runtime": versions, "admission": sample,
        "existing_compile_cache": cache.exists() and any(cache.iterdir()),
        "requested_backend": "LiteRT-LM NPU / Apple CoreAI",
        "observed_physical_placement": "unknown", "physical_mic_used": False}


def diagnostics(stderr_path):
    """Emit classified signals rather than runtime/user paths, transcripts or raw stderr."""
    if stderr_path is None or not Path(stderr_path).exists():
        return []
    with open(stderr_path, "rb") as f:
        buf = f.read(512 * 1024).decode("utf-8", "replace")
    markers = {
        "missing_metal_device": r"missingMetalDevice",
        "permission_denied": r"Operation not permitted|Permission denied",
        "constraint_provider_error": r"(LL_GUIDANCE|constraint)[^\n]*(not supported|fail|unavailable|not registered)|unsupported[^\n]*constraint",
        "coreai_backend_initialized": r"Initializing Apple CoreAI Dispatch backend",
        "npu_accelerator_registered": r"NPU accelerator registered",
        "coreai_compile_failure": r"loadFunction\([^\n]*failed",
        "npu_prefill_selected": r"Detected NPU prefill size",
        "verification_failed": r"Unexpected model checksum|checksum mismatch"}
    return [k for k, pat in markers.items() if re.search(pat, buf, re.I)]


def classify(exc, markers=(), resource_reason=None):
    text = str(exc).lower()
    if "permission denied" in text or "permission_denied" in markers:
        return "permission_denied"
    if "cannot verify" in text and "counter" in text:
        return "counters_unavailable"
    if resource_reason or any(x in text for x in ("swap", "reserve", "pressure", "headroom", "stack exceeds")):
        return "resource_blocked"
    if "missing_metal_device" in markers:
        return "device_unavailable"
    if "constraint_provider_error" in markers:
        return "constraint_provider_error"
    if "timed out" in text or "timeout" in text or "deadline" in text:
        return "timeout"
    if any(x in text for x in ("checksum", "pinned", "runtime version")):
        return "artifact_mismatch"
    return "runtime_error"


class GuardedProbe:
    """Own just one offline worker. Call start only after opt-in. Never logs raw utterances."""
    def __init__(self, python, model, cache):
        self.python, self.path, self.cache = str(python), Path(model), Path(cache)
        self.planner = self.watch = self.tmp = self.stderr_path = self.owned = None
        self.report = {}
        self.final_stats = {}

    def _kill_own_worker(self):
        # No process search or PID-based signalling. Popen tracks only our child.
        if self.planner is not None:
            proc = getattr(self.planner, "proc", None)
            if proc is not None and proc.poll() is None:
                try:
                    proc.terminate()
                except ProcessLookupError:
                    pass

    def start(self):
        if self.planner is not None:
            raise RuntimeError("Worker already started.")
        from drawvoice.planner import LocalPlanner
        self.report = preflight(self.python, self.path, self.cache)
        self.tmp = tempfile.TemporaryDirectory(prefix="drawvoice-m3-runtime-")
        self.stderr_path = Path(self.tmp.name) / "worker.stderr"
        self.planner = LocalPlanner(self.python, str(self.path), str(self.cache),
                                    benchmark=True,
                                    stderr_path=self.stderr_path)
        self.watch = Watch(self.report["admission"], lambda: self.planner.pid,
                           self._kill_own_worker)
        self.watch.__enter__()
        start = time.perf_counter()
        try:
            self.planner.start()
            self.owned = self.planner.proc
            if self.watch.reason:
                raise RuntimeError(self.watch.reason)
        except BaseException:
            self.close()
            raise
        finally:
            self.report["process_start_to_ready_ms"] = round((time.perf_counter()-start)*1000, 3)
        return self

    __enter__ = start

    def infer(self, request, *, timeout=1.0):
        start = time.perf_counter()
        try:
            if not self.planner or not self.watch or self.watch.reason:
                raise RuntimeError("Worker unavailable.")
            text = self.planner.infer(request, timeout=timeout)
            if self.watch.reason:
                raise RuntimeError(self.watch.reason)
            return {"kind":"ok", "text":text, "wall_ms":round((time.perf_counter()-start)*1000,3),
                    "sdk_host_metrics":dict(self.planner.last_metrics)}
        except Exception as exc:
            markers = diagnostics(self.stderr_path)
            return {"kind":classify(exc, markers, self.watch.reason if self.watch else None),
                    "text":None, "wall_ms":round((time.perf_counter()-start)*1000,3),
                    "signals":markers, "exception":type(exc).__name__}

    def close(self):
        if self.planner:
            try:
                self.planner.close()
                # Production close is asynchronous for UI responsiveness. A
                # benchmark must reap that same child before another cold launch.
                if self.owned is not None:
                    try:
                        self.owned.wait(timeout=5)
                    except subprocess.TimeoutExpired:
                        self.owned.kill()
                        self.owned.wait(timeout=3)
            finally:
                if self.watch:
                    self.watch.__exit__(None,None,None)
                    self.final_stats = self.watch.stats()
                    self.watch = None
                self.report["signals"] = diagnostics(self.stderr_path)
                self.planner = None
        if self.tmp:
            self.tmp.cleanup()
            self.tmp = None

    def __exit__(self, *args):
        self.close()


def percentile(times, p):
    """Conservative nearest-rank percentile, including short diagnostic cohorts."""
    return sorted(times)[math.ceil(len(times)*p)-1] if times else None
