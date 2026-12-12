#!/usr/bin/env bash
# Stops what scripts/dev.sh started: leftover host processes (if dev.sh was killed hard) and the
# Postgres/GROBID/compiler containers. Data volumes are kept; add `--volumes` to wipe the dev database.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
PIDFILE="$ROOT/.dev.pids"

if [ -f "$PIDFILE" ]; then
  while read -r pid; do
    [ -n "$pid" ] || continue
    kill -TERM -- "-$pid" 2>/dev/null || kill -TERM "$pid" 2>/dev/null || true
  done < "$PIDFILE"
  rm -f "$PIDFILE"
fi

if command -v docker >/dev/null; then
  if [ "${1:-}" = "--volumes" ]; then
    docker compose -f "$ROOT/infra/docker-compose.dev.yaml" down --volumes
  else
    docker compose -f "$ROOT/infra/docker-compose.dev.yaml" down
  fi
fi
echo "[dev] stopped"
