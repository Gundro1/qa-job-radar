#!/usr/bin/env sh
# QA Job Radar - collects QA / testing jobs and opens today's report (macOS / Linux).
cd "$(dirname "$0")" || exit 1
python3 radar.py "$@"
OUT="${RADAR_OUT:-$(pwd)/reports}"
LATEST=$(ls -t "$OUT"/QA_Jobs_*.html 2>/dev/null | head -n 1)
[ -n "$LATEST" ] || exit 0
if command -v open >/dev/null 2>&1; then open "$LATEST"; elif command -v xdg-open >/dev/null 2>&1; then xdg-open "$LATEST"; else echo "Report: $LATEST"; fi
