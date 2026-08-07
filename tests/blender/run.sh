#!/bin/bash
# Run the bpy integration suite against a real Blender, isolated from the
# user's real add-on directory. Usage: tests/blender/run.sh [/path/to/blender]
set -euo pipefail
cd "$(dirname "$0")/../.."
REPO="$PWD"

BLENDER="${1:-${BLENDER:-}}"
if [ -z "$BLENDER" ]; then
  for candidate in \
    "/Applications/Blender5.1.app/Contents/MacOS/Blender" \
    "/Applications/Blender 5.2.app/Contents/MacOS/Blender" \
    "/Applications/Blender 3.6.app/Contents/MacOS/Blender" \
    "$(command -v blender || true)"; do
    [ -x "$candidate" ] && BLENDER="$candidate" && break
  done
fi
[ -x "$BLENDER" ] || { echo "no blender found; pass a path or set \$BLENDER"; exit 2; }

SCRATCH="$(mktemp -d)"
trap 'rm -rf "$SCRATCH"' EXIT
mkdir -p "$SCRATCH/scripts/addons"
cp -R "$REPO/vj_beat_grid" "$SCRATCH/scripts/addons/"

echo "blender: $BLENDER"
BLENDER_USER_SCRIPTS="$SCRATCH/scripts" "$BLENDER" \
  --background --factory-startup \
  --python-expr "import bpy; bpy.ops.preferences.addon_enable(module='vj_beat_grid')" \
  --python "$REPO/tests/blender/test_integration.py" \
  2>&1 | grep -E "PASS:|FAIL:|checks passed|FAILED:|Error|Traceback" || true

# blender swallows the python exit code behind the pipe; re-run for status
BLENDER_USER_SCRIPTS="$SCRATCH/scripts" "$BLENDER" \
  --background --factory-startup \
  --python-expr "import bpy; bpy.ops.preferences.addon_enable(module='vj_beat_grid')" \
  --python "$REPO/tests/blender/test_integration.py" >/dev/null 2>&1
