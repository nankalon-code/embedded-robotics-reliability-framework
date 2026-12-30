#!/bin/bash
set -e
cd "$(dirname "$0")"
printf '%s\n' 'ESP32-S3 | Select a virtual command test' \
 '0   Healthy traffic' '1   Duplicate command' '2   Out of order' \
 '3   Future timestamp' '4   Stale command' '5   Heartbeat loss and recovery' \
 '6   Controller stall and recovery' '7   CPU contention' \
 '8   Heartbeat loss without re-arm' '9   Complete test suite'
read -rp 'Enter 0-9 and press Return > ' choice
case "$choice" in
 [0-7]) exec ./Live-V5.command --profile "$choice" ;;
 8) exec ./Live-V5.command --profile 5 --hold ;;
 9) exec ./Live-V5.command ;;
 *) echo 'Invalid selection. No command sent.'; exit 1 ;;
esac
