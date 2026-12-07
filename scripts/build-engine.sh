#!/usr/bin/env bash
# Build the engine sidecar with PyInstaller and smoke-test the result.
#
# Output: engine/dist/dq-engine/ (onedir). The desktop release build copies this
# folder into the app bundle via desktop/src-tauri/tauri.bundle.conf.json.
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT/engine"

uv sync --package dq-engine --group bundle --frozen 2>/dev/null || uv sync --package dq-engine --group bundle
uv run --package dq-engine --group bundle pyinstaller engine.spec --noconfirm --clean --log-level WARN

BIN="dist/dq-engine/dq-engine"
[[ -f "$BIN.exe" ]] && BIN="$BIN.exe"

echo "--- self-check on bundled binary ---"
"$BIN" --self-check
du -sh dist/dq-engine | awk '{print "bundle size: " $1}'
