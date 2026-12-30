#!/bin/bash
set -eo pipefail
cd "$(dirname "$0")"
mkdir -p v3
py=.venv/bin/python
if [[ ! -x "$py" ]]; then py=python3; fi
"$py" -B -u train_v3.py 2>&1 | tee v3/training.log
if [[ -t 0 ]]; then
    printf '\nTraining finished. Press Return to exit. '
    read -r answer
fi
