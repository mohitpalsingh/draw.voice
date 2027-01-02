#!/usr/bin/env bash
# Explicit first install. Never sync an existing .venv or replace an existing build.
set -euo pipefail
umask 077
usage() { echo 'Usage: scripts/setup.sh --online | --wheelhouse ABSOLUTE_RENDERER_WHEEL_DIR'; }
if [[ "$#" == 1 && "$1" == "--help" ]]; then usage; exit 0; fi
if [[ "$#" == 1 && "$1" == "--online" ]]; then
  uv_global=(); source_args=()
elif [[ "$#" == 2 && "$1" == "--wheelhouse" && "$2" == /* && -d "$2" ]]; then
  uv_global=(--offline); source_args=(--no-index --find-links "$2")
else
  usage >&2; exit 2
fi
cd "$(dirname "$0")/.."
[[ "$(uname -sm)" == "Darwin arm64" && "$(sw_vers -productVersion | cut -d. -f1)" -ge 27 ]] || { echo 'Apple silicon and macOS 27+ required.' >&2; exit 1; }
uv_exe="$(command -v uv)"
python_exe="$(command -v python3.13)"
[[ -n "$python_exe" && -x "$python_exe" ]] || { echo 'Install CPython 3.13 first.' >&2; exit 1; }
for dst in .venv build; do
  if [[ -e "$dst" || -L "$dst" ]]; then
    echo "Existing $dst left untouched; use a new checkout or refer to docs/M6-PROVENANCE.md." >&2; exit 1
  fi
done
mkdir build
mkdir .venv
mkdir build/install-tmp
uv_local() {
  # macOS ships bash 3.2: empty arrays under set -u require the guarded expansion.
  env -i HOME="$HOME" PATH="$PATH" TMPDIR="$PWD/build/install-tmp" UV_CACHE_DIR="$PWD/build/install-tmp/uv" \
    "$uv_exe" --no-config --no-python-downloads ${uv_global[@]+"${uv_global[@]}"} "$@"
}
uv_local venv --python "$python_exe" .venv
uv_local pip sync --python .venv/bin/python ${source_args[@]+"${source_args[@]}"} \
  --only-binary :all: --require-hashes --link-mode copy requirements-renderer-macos-arm64.lock
uv_local pip check --python .venv/bin/python
scripts/build-voice.sh
printf 'Renderer installed. See docs/M6-PROVENANCE.md for separate offline model provisioning.\n'
