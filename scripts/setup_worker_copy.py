"""Offline same-machine provisioning helper. Never imports source-site packages.

The pinned expanded tree is an optional migration INPUT to the normal installer,
not an inference path. This helper does not locate or launch any model.
"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path
import shutil
import stat
import sys

# Expanded CPython 3.13 arm64 migration payload on the reference developer Mac.
EXPECTED = 'c6d9272cc394eedf91ca9f21c9b86bdf8bddf68b55b0bacc936d2d52b68a2cd0'
KNOWN = frozenset(("PIL", "ai_edge_litert_sdk_apple_coreai", "coreai", "litert_lm",
                   "ml_dtypes", "numpy", "psutil", "typing_extensions.py", "yuvio",
                   "ai_edge_litert_sdk_apple_coreai_nightly-2.6.0.dev20261218.dist-info",
                   "coreai_core-1.0.0.dist-info", "litert_lm_api_nightly-0.21.0.dev20261217.dist-info",
                   "ml_dtypes-0.6.0.dist-info", "numpy-2.5.5.dist-info", "pillow-13.0.0.dist-info",
                   "psutil-7.2.2.dist-info", "typing_extensions-4.16.0.dist-info", "yuvio-1.6.dist-info"))
SKIP_ROOT = {"__pycache__", "_virtualenv.pth", "_virtualenv.py"}


def inventory(site):
    if not stat.S_ISDIR(site.lstat().st_mode):
        raise ValueError("Expanded worker input must be a regular CPython 3.13 environment.")
    entries = {p.name for p in site.iterdir()} - SKIP_ROOT
    if entries != KNOWN:
        raise ValueError("Worker package inventory differs from the qualified expanded input.")
    result = {}
    def visit(p):
        mode = p.lstat().st_mode
        if stat.S_ISDIR(mode):
            for item in sorted(p.iterdir()):
                if item.name != "__pycache__" and item.suffix != ".pyc":
                    visit(item)
        elif stat.S_ISREG(mode):
            with p.open("rb") as stream:
                result[p.relative_to(site).as_posix()] = hashlib.file_digest(stream, "sha256").hexdigest()
        else:
            raise ValueError("Non-regular worker package entry: " + str(p.relative_to(site)))
    for name in sorted(entries):
        visit(site / name)
    return result


def fingerprint(files):
    return hashlib.sha256(json.dumps(files, sort_keys=True, ensure_ascii=True,
                                     separators=(",", ":")).encode()).hexdigest()


def import_packages(source, target=None):
    files = inventory(source)
    if fingerprint(files) != EXPECTED:
        raise ValueError("Worker package bytes do not match the pinned migration fingerprint.")
    if target is None:
        return
    root = Path.home().resolve() / "Library/Application Support/draw.voice/runtime-v1"
    canonical = root / "litert-venv/lib/python3.13/site-packages"
    if target != canonical or target.resolve(strict=True) != canonical or (root / "READY").exists():
        raise ValueError("Refusing to write outside a new, unready app-owned environment.")
    if not stat.S_ISDIR(target.lstat().st_mode) or set(p.name for p in target.iterdir()) - SKIP_ROOT:
        raise ValueError("The destination must be a fresh app-owned venv.")
    for name in files:
        dst = target / name
        dst.parent.mkdir(parents=True, exist_ok=True)
        with (source / name).open("rb") as reader, dst.open("xb") as writer:
            shutil.copyfileobj(reader, writer)
        # SDK libraries are dlopen'ed, not executed by shell. Original package
        # permissions are not copied; only the owner's venv may be modified.
    if fingerprint(inventory(target)) != EXPECTED:
        raise ValueError("Worker copy changed during transfer; nothing is READY.")


if __name__ == "__main__":
    if len(sys.argv) not in (2, 3):
        raise SystemExit("Internal setup helper takes the source and optional destination site-packages.")
    try:
        import_packages(*(Path(p) for p in sys.argv[1:]))
    except (OSError, ValueError) as exc:
        raise SystemExit(str(exc))
