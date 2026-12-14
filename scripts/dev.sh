#!/usr/bin/env bash
# Local development: Postgres + GROBID + the LaTeX compiler (:8060) in docker
# (infra/docker-compose.dev.yaml), then on the host the database migrations, the API (:8050,
# auto-reload), the job worker and Vite (:5173, proxies /api, /mcp and /git). Output is prefixed
# per process; Ctrl+C (or any process exiting) stops all host processes. The docker services keep
# running; scripts/dev-stop.sh stops them too.
#
#   scripts/dev.sh             everything
#   NO_WORKER=1 scripts/dev.sh without the ingest worker (Docling is heavy)
#   NO_DOCKER=1 scripts/dev.sh Postgres/GROBID already running elsewhere (DATABASE_URL/GROBID_URL in .env)
#   NO_COMPILER=1 scripts/dev.sh without the compiler container (its first start builds it on top
#                            of the ~6.5 GB TeX Live image); compiles then end as "error" builds
#   (first run: fetches the draw.io web app into frontend/public/drawio, infra/drawio/fetch.sh)
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"

# uv is often installed to ~/.local/bin, which non-login shells may not have on PATH.
export PATH="$PATH:$HOME/.local/bin:$HOME/.cargo/bin"

command -v uv >/dev/null || { echo "uv not found (https://docs.astral.sh/uv/)" >&2; exit 1; }
command -v npm >/dev/null || { echo "npm not found" >&2; exit 1; }

# Local development is plain HTTP on localhost: the transport policy needs both switches
# (docs/develop/auth.md). Exported here, they win over .env; set them in the shell to differ.
export APP_ENV="${APP_ENV:-development}" ALLOW_INSECURE_HTTP="${ALLOW_INSECURE_HTTP:-true}"

[ -f "$ROOT/.env" ] || echo "[dev] no .env — using defaults (LLM_PROVIDER=mock); see .env.example" >&2

if [ -z "${NO_DOCKER:-}" ]; then
  command -v docker >/dev/null || { echo "docker not found (or set NO_DOCKER=1)" >&2; exit 1; }
  echo "[dev] starting postgres + grobid ..."
  docker compose -f "$ROOT/infra/docker-compose.dev.yaml" up -d --wait postgres
  docker compose -f "$ROOT/infra/docker-compose.dev.yaml" up -d grobid
  if [ -z "${NO_COMPILER:-}" ]; then
    echo "[dev] starting the LaTeX compiler (builds infra/Dockerfile.compiler on first use) ..."
    docker compose -f "$ROOT/infra/docker-compose.dev.yaml" up -d --build compiler
  fi
fi

if [ ! -d "$ROOT/backend/.venv" ]; then
  echo "[dev] installing backend dependencies (incl. Docling) ..."
  (cd "$ROOT/backend" && uv sync --extra ingest)
fi
if [ ! -d "$ROOT/frontend/node_modules" ]; then
  echo "[dev] installing frontend dependencies ..."
  (cd "$ROOT/frontend" && npm install)
fi
# The draw.io web app for `.drawio` files (docs/develop/drawio.md): fetched once into
# frontend/public/drawio (git-ignored), which Vite serves at /drawio/. A failed fetch (offline)
# leaves everything else working; .drawio files then open, but their editor does not load.
"$ROOT/infra/drawio/fetch.sh" "$ROOT/frontend/public/drawio" \
  || echo "[dev] draw.io web app not fetched (offline?); .drawio files will not open in the diagram editor" >&2
# The spell check's Hunspell dictionaries (scripts/spell-dicts.sh): fetched once into the backend's
# first SPELL_DICT_DIRS folder; without them the editor's spell check answers 503.
"$ROOT/scripts/spell-dicts.sh" --if-missing >/dev/null \
  || echo "[dev] spell-check dictionaries not fetched (offline?); the editor's spell check stays off" >&2

echo "[dev] applying migrations ..."
(cd "$ROOT/backend" && uv run sqa-papers migrate)

if [ -t 1 ]; then
  C_BACK=$'\033[36m'; C_WORK=$'\033[33m'; C_FRONT=$'\033[35m'; C_OFF=$'\033[0m'
else
  C_BACK=""; C_WORK=""; C_FRONT=""; C_OFF=""
fi

prefix() { # prefix <label> <color>
  local label="$1" color="$2" line
  while IFS= read -r line || [ -n "$line" ]; do
    printf '%s[%s]%s %s\n' "$color" "$label" "$C_OFF" "$line"
  done
}

PIDS=()
PIDFILE="$ROOT/.dev.pids"
: > "$PIDFILE"

run() { # run <label> <color> <dir> <cmd...>
  local label="$1" color="$2" dir="$3"; shift 3
  # setsid: own process group, so the whole tree (uv -> uvicorn reloader, npm -> vite) can be killed.
  (cd "$dir" && exec setsid "$@") > >(prefix "$label" "$color") 2>&1 &
  PIDS+=("$!")
  echo "$!" >> "$PIDFILE"
}

cleanup() {
  trap - INT TERM EXIT
  echo "[dev] stopping ..."
  for pid in "${PIDS[@]}"; do
    kill -TERM -- "-$pid" 2>/dev/null || kill -TERM "$pid" 2>/dev/null || true
  done
  sleep 1
  for pid in "${PIDS[@]}"; do
    kill -KILL -- "-$pid" 2>/dev/null || true
  done
  rm -f "$PIDFILE"
  wait 2>/dev/null || true
}
trap cleanup INT TERM EXIT

run backend  "$C_BACK"  "$ROOT/backend"  uv run sqa-papers serve --reload
if [ -z "${NO_WORKER:-}" ]; then
  run worker "$C_WORK" "$ROOT/backend" uv run sqa-papers worker
fi
run frontend "$C_FRONT" "$ROOT/frontend" npm run dev

echo "[dev] API http://127.0.0.1:8050  UI http://localhost:5173  (first admin: uv run sqa-papers create-admin)"
echo "[dev] Ctrl+C to stop"

# Exit as soon as one of them dies (the trap then stops the others).
wait -n "${PIDS[@]}" || true
