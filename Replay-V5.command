#!/bin/bash
set -e
cd "$(dirname "$0")"
exec ./Live-V5.command --replay v5-session "$@"
