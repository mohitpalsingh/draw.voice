"""Freeze the local M3 stack-probe source for a reproducible, isolated diagnostic."""
from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
import tempfile

ROOT=Path(__file__).resolve().parents[1]


def snapshot():
    paths=sorted([*(ROOT/"drawvoice").glob("*.py"), ROOT/"scripts/m3_runtime.py",
                  ROOT/"scripts/probe_m3_stack.py",ROOT/"scripts/probe_m3_stack_fixed.py"])
    if not paths or not (ROOT/"drawvoice/stack_intent.py").is_file():
        raise RuntimeError("The stack implementation has not landed.")
    compiled=(ROOT/".local/npu-cache").resolve()
    if not compiled.is_dir():
        raise RuntimeError("Missing previously installed local compile cache. Do not implicitly start a new compile.")
    data={p.relative_to(ROOT).as_posix():p.read_bytes() for p in paths}
    # Re-read all files together; don't finish a freeze on concurrent source edits.
    if any(p.read_bytes()!=data[p.relative_to(ROOT).as_posix()] for p in paths):
        raise RuntimeError("Source changed during freeze. Wait for a stable candidate.")
    out=Path(tempfile.mkdtemp(prefix="drawvoice-m3-stack-snapshot-"))
    (out/".local").mkdir()
    (out/".local/npu-cache").symlink_to(compiled,target_is_directory=True)
    manifest={}
    for name, payload in data.items():
        f=out/name
        f.parent.mkdir(exist_ok=True)
        f.write_bytes(payload)
        f.chmod(0o400)
        manifest[name]=hashlib.sha256(payload).hexdigest()
    (out/"drawvoice").chmod(0o500)
    (out/"scripts").chmod(0o500)
    receipt=out/"FROZEN-SOURCES.json"
    receipt.write_text(json.dumps(manifest,indent=2,sort_keys=True)+"\n")
    receipt.chmod(0o400)
    return out, hashlib.sha256(receipt.read_bytes()).hexdigest()


if __name__=="__main__":
    os.umask(0o077)
    path,digest=snapshot()
    print(json.dumps({"snapshot":str(path),"manifest_sha256":digest}))
