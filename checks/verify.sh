#!/bin/sh
# Verification entrypoint. Local mode replays the offline evidence
# chain on the host with the drivers from requirements.lock installed.
# Docker mode builds the pinned image and runs the live compose
# verify service against PostgreSQL, Redis and the HTTP API, then
# tears the stack down.
set -eu
export PYTHONDONTWRITEBYTECODE=1
cd "$(dirname "$0")/.."
mode="${1:-local}"
case "$mode" in
  local)
    python3 -B verify.py offline
    ;;
  docker)
    docker compose build
    docker compose run --rm verify
    docker compose down -v --rmi local
    ;;
  *)
    echo "usage: sh checks/verify.sh [local|docker]" >&2
    exit 2
    ;;
esac
