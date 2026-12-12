#!/bin/sh
# A release tag vX.Y.Z must name the version of everything it releases (CI, on tags).
# Usage: scripts/check-release-versions.sh vX.Y.Z
set -eu
root="$(dirname "$0")/.."
tag="$1"
want="${tag#v}"
chart_version=$(sed -n 's/^version: *//p' "$root/infra/helm/sqa-paper-tool/Chart.yaml")
app_version=$(sed -n 's/^appVersion: *"\{0,1\}\([^"]*\)"\{0,1\}/\1/p' "$root/infra/helm/sqa-paper-tool/Chart.yaml")
py_version=$(sed -n 's/^version = "\(.*\)"/\1/p' "$root/backend/pyproject.toml")
py_module=$(sed -n 's/^__version__ = "\(.*\)"/\1/p' "$root/backend/src/sqa_papers/__init__.py")
compiler=$(sed -n 's/^__version__ = "\(.*\)"/\1/p' "$root/compiler/sqa_compiler/__init__.py")
js_version=$(sed -n 's/^  "version": "\(.*\)",/\1/p' "$root/frontend/package.json")
echo "tag $tag: chart $chart_version, app $app_version, backend $py_version/$py_module, compiler $compiler, frontend $js_version"
for v in "$chart_version" "$app_version" "$py_version" "$py_module" "$compiler" "$js_version"; do
  [ "$v" = "$want" ] || { echo "versions do not match the tag" >&2; exit 1; }
done
