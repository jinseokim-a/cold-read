#!/usr/bin/env bash
# Re-run the PyCharm headless inspection from a clean copy of the sources.
set -eu
REPO="$(cd "$(dirname "$0")/../.." && pwd)"
PYCHARM="${PYCHARM_HOME:?set PYCHARM_HOME to the extracted PyCharm directory}"
WORK="$(mktemp -d)"
cp -r "$REPO/pipeline" "$REPO/scripts" "$REPO/.idea" "$WORK/"
rm -rf "$WORK/pipeline/coldread.egg-info"
find "$WORK" -name __pycache__ -type d -exec rm -rf {} + 2>/dev/null || true
cd "$WORK"
"$PYCHARM/bin/inspect.sh" "$WORK" "$WORK/.idea/inspectionProfiles/cold_read.xml" "$WORK/out" -v2
echo "reports in $WORK/out"
