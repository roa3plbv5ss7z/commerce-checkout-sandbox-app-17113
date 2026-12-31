#!/bin/sh
set -eu
export PYTHONDONTWRITEBYTECODE=1
cd "$(dirname "$0")/../.."
python_bin="${PYTHON:-python3}"
if ! "$python_bin" -B -c "import pg8000.dbapi, redis" > /dev/null 2>&1; then
  if [ -x ".venv/bin/python" ]; then
    python_bin=".venv/bin/python"
  elif [ -x "venv/bin/python" ]; then
    python_bin="venv/bin/python"
  else
    echo "pg8000 and redis are required; install requirements.lock first" >&2
    exit 1
  fi
fi
tmp_dir="$(mktemp -d)"
trap 'rm -rf "$tmp_dir"' EXIT
if "$python_bin" -B checks/milestone_replay.py --milestone m4 --out-dir "$tmp_dir" > "$tmp_dir/replay.out" 2>&1; then
  cat "$tmp_dir/replay.out"
else
  cat "$tmp_dir/replay.out"
  exit 1
fi
if "$python_bin" -B checks/spdx_scan.py --out-dir "$tmp_dir" > "$tmp_dir/spdx.out" 2>&1; then
  cat "$tmp_dir/spdx.out"
else
  cat "$tmp_dir/spdx.out"
  exit 1
fi
echo "checkpoint m4 verify_ok=true"
