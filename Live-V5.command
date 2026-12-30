#!/bin/bash
set -e
cd "$(dirname "$0")"
py=python3
for candidate in .venv/bin/python ../ml/bin/python ../../work/ml/bin/python; do
 if [[ -x "$candidate" ]]; then py="$candidate"; break; fi
done
mkdir -p live-v5-runs
args=(--live)
if [[ "${1:-}" == --replay ]]; then args=(); fi
caffeinate -i "$py" -B -u live_v5.py "${args[@]}" "$@" 2>live-v5-runs/latest-errors.log || { cat live-v5-runs/latest-errors.log; exit 1; }
if [[ -t 0 ]]; then read -rp "Press Return to close " answer; fi
