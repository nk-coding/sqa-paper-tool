#!/bin/sh
# A release's version is its git tag (docs/develop/deployment.md, "Releases"). The repo says
# 0.0.0-dev; on a vX.Y.Z tag CI writes X.Y.Z, in its own checkout and never committed, into the
# places a release reports it: the chart's version and appVersion and the backend's and compiler's
# __version__ (/api/health, the compiler's Server header). Package metadata (pyproject.toml,
# package.json) stays 0.0.0 so the images' dependency layers stay cached from release to release.
# Fails unless the tag is vX.Y.Z and every place took it.
# Usage: scripts/stamp-version.sh vX.Y.Z      (ROOT=<dir> stamps another tree, for the guard)
set -eu
root="${ROOT:-$(dirname "$0")/..}"
tag="${1:-}"
case "$tag" in *[!v0-9.]*|"") tag_ok=no ;; *) tag_ok=yes ;; esac   # one line, nothing else
[ "$tag_ok" = yes ] && printf '%s\n' "$tag" | grep -Eqx 'v(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)' \
  || { echo "not a release tag (vX.Y.Z): '$tag'" >&2; exit 1; }
v="${tag#v}"
chart="$root/infra/helm/sqa-paper-tool/Chart.yaml"
backend="$root/backend/src/sqa_papers/__init__.py"
compiler="$root/compiler/sqa_compiler/__init__.py"

sed -i "s/^version: .*/version: $v/; s/^appVersion: .*/appVersion: \"$v\"/" "$chart"
sed -i "s/^__version__ = \"[^\"]*\"/__version__ = \"$v\"/" "$backend" "$compiler"

got="$(sed -n 's/^version: //p' "$chart") $(sed -n 's/^appVersion: "\(.*\)"$/\1/p' "$chart")"
got="$got $(sed -n 's/^__version__ = "\([^"]*\)".*/\1/p' "$backend") $(sed -n 's/^__version__ = "\([^"]*\)".*/\1/p' "$compiler")"
[ "$got" = "$v $v $v $v" ] || { echo "a version did not take (chart, app, backend, compiler): $got" >&2; exit 1; }
echo "stamped $v: chart version and appVersion, backend and compiler __version__"
