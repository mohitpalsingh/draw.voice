#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
[[ "$(uname -sm)" == "Darwin arm64" && "$(sw_vers -productVersion | cut -d. -f1)" -ge 27 ]] || { echo "Apple silicon and macOS 27+ required" >&2; exit 1; }
root="${HOME}/Library/Caches/draw.voice"
name=gemma-4-E2B-it_coreai_4k_32k.litertlm
sha=219d577d9d0b4c41a73af8adeb9a1762ddab1326183daaf543f8c39bc71a3772
rev=c6a1202a829ddd234650c1adaebfa7215c935c8b
mkdir -p "$root/models"
uv venv --python 3.13 "$root/npu-venv"
uv pip install --python "$root/npu-venv/bin/python" litert-lm-api-nightly==0.21.0.dev20261217 ai-edge-litert-sdk-apple-coreai-nightly==2.6.0.dev20261218
model="$root/models/$name"
verify() { printf '%s  %s\n' "$sha" "$1" | shasum -a 256 -c -; }
if [[ ! -f "$model" ]]; then
  curl -fLSs --retry 3 -C - -o "$model.part" "https://huggingface.co/litert-community/gemma-4-E2B-it-litert-lm/resolve/$rev/$name"
  verify "$model.part"
  mv "$model.part" "$model"
else
  verify "$model"
fi
printf 'Local Gemma 4 E2B installed. Normal launch uses it for drawing and starts muted:\n.venv/bin/python -m drawvoice.app\n'
printf 'To select these installed files explicitly:\nDRAWVOICE_MODEL=%q DRAWVOICE_NPU_PYTHON=%q .venv/bin/python -m drawvoice.app\n' "$model" "$root/npu-venv/bin/python"
printf 'The app does not download models at launch. It draws when local Gemma is ready. Only enable voice with consenting speakers.\n'
