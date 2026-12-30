#!/bin/bash
set -eo pipefail
cd "$(dirname "$0")"
cmake -S . -B build
cmake --build build
ctest --test-dir build --output-on-failure
build/replay_v4 session/cycles.csv
if [[ -t 0 ]]; then
    printf '\nOffline only. Press Return to exit. '
    read -r answer
fi
