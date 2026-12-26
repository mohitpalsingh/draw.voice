"""Copy the app and D evidence harness into a private, content-addressed local snapshot."""
import hashlib
import json
import os
from pathlib import Path
import tempfile

ROOT=Path(__file__).resolve().parents[1]

def freeze():
    paths=sorted([*(ROOT/"drawvoice").glob("*.py"),ROOT/"scripts/m3_runtime.py",
                  ROOT/"scripts/probe_m3_stack.py",ROOT/"scripts/probe_experiment_d_matrix.py"])
    payloads={p.relative_to(ROOT):p.read_bytes() for p in paths}
    if not all((ROOT/p).read_bytes()==data for p,data in payloads.items()):
        raise RuntimeError("Source changed while copying. Freeze a stable candidate.")
    out=Path(tempfile.mkdtemp(prefix="drawvoice-d-native-"))
    cache=ROOT/".local/npu-cache"
    if not cache.is_dir():raise RuntimeError("No existing local compile cache.")
    (out/".local").mkdir()
    (out/".local/npu-cache").symlink_to(cache.resolve(),target_is_directory=True)
    manifest={}
    for p,data in payloads.items():
        dest=out/p; dest.parent.mkdir(exist_ok=True); dest.write_bytes(data); dest.chmod(0o400)
        manifest[str(p)]=hashlib.sha256(data).hexdigest()
    receipt=out/"FROZEN-SOURCES.json"
    receipt.write_text(json.dumps(manifest,sort_keys=True,indent=2)+"\n")
    receipt.chmod(0o400)
    for name in ("drawvoice","scripts"):(out/name).chmod(0o500)
    return out

if __name__=="__main__":
    os.umask(0o077)
    print(freeze())
