#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")/.."
mkdir -p dist
rm -f dist/vj_beat_grid.zip
cp LICENSE vj_beat_grid/LICENSE
zip -r dist/vj_beat_grid.zip vj_beat_grid -x '*__pycache__*' -x '*.pyc'
rm -f vj_beat_grid/LICENSE
echo "built dist/vj_beat_grid.zip"
