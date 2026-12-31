#!/bin/sh
# Apply a solution to the candidate workspace from a clean starting state.
# Reference: sh solution/solve.sh
# Alternate: ALT=1 sh solution/solve.sh
# The reference wires the engine through the service modules. The
# alternate keeps typed records, exact fraction money splitting and
# decimal tax inside the engine. Both apply in one pass with the
# standard library patch applier and keep the shared PostgreSQL,
# Redis and HTTP wiring, so live behaviour matches either way.
set -eu
export PYTHONDONTWRITEBYTECODE=1
cd "$(dirname "$0")/.."
if [ "${ALT:-0}" = "1" ]; then
  python3 -B solution/apply_patch.py solution/alt_impl.patch
  echo "alternate solution applied to workspace/checkout"
else
  python3 -B solution/apply_patch.py solution/reference.patch
  echo "reference solution applied to workspace/checkout"
fi
