#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
app="build/draw.voice Speech.app"
mkdir -p "$app/Contents/MacOS" build/modules
cp native/Info.plist "$app/Contents/Info.plist"
swiftc -swift-version 5 -O -module-cache-path build/modules \
  -Xlinker -sectcreate -Xlinker __TEXT -Xlinker __info_plist -Xlinker "$app/Contents/Info.plist" \
  native/VAD.swift native/main.swift -o "$app/Contents/MacOS/DrawVoiceSpeech"
/usr/bin/codesign --sign - --force "$app"
