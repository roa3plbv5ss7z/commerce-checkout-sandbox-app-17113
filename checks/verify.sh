#!/bin/sh
# Verification entrypoint. Local mode replays the full evidence chain on
# the host; docker mode builds the pinned solve image and runs the offline
# demo inside it, then removes the image for a clean teardown.
set -eu
cd "$(dirname "$0")/.."
mode="${1:-local}"
case "$mode" in
  local)
    python3 verify.py offline
    ;;
  docker)
    docker compose build --no-cache
    docker compose run --rm app
    docker compose down -v --rmi local
    ;;
  *)
    echo "usage: sh checks/verify.sh [local|docker]" >&2
    exit 2
    ;;
esac
