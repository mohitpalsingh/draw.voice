#!/usr/bin/env bash
# Explicit OFFLINE provisioning of the one pinned worker. Never touch another app's cache.
set -euo pipefail
umask 077
usage() { printf '%s\n' 'Usage: scripts/setup-npu.sh --wheelhouse ABSOLUTE_DIR --model-file ABSOLUTE_FILE' \
  'Or: scripts/setup-npu.sh --import-installed ABSOLUTE_VENV --model-file ABSOLUTE_FILE' \
  'Installs into a new draw.voice-owned runtime. No downloads, automatic migration, or overwrite.' \
  'Supply all nine hash-locked wheels and the licensed model (3,199,664,784 bytes).'; }
if [[ "$#" == 1 && "$1" == "--help" ]]; then usage; exit 0; fi
if [[ "$#" != 4 || ( "$1" != "--wheelhouse" && "$1" != "--import-installed" ) || "$3" != "--model-file" ]]; then usage >&2; exit 2; fi
kind="$1"; wheels="$2"; source_model="$4"
[[ "$wheels" == /* && -d "$wheels" && "$source_model" == /* && -f "$source_model" ]] || { usage >&2; exit 2; }
cd "$(dirname "$0")/.."
[[ "$(uname -sm)" == "Darwin arm64" && "$(sw_vers -productVersion | cut -d. -f1)" -ge 27 ]] || { echo "Apple silicon and macOS 27+ required" >&2; exit 1; }
uv_exe="$(command -v uv)"
python_exe="$PWD/.venv/bin/python"
[[ -x "$python_exe" ]] || { echo "Provision the CPython 3.13 renderer environment first." >&2; exit 1; }
"$python_exe" -I -B -c 'import sys;sys.exit(0 if sys.version_info[:2]==(3,13) else "CPython 3.13 required")'
# Verify the wheelhouse and source model BEFORE creating an installation. Do not
# let arbitrary wheelhouse files, links or extras enter dependency resolution.
if [[ "$kind" == "--import-installed" ]]; then
  source_site="$wheels/lib/python3.13/site-packages"
  "$python_exe" -I -B scripts/setup_worker_copy.py "$source_site"
fi
"$python_exe" -I -B - "$kind" "$wheels" "$source_model" <<'CHECK'
from hashlib import file_digest
from pathlib import Path
from stat import S_ISREG
import sys
kind = sys.argv[1]
wheels, model = map(Path, sys.argv[2:])
if not S_ISREG(model.lstat().st_mode) or model.stat().st_size != 3199664784:
    raise SystemExit("Expected the exact 3,199,664,784-byte local model file.")
if kind == "--import-installed":
    sys.exit(0)
pins = {}
for line in Path("requirements-worker-macos-arm64.lock").read_text().splitlines():
    if line and not line.startswith("#"):
        pin, digest = line.split(" --hash=sha256:")
        name, version = pin.split("==")
        pins[(name.replace("-", "_"), version)] = digest
seen = set()
for file in wheels.iterdir():
    parts = file.name.split("-")
    key = tuple(parts[:2])
    if file.suffix != ".whl" or not S_ISREG(file.lstat().st_mode) or key not in pins or key in seen:
        raise SystemExit("Wheelhouse must contain only the nine pinned, regular wheel files.")
    with file.open("rb") as stream:
        if file_digest(stream, "sha256").hexdigest() != pins[key]:
            raise SystemExit("Wheel fingerprint mismatch: " + file.name)
    seen.add(key)
if seen != set(pins):
    raise SystemExit("Missing pinned wheels: " + ", ".join(sorted(name for name, _ in pins.keys()-seen)))
CHECK
# Resolve every destination component before creating anything; never mutate an
# existing runtime, follow a redirected directory, or reuse another user's cache.
root="$("$python_exe" -I -B - <<'ROOT'
import os, stat
from pathlib import Path
p=Path.home().resolve(strict=True)
for name in ("Library", "Application Support", "draw.voice"):
    child=p/name
    try: child.mkdir(mode=0o700)
    except FileExistsError: pass
    st=child.lstat()
    if not stat.S_ISDIR(st.st_mode) or st.st_uid!=os.getuid() or st.st_mode & 0o022:
        raise SystemExit("Unsafe or foreign installation parent: "+str(child))
    p=child
root=p/"runtime-v1"
try: root.mkdir(mode=0o700)
except FileExistsError: raise SystemExit("Existing runtime left untouched. See rollback instructions.")
print(root)
ROOT
)"
trap 'echo "Incomplete runtime preserved without READY: $root. See rollback instructions." >&2' ERR
mkdir "$root/models" "$root/npu-cache" "$root/install-tmp"
model="$root/models/gemma-4-E2B-it_coreai_4k_32k.litertlm"
cp "$source_model" "$model"
chmod 600 "$model"
printf '%s  %s\n' 219d577d9d0b4c41a73af8adeb9a1762ddab1326183daaf543f8c39bc71a3772 "$model" | shasum -a 256 -c -
# Isolate uv configuration/cache/temp paths; no indexes, builds, downloads, or
# links to external caches. No old .venv gets modified.
env -i HOME="$HOME" PATH="$PATH" TMPDIR="$root/install-tmp" UV_CACHE_DIR="$root/install-tmp/uv" \
  "$uv_exe" --no-config --offline --no-python-downloads venv --python "$python_exe" "$root/litert-venv"
if [[ "$kind" == "--import-installed" ]]; then
  "$python_exe" -I -B scripts/setup_worker_copy.py "$source_site" "$root/litert-venv/lib/python3.13/site-packages"
else
  env -i HOME="$HOME" PATH="$PATH" TMPDIR="$root/install-tmp" UV_CACHE_DIR="$root/install-tmp/uv" \
  "$uv_exe" --no-config --offline --no-python-downloads pip sync --python "$root/litert-venv/bin/python" \
  --no-index --find-links "$wheels" --only-binary :all: --link-mode copy --require-hashes requirements-worker-macos-arm64.lock
fi
env -i HOME="$HOME" PATH="$PATH" TMPDIR="$root/install-tmp" UV_CACHE_DIR="$root/install-tmp/uv" \
  "$uv_exe" --no-config --offline --no-python-downloads pip check --python "$root/litert-venv/bin/python"
printf 'draw.voice offline runtime v1\n' > "$root/READY.tmp"
mv "$root/READY.tmp" "$root/READY"
trap - ERR
printf 'Installed. Start muted with: .venv/bin/python -m drawvoice.app\n'
