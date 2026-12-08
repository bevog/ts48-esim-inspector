#!/usr/bin/env bash
# Compatibility wrapper — same as ./start.sh (one-app browser GUI)
exec "$(dirname "$0")/start.sh" "$@"
