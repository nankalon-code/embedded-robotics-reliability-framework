#!/bin/bash
set -e
cd "$(dirname "$0")"
exec ./Live-V4.command --replay v4-session --demo "$@"
