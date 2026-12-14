#!/bin/sh
# Fetches the draw.io web app (jgraph/drawio, Apache-2.0) that the editor embeds for `.drawio`
# project files, and lays it out in <target dir> the way we serve it at /drawio/
# (docs/develop/drawio.md):
#
#   infra/drawio/fetch.sh frontend/public/drawio     development (Vite serves public/)
#   infra/drawio/fetch.sh /drawio                    the frontend image's drawio stage
#
# The release's draw.war is pinned by version and SHA-256. Only the static web app is kept: the
# Java servlet parts (WEB-INF), the cloud-storage and Atlassian/Teams integrations, the viewer
# bundles, unminified sources, source maps, draw.io's own service worker and every UI language
# but English and German are dropped (about 148 MB unpacked down to about 72 MB). Our PreConfig.js
# and PostConfig.js replace draw.io's (they lock the editor down: no external services, no
# plugins, no service worker), and index.html gets a Content-Security-Policy that lets the
# page talk to its own origin only, so nothing in a diagram can leave the house even if a
# setting were missed.
#
# Needs curl or wget, unzip and sha256sum (busybox has all of them). DRAWIO_URL may name a mirror
# of the same draw.war, DRAWIO_WAR a local copy of it (air-gapped builds); the checksum applies
# either way. Re-running with the same version leaves an
# existing copy alone.
set -eu

VERSION=32.8.8
SHA256=cc6328e611ed6c5ccb9d8573ddbe07c5c3f0b4f6a37dde02eb01ff81e121ef98
URL="${DRAWIO_URL:-https://github.com/jgraph/drawio/releases/download/v${VERSION}/draw.war}"

target="${1:?usage: fetch.sh <target dir>}"
here="$(cd "$(dirname "$0")" && pwd)"

if [ -f "$target/SQA-DRAWIO-VERSION" ] && [ "$(cat "$target/SQA-DRAWIO-VERSION")" = "$VERSION" ]; then
    echo "draw.io $VERSION already in $target"
    exit 0
fi

work="$(mktemp -d)"
trap 'rm -rf "$work"' EXIT INT TERM

if [ -n "${DRAWIO_WAR:-}" ]; then
    cp "$DRAWIO_WAR" "$work/draw.war"
elif command -v curl >/dev/null 2>&1; then
    echo "fetching draw.io $VERSION ..."
    curl -fsSL -o "$work/draw.war" "$URL"
else
    echo "fetching draw.io $VERSION ..."
    wget -q -O "$work/draw.war" "$URL"
fi
echo "$SHA256  $work/draw.war" | sha256sum -c - >/dev/null || {
    echo "fetch.sh: draw.war does not match the pinned SHA-256" >&2
    exit 1
}

mkdir "$work/app"
unzip -q "$work/draw.war" -d "$work/app"
cd "$work/app"
rm -rf WEB-INF META-INF connect js/diagramly js/grapheditor js/integrate.min.js js/viewer.min.js \
    js/viewer-static.min.js js/onedrive js/simplepeer onedrive3.html teams.html open.html clear.html \
    export3.html monday-app-association.json service-worker.js service-worker.js.map workbox-*
find . -name '*.map' -exec rm -f {} +
for f in resources/dia_*.txt; do
    [ "$f" = resources/dia_de.txt ] || rm -f "$f"
done
cp "$here/PreConfig.js" "$here/PostConfig.js" js/
# A meta CSP (works the same under Vite and nginx): scripts and styles inline as draw.io needs
# them, every fetch, image, font and frame from this origin (or data:/blob:) only.
csp="default-src 'self'; script-src 'self' 'unsafe-inline' 'unsafe-eval'; style-src 'self' 'unsafe-inline'; img-src 'self' data: blob:; font-src 'self' data:; connect-src 'self' data: blob:; worker-src 'self' blob:; frame-src 'self' data: blob:; media-src 'self' data: blob:; object-src 'none'; base-uri 'self'; form-action 'none'"
sed -i "s|<meta charset=\"utf-8\">|<meta charset=\"utf-8\">\n    <!-- Added by the SQA Paper Tool (SQA-NOTICE.md): this origin only. -->\n    <meta http-equiv=\"Content-Security-Policy\" content=\"$csp\">|" index.html
grep -q 'Content-Security-Policy' index.html || { echo "fetch.sh: could not add the CSP to index.html" >&2; exit 1; }
cp "$here/NOTICE.md" ./SQA-NOTICE.md
cp "$here/LICENSE" ./LICENSE
echo "$VERSION" > SQA-DRAWIO-VERSION

cd - >/dev/null
rm -rf "$target"
mkdir -p "$(dirname "$target")"
mv "$work/app" "$target"
echo "draw.io $VERSION in $target ($(du -sh "$target" | cut -f1))"
