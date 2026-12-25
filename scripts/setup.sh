#!/usr/bin/env bash
# Explicit install. Requires Apple silicon, macOS 27+, uv and Xcode CLT.
set -euo pipefail
cd "$(dirname "$0")/.."
[[ "$(uname -sm)" == "Darwin arm64" ]] || { echo "Apple silicon required" >&2; exit 1; }
command -v uv >/dev/null
uv venv --python 3.13 .venv
uv pip sync --python .venv/bin/python --require-hashes requirements-renderer-macos-arm64.lock
scripts/build-voice.sh
