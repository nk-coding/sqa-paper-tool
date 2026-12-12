#!/usr/bin/env bash
# Start backend + worker for the e2e suite against a fresh Postgres database.
#
#   e2e/start-backend.sh <port>
#
# Needs the dev dependencies running: `docker compose -f infra/docker-compose.dev.yaml up -d`
# (Postgres + GROBID + compiler). Creates database `e2e_<port>` (dropped and recreated at start, dropped
# again on normal exit; Playwright may SIGKILL us, hence the drop at start), a fresh data dir,
# the mock LLM and the admin account e2e / e2e-pass.
#
# Database admin access: by default through `docker compose exec postgres psql`; set
# E2E_PG_ADMIN_URL (e.g. postgresql://papers:papers@127.0.0.1:5432/postgres) to use a local psql.
set -euo pipefail

PORT="${1:?usage: start-backend.sh <port>}"
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROOT="$HERE/.."
DB="e2e_${PORT}"
DATA="${TMPDIR:-/tmp}/sqa-papers-e2e/data-${PORT}"
PG_HOST_URL="${E2E_PG_URL_BASE:-postgresql://papers:papers@127.0.0.1:${DEV_PG_PORT:-5432}}"

psql_admin() {
    if [ -n "${E2E_PG_ADMIN_URL:-}" ]; then
        psql "$E2E_PG_ADMIN_URL" -v ON_ERROR_STOP=1 -q -c "$1"
    else
        docker compose -f "$ROOT/infra/docker-compose.dev.yaml" exec -T postgres \
            psql -U papers -d postgres -v ON_ERROR_STOP=1 -q -c "$1"
    fi
}

psql_admin "DROP DATABASE IF EXISTS $DB WITH (FORCE)"
psql_admin "CREATE DATABASE $DB"
rm -rf "$DATA"
mkdir -p "$DATA"

UV="$(command -v uv || true)"
[ -n "$UV" ] || UV="$HOME/.local/bin/uv"

export DATABASE_URL="$PG_HOST_URL/$DB"
export DATA_DIR="$DATA"
export HOST=127.0.0.1
export PORT="$PORT"
export PUBLIC_BASE_URL="http://127.0.0.1:${E2E_WEB_PORT:-5201}"
export LLM_PROVIDER=mock
export LLM_MOCK_DELAY="${LLM_MOCK_DELAY:-0.005}"
export LLM_VISION_MODEL="" EMBED_MODEL="" RERANK_MODEL=""
export METADATA_LOOKUPS=false
export GROBID_URL="${GROBID_URL:-http://127.0.0.1:${DEV_GROBID_PORT:-8070}}"
# LaTeX compile service of the dev compose (writing projects); git repos live under DATA_DIR/git.
export COMPILER_URL="${E2E_COMPILER_URL:-http://127.0.0.1:${DEV_COMPILER_PORT:-8060}}"
export ADMIN_USERNAME=e2e
export ADMIN_PASSWORD=e2e-pass
export SECRET_PEPPER=e2e-pepper-not-secret
export COOKIE_SECURE=false
# Plain HTTP on 127.0.0.1 needs the explicit test-mode switch (docs/develop/auth.md); local accounts.
export APP_ENV=test ALLOW_INSECURE_HTTP=true AUTH_MODE=local

cd "$ROOT/backend"
"$UV" run sqa-papers migrate
"$UV" run sqa-papers worker &
worker=$!
"$UV" run sqa-papers serve --no-migrate --host 127.0.0.1 --port "$PORT" &
server=$!

cleanup() {
    kill -TERM "$server" "$worker" 2>/dev/null || true
    wait "$server" "$worker" 2>/dev/null || true
    psql_admin "DROP DATABASE IF EXISTS $DB WITH (FORCE)" || true
    rm -rf "$DATA"
}
trap cleanup EXIT INT TERM
wait "$server"
