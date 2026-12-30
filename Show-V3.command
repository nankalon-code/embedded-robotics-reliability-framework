#!/bin/bash
set -eo pipefail
cd "$(dirname "$0")"
py=.venv/bin/python
if [[ ! -x "$py" ]]; then py=python3; fi
echo 'Three rounds • Can you predict the next missed deadline?'
echo 'Choose 1 for the connected V3 ESP32-S3 or 2 for the saved hardware replay.'
read -r choice
case "$choice" in
  1) "$py" -B -u live_v3.py --live --demo ;;
  2) dir=session; "$py" -B -u live_v3.py --replay "$dir" --demo ;;
  *) echo 'No test started.'; exit 1 ;;
esac
printf '\nPress Return to exit. '
read -r answer
