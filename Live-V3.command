#!/bin/bash
set -eo pipefail
cd "$(dirname "$0")"
py=.venv/bin/python
if [[ ! -x "$py" ]]; then py=python3; fi
mkdir -p live-runs
caffeinate -i "$py" -B -u live_v3.py --live "$@" 2>live-runs/latest-errors.log || { cat live-runs/latest-errors.log; exit 1; }
if [[ -t 0 ]]; then
    printf '\nRecording finished. Press Return to exit. '
    read -r answer
fi
