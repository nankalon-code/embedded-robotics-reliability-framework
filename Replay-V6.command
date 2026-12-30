#!/bin/bash
set -e
cd "$(dirname "$0")"
py=python3
for candidate in .venv/bin/python ../ml/bin/python ../../work/ml/bin/python; do
 if [[ -x "$candidate" ]]; then py="$candidate"; break; fi
done
"$py" -B bench_v6.py v6-boots
if [[ -t 0 ]]; then read -rp "Press Return to close " answer; fi
