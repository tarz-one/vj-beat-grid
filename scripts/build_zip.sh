#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")/.."
mkdir -p dist
rm -f dist/vj_beat_grid.zip
zip -r dist/vj_beat_grid.zip vj_beat_grid -x '*__pycache__*' -x '*.pyc'
echo "built dist/vj_beat_grid.zip"
