"""The single provisioned, app-owned LiteRT E2B runtime. No fallback or overrides."""
import os
from pathlib import Path
import stat

MODEL_NAME = "gemma-4-E2B-it_coreai_4k_32k.litertlm"
OWNER_MARKER = b"draw.voice offline runtime v1\n"


def runtime_root():
    return Path.home().resolve() / "Library/Application Support/draw.voice/runtime-v1"


def _private_dir(path):
    info = path.lstat()
    return stat.S_ISDIR(info.st_mode) and info.st_uid == os.getuid() and not info.st_mode & 0o022


def model_paths():
    root = runtime_root()
    python = root / "litert-venv/bin/python"
    model = root / "models" / MODEL_NAME
    cache = root / "npu-cache"
    marker = root / "READY"
    message = "Local Gemma setup was not found or is incomplete. See docs/M6-PROVENANCE.md."
    try:
        # No symlinked directory or foreign writable cache. A venv's interpreter
        # itself can legitimately be a symlink to its CPython installation.
        if (root.resolve(strict=True) != root or
                not all(_private_dir(p) for p in (root.parent, root, python.parent.parent,
                                                   python.parent, model.parent, cache))):
            raise ValueError(message)
        mi = marker.lstat()
        if (not stat.S_ISREG(mi.st_mode) or mi.st_uid != os.getuid() or
                mi.st_mode & 0o022 or mi.st_size != len(OWNER_MARKER) or
                marker.read_bytes() != OWNER_MARKER):
            raise ValueError(message)
        info = model.lstat()
        if (not stat.S_ISREG(info.st_mode) or info.st_uid != os.getuid() or
                info.st_mode & 0o022 or not python.is_file() or not os.access(python, os.X_OK)):
            raise ValueError(message)
    except (OSError, RuntimeError) as exc:
        raise ValueError(message) from exc
    return python, model, cache
