#!/bin/sh
# Apply a solution to the candidate workspace from a clean starting state.
# Reference: sh solution/solve.sh
# Alternate: ALT=1 sh solution/solve.sh
# The reference wires the engine through the service modules and fixes the
# seeded module defects. The alternate keeps typed records, exact fraction
# money splitting and decimal tax inside the engine. Both apply in one pass
# with the standard library patch applier, no external tooling needed.
set -eu
cd "$(dirname "$0")/.."
if [ "${ALT:-0}" = "1" ]; then
  python3 solution/apply_patch.py solution/alt_impl.patch
  echo "alternate solution applied to workspace/checkout"
else
  python3 solution/apply_patch.py solution/reference.patch
  echo "reference solution applied to workspace/checkout"
fi
