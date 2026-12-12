#!/bin/sh
# The Helm chart renders, and its fail-closed guards hold (CI job `chart`; run locally with helm 4).
# Usage: scripts/check-chart.sh [image repository]
set -eu
chart="$(dirname "$0")/../infra/helm/sqa-paper-tool"
repo="${1:-ghcr.io/example/sqa-paper-tool}"
out="$(mktemp)"
trap 'rm -f "$out"' EXIT
ok="--set image.repository=$repo --set secret.secretPepper=ci --set secret.postgresPassword=ci --set ingress.host=papers.example.invalid --set oidc.issuer=https://keycloak.example.invalid/realms/sqa --set secret.oidcClientSecret=ci"
ip="--set ingress.tls.enabled=false --set ingress.host= --set config.publicBaseUrl=http://192.0.2.10 --set oidc.issuer=http://192.0.2.11/realms/sqa"

helm lint --strict "$chart" $ok
helm template papers "$chart" $ok > /dev/null
helm template papers "$chart" $ok --set worker.mode=deployment --set persistence.accessMode=ReadWriteMany > /dev/null
helm template papers "$chart" $ok --set postgres.enabled=false --set secret.databaseUrl=postgresql://u:p@db/papers > /dev/null
helm template papers "$chart" $ok $ip --set allowInsecureHttp=true > /dev/null
# Served under a path prefix: the public URL, the redirect URI and the Ingress carry it.
helm template papers "$chart" $ok $ip --set allowInsecureHttp=true --set basePath=/paper > "$out"
grep -q 'PUBLIC_BASE_URL: "http://192.0.2.10/paper"' "$out"
grep -q 'OIDC_REDIRECT_URI: "http://192.0.2.10/paper/api/auth/oidc/callback"' "$out"
grep -q 'path: /paper$' "$out"
grep -q 'COMPILER_URL: "http://papers-sqa-paper-tool-compiler:8060"' "$out"
# Without the compile service the backend is told so (no URL to a Service that does not exist).
helm template papers "$chart" $ok --set compiler.enabled=false > "$out"
grep -q 'COMPILER_URL: ""' "$out"
if grep -q 'name: papers-sqa-paper-tool-compiler$' "$out"; then
  echo "renders compiler objects with compiler.enabled=false" >&2; exit 1
fi

# Fail closed (`if`, not `! cmd`: set -e ignores a negated command).
refuses() {  # refuses <what> <helm args…>
  what="$1"; shift
  if helm template papers "$chart" "$@" > /dev/null 2>&1; then
    echo "renders $what" >&2; exit 1
  fi
}
refuses "without secret.secretPepper" --set image.repository=x --set secret.postgresPassword=ci --set ingress.host=h
refuses "a separate worker on a ReadWriteOnce volume" $ok --set worker.mode=deployment
refuses "without oidc.issuer" $ok --set oidc.issuer=
refuses "plain-HTTP URLs without allowInsecureHttp" $ok $ip
refuses "a basePath with a trailing slash" $ok --set basePath=/paper/
refuses "a path in config.publicBaseUrl (it belongs in basePath)" $ok --set config.publicBaseUrl=https://h.example/paper
echo "chart renders; fail-closed guards hold"
