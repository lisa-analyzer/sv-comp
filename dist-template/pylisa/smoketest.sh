#!/usr/bin/env bash
# Smoke test of the pylisa archive: `pylisa check`. Set PYLISA to test another command, e.g.
# PYLISA="python3 main.py pylisa".
set -euo pipefail

SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" &>/dev/null && pwd)"
TEST="$SCRIPT_DIR/test"

PYLISA="${PYLISA:-$SCRIPT_DIR/pylisa}"

version="$($PYLISA version)"
echo "version: $version"
[ -n "$version" ]

# the z3 executable used to verify the warnings, shipped with the archive
if [ "$PYLISA" = "$SCRIPT_DIR/pylisa" ]; then
  "$SCRIPT_DIR/z3/z3" --version
fi

verdict="$($PYLISA check --property "$TEST/assertion-safety.prp" "$TEST/01/main.py" | tail -n 1)"
echo "check assertion-safety.prp 01/main.py: $verdict"
if [ "$verdict" != TRUE ]; then
  echo "error: expected TRUE"
  exit 1
fi
