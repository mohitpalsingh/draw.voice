"""Read-only launch provenance for the one desktop runtime. No model or UI imports."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from hashlib import sha256
import json
import os
from pathlib import Path
import stat
import subprocess
import sys

from .npu_worker import MODEL_SHA
from .runtime_paths import MODEL_NAME, model_paths, runtime_root
from .voice import HELPER

UNKNOWN = "unknown"
BRIDGES = ("choice_protocol", "endpoint_dispatch", "endpoint_entry")
REQUIRED = ("drawvoice/__init__.py", "drawvoice/app.py", "drawvoice/npu_worker.py",
            "drawvoice/runtime_paths.py", *(name + ".py" for name in BRIDGES))
SMALL_FILE_LIMIT = 8 * 1024 * 1024


def _json(data):
    return json.dumps(data, sort_keys=True, separators=(",", ":"), ensure_ascii=True)


def _sha(path):
    """Only small regular files; do not read a model, socket, FIFO or device."""
    try:
        with os.fdopen(os.open(path, os.O_RDONLY | os.O_NONBLOCK | os.O_NOFOLLOW), "rb") as f:
            info = os.fstat(f.fileno())
            if not stat.S_ISREG(info.st_mode) or info.st_size > SMALL_FILE_LIMIT:
                return UNKNOWN
            data = f.read(SMALL_FILE_LIMIT + 1)
            after = os.fstat(f.fileno())
            if ((len(data), after.st_size, after.st_mtime_ns, after.st_ctime_ns) !=
                    (info.st_size, info.st_size, info.st_mtime_ns, info.st_ctime_ns)):
                return UNKNOWN
            return sha256(data).hexdigest()
    except (ValueError, OSError):
        return UNKNOWN


def _source(root):
    paths = {root / name for name in REQUIRED}
    paths.update((root / "drawvoice").rglob("*.py"))
    paths.update((root / "native").glob("*.swift"))
    paths.add(root / "native/Info.plist")
    inventory = {}
    for path in sorted(paths):
        relative = path.relative_to(root).as_posix()
        try:
            ok = path.resolve(strict=True) == path
        except (OSError, RuntimeError):
            ok = False
        inventory[relative] = _sha(path) if ok else UNKNOWN
    # An import from a different checkout is not this source digest. Never silently
    # attest the local bridge in place of what the process actually imported.
    mismatches = []
    for name in BRIDGES:
        module = sys.modules.get(name)
        if module is not None:
            origin = getattr(module, "__file__", None)
            try:
                if not origin or Path(origin).resolve(strict=True) != root / (name + ".py"):
                    mismatches.append(name)
            except (TypeError, OSError, RuntimeError):
                mismatches.append(name)
    if mismatches or UNKNOWN in inventory.values():
        return UNKNOWN, inventory, mismatches
    return sha256(_json(inventory).encode()).hexdigest(), inventory, mismatches


def _git(root, *args):
    # Report this checkout even under a caller's alternate GIT_DIR / GIT_INDEX_FILE.
    if not (root / ".git").exists():
        return None
    try:
        env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
        p = subprocess.run(["git", "--no-optional-locks", "-c", "core.fsmonitor=false",
                            "-C", str(root), *args], cwd=root, shell=False,
                           env=env, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                           stderr=subprocess.DEVNULL, check=False, timeout=1.0)
        return p.stdout.decode("utf-8", "replace").strip() if p.returncode == 0 else None
    except (OSError, subprocess.TimeoutExpired):
        return None


def _binary(path):
    """Keep the invoked venv path as well as the underlying resolved binary."""
    try:
        real = path.resolve(strict=True)
    except (OSError, RuntimeError):
        return {"entry": str(path), "resolved": UNKNOWN, "sha256": UNKNOWN}
    return {"entry": str(path), "resolved": str(real), "sha256": _sha(real)}


@dataclass(frozen=True)
class BuildIdentity:
    build_id: str
    _launch_json: str

    def receipt(self, *, mode=UNKNOWN, input_channel=UNKNOWN, model_state=UNKNOWN):
        """Return a detached JSON record; no transcript, board, environment or argv."""
        record = json.loads(self._launch_json)
        record.update(build_id=self.build_id, mode=mode or UNKNOWN,
                      input_channel=input_channel or UNKNOWN, model_state=model_state or UNKNOWN)
        return record


def capture_build_identity() -> BuildIdentity:
    """Call once per launch. Only the pinned worker itself hashes the large model."""
    started = datetime.now(timezone.utc).isoformat(timespec="milliseconds")
    root = Path(__file__).resolve().parents[1]
    source, inventory, mismatches = _source(root)
    commit = _git(root, "rev-parse", "--verify", "HEAD") or UNKNOWN
    tags = _git(root, "tag", "--points-at", "HEAD")
    dirt = _git(root, "status", "--porcelain=v1", "-uall", "--",
                "drawvoice", "native", *(name + ".py" for name in BRIDGES))
    record = {
        "schema": "drawvoice.build/v1", "launch_utc": started,
        "git_commit": commit, "git_exact_tags": UNKNOWN if tags is None else tags.splitlines(),
        "source_dirty": UNKNOWN if dirt is None else bool(dirt),
        "source_sha256": source, "unidentified_source_files": [k for k,v in inventory.items() if v == UNKNOWN],
        "foreign_imports": mismatches, "bridge_sha256": {n: inventory[n + ".py"] for n in BRIDGES},
        "application_path": str(root / "drawvoice/app.py"),
        "application_sha256": inventory["drawvoice/app.py"],
        "interpreter": _binary(Path(sys.executable)), "python_version": sys.version.split()[0],
        "worker_path": str(root / "drawvoice/npu_worker.py"),
        "worker_sha256": inventory["drawvoice/npu_worker.py"],
        "native_speech_helper": dict(_binary(HELPER), executable=os.access(HELPER, os.X_OK)),
        "native_speech_plist": _binary(HELPER.parents[1] / "Info.plist"),
        "worker_lock_sha256": _sha(root / "requirements-worker-macos-arm64.lock"),
        "renderer_lock_sha256": _sha(root / "requirements-renderer-macos-arm64.lock"),
        "backend": "LiteRT / Gemma 4 E2B / requested NPU",
        "model_expected_sha256": MODEL_SHA, "model_verified_sha256_at_capture": UNKNOWN,
        "model_configured_path": str(runtime_root() / "models" / MODEL_NAME),
        "model_path": UNKNOWN, "model_bytes": UNKNOWN, "worker_interpreter": UNKNOWN,
    }
    try:
        python, model, _ = model_paths()
        record["worker_interpreter"] = _binary(Path(python))
        actual = Path(model).resolve(strict=True)
        info = actual.stat()
        if stat.S_ISREG(info.st_mode):
            record.update(model_path=str(actual), model_bytes=info.st_size)
    except (OSError, ValueError, RuntimeError):
        pass
    # Include actual built helper and interpreter bytes as well as source. A
    # stale speech binary must not receive the same ID as a rebuilt one.
    # This is an inventory fingerprint, not a signature or source/binary proof.
    artifacts = {"source": source, "helper": record["native_speech_helper"]["sha256"],
                 "plist": record["native_speech_plist"]["sha256"],
                 "interpreter": record["interpreter"]["sha256"],
                 "worker_interpreter": (record["worker_interpreter"].get("sha256", UNKNOWN)
                                        if isinstance(record["worker_interpreter"], dict) else UNKNOWN),
                 "worker_lock": record["worker_lock_sha256"],
                 "renderer_lock": record["renderer_lock_sha256"], "model_pin": MODEL_SHA}
    record["artifact_inventory_sha256"] = sha256(_json(artifacts).encode()).hexdigest()
    record["artifact_inventory_complete"] = UNKNOWN not in artifacts.values()
    build_id = f"dv:{commit[:12]}:{record['artifact_inventory_sha256'][:16]}"
    return BuildIdentity(build_id, _json(record))
