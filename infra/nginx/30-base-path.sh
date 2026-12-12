#!/bin/sh
# Serves the app under BASE_PATH (e.g. /paper; empty = the root): writes the locations that map
# every request under the prefix onto the root locations of the server block (one internal
# rewrite, so /paper/api/… is proxied as /api/… and /paper/assets/… is served from /assets/).
# Runs after 20-envsubst-on-templates.sh; default.conf.template includes the file it writes.
# A malformed BASE_PATH stops the container (the image's entrypoint runs with set -e).
set -eu
out=/etc/nginx/conf.d/base-path.locations
base="${BASE_PATH:-}"
if [ -z "$base" ]; then
    : > "$out"
    exit 0
fi
if ! printf '%s' "$base" | grep -Eq '^(/[A-Za-z0-9._~-]+)+$'; then
    echo "30-base-path.sh: BASE_PATH must look like /paper or /apps/paper (no trailing slash), not '$base'" >&2
    exit 1
fi
cat > "$out" <<CONF
location = $base { return 308 $base/; }
location ^~ $base/ { rewrite ^$base(/.*)\$ \$1 last; }
CONF
echo "30-base-path.sh: serving under $base/"
