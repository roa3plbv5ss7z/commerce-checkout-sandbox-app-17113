#!/bin/sh
# Apply the reference solution to the candidate workspace.
# Run from the repository root: sh solution/solve.sh
set -eu
cd "$(dirname "$0")/.."
git apply solution/reference.patch
echo "reference solution applied to workspace/checkout/engine.py"
