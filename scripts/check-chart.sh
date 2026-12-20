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

# Sign-in modes (docs/develop/auth.md). `local` needs no Keycloak at all, and the password it signs
# in with is the one thing it cannot render without.
local_only="--set image.repository=$repo --set secret.secretPepper=ci --set secret.postgresPassword=ci --set ingress.tls.enabled=false --set ingress.host= --set config.publicBaseUrl=http://192.0.2.10 --set allowInsecureHttp=true --set auth.mode=local"
helm template papers "$chart" $local_only --set secret.adminPassword=ci > "$out"
grep -q 'AUTH_MODE: "local"' "$out"
grep -q 'OIDC_ISSUER: ""' "$out"
if helm template papers "$chart" $local_only > /dev/null 2>&1; then
  echo "auth.mode=local renders without secret.adminPassword: nobody could sign in" >&2; exit 1
fi
if helm template papers "$chart" $ok --set auth.mode=sso > /dev/null 2>&1; then
  echo "auth.mode=sso renders: the mode is not checked" >&2; exit 1
fi
# `both` keeps every OIDC requirement of `oidc`.
helm template papers "$chart" $ok --set auth.mode=both > "$out"
grep -q 'AUTH_MODE: "both"' "$out"
if helm template papers "$chart" $ok --set auth.mode=both --set oidc.issuer= > /dev/null 2>&1; then
  echo "auth.mode=both renders without oidc.issuer" >&2; exit 1
fi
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

# GROBID's engine pool and pdfalto memory cap reach its grobid.yaml through the start command
# (docs/develop/deployment.md, "GROBID").
helm template papers "$chart" $ok --set grobid.concurrency=2 > "$out"
grep -A1 'name: GROBID_CONCURRENCY$' "$out" | grep -q 'value: "2"'
grep -A1 'name: GROBID_PDFALTO_MEMORY_MB$' "$out" | grep -q 'value: "2048"'
grep -q 'exec ./grobid-service/bin/grobid-service' "$out"

# Compiler sandboxes (docs/develop/deployment.md, ADR 0001).
fail() { echo "$*" >&2; exit 1; }
# obj <kind> <name>: one rendered object of $out, comment lines dropped.
obj() {
  awk -v kind="kind: $1" -v name="  name: $2" '
    /^---/ { if (k && n) printf "%s", buf; buf = ""; k = 0; n = 0; next }
    /^ *#/ { next }
    { buf = buf $0 "\n" }
    $0 == kind { k = 1 }
    $0 == name { n = 1 }
    END { if (k && n) printf "%s", buf }' "$out"
}
# envof <name>: the literal value of that env var in $dep (empty if absent or from valueFrom).
envof() { echo "$dep" | awk -v n="- name: $1" '{ t = $0; sub(/^ +/, "", t) } hit { sub(/^ +value: /, ""); print; exit } t == n { hit = 1 }'; }
# downward <name> <field>: that env var comes from the downward API field.
downward() { echo "$dep" | grep -A3 -- "- name: $1\$" | grep -q "fieldPath: $2\$" || fail "$1 is not the downward $2"; }
# same <what> <rendered>: the rendered text equals stdin exactly.
same() {
  want="$(cat)"
  [ "$2" = "$want" ] || { printf '%s differs.\n--- expected\n%s\n--- rendered\n%s\n' "$1" "$want" "$2" >&2; exit 1; }
}
c=papers-sqa-paper-tool-compiler
compiler="$(printf '              app.kubernetes.io/name: sqa-paper-tool\n              app.kubernetes.io/instance: papers\n              app.kubernetes.io/component: compiler')"
build="$(echo "$compiler" | sed 's/component: compiler$/component: compiler-build/')"

# Default: sandbox k8s. A ServiceAccount with a Role that manages pods and nothing else, in the jobs
# namespace only (ADR 4 "The fence").
jobs=papers-jobs
helm template papers "$chart" $ok > "$out"
dep="$(obj Deployment $c)"
[ "$(envof COMPILER_SANDBOX)" = '"k8s"' ] || fail "the default compiler sandbox is not k8s"
[ -n "$(obj ServiceAccount $c)" ] || fail "no compiler ServiceAccount"
if grep -q '^kind: ClusterRole' "$out"; then fail "renders a ClusterRole"; fi
same "the compiler Role's rules" "$(obj Role $c | sed -n '/^rules:/,$p')" <<'EOF'
rules:
  - apiGroups: [""]
    resources: ["pods"]
    verbs: ["create", "get", "list", "watch", "delete"]
  - apiGroups: [""]
    resources: ["pods/log"]
    verbs: ["get"]
EOF
same "the compiler RoleBinding" "$(obj RoleBinding $c | sed -n '/^roleRef:/,$p')" <<EOF
roleRef:
  apiGroup: rbac.authorization.k8s.io
  kind: Role
  name: $c
subjects:
  - kind: ServiceAccount
    name: $c
    namespace: default
EOF
[ "$(grep -c '^kind: Role$' "$out")" = 1 ] && [ "$(grep -c '^kind: RoleBinding$' "$out")" = 1 ] \
  || fail "more than one compiler Role or RoleBinding"
for kind in Role RoleBinding; do
  obj $kind $c | grep -q "^  namespace: $jobs\$" || fail "the compiler $kind is not in namespace $jobs"
done
# The jobs namespace: Pod Security restricted, default deny.
deny=papers-sqa-paper-tool-jobs-default-deny
for want in 'pod-security.kubernetes.io/enforce: restricted' 'pod-security.kubernetes.io/warn: restricted'; do
  obj Namespace $jobs | grep -q "$want\$" || fail "the jobs namespace lacks '$want'"
done
[ "$(grep -c '^kind: Namespace$' "$out")" = 1 ] || fail "renders a Namespace besides $jobs"
obj NetworkPolicy $deny | grep -q "^  namespace: $jobs\$" || fail "the default deny is not in $jobs"
same "the jobs namespace's default deny" "$(obj NetworkPolicy $deny | sed -n '/^spec:/,$p')" <<'EOF'
spec:
  podSelector: {}
  policyTypes: [Ingress, Egress]
EOF
# The compiler pod: its account, RuntimeDefault, none of the bwrap-only settings, the internal port.
echo "$dep" | grep -q "serviceAccountName: $c\$" || fail "the compiler pod has no serviceAccountName"
echo "$dep" | grep -q 'automountServiceAccountToken: true$' || fail "the compiler pod mounts no token"
echo "$dep" | grep -q 'type: RuntimeDefault$' || fail "the compiler pod is not RuntimeDefault"
if echo "$dep" | grep -Eq 'appArmorProfile|Unconfined|procMount|hostUsers'; then
  fail "the compiler pod carries bwrap-only settings in mode k8s"
fi
echo "$dep" | grep -A1 -- '- name: internal$' | grep -q 'containerPort: 8061$' || fail "no internal port 8061"
if obj Service $c | grep -Eq '8061|internal'; then fail "the compiler Service exposes 8061"; fi
# The environment contract with the compile service.
downward COMPILER_POD_NAME metadata.name
downward COMPILER_POD_NAMESPACE metadata.namespace
downward COMPILER_POD_IP status.podIP
downward COMPILER_POD_UID metadata.uid
image="$(echo "$dep" | sed -n 's/^ *image: //p')"
for kv in COMPILER_INTERNAL_PORT='"8061"' COMPILER_K8S_IMAGE="$image" COMPILER_K8S_JOBS_NAMESPACE="\"$jobs\"" \
  COMPILER_K8S_IMAGE_PULL_POLICY='"IfNotPresent"' COMPILER_K8S_IMAGE_PULL_SECRETS='"[]"' \
  COMPILER_K8S_BUILD_LABELS='"{\"app.kubernetes.io/component\":\"compiler-build\",\"app.kubernetes.io/instance\":\"papers\",\"app.kubernetes.io/name\":\"sqa-paper-tool\"}"' \
  COMPILER_K8S_POOL='"1"' COMPILER_K8S_POOL_MAX_IDLE='"3600"' \
  COMPILER_K8S_BUILD_RESOURCES='"{\"requests\":{\"cpu\":\"500m\",\"memory\":\"512Mi\"}}"' \
  COMPILER_K8S_WORK_SIZE_LIMIT='"2Gi"' COMPILER_K8S_NODE_SELECTOR='"{}"' COMPILER_K8S_TOLERATIONS='"[]"'; do
  [ "$(envof "${kv%%=*}")" = "${kv#*=}" ] || fail "${kv%%=*} is $(envof "${kv%%=*}"), not ${kv#*=}"
done
# The policies: the compiler reaches only the API server; build pods only the compiler's 8061.
same "the compiler NetworkPolicy" "$(obj NetworkPolicy $c | sed -n '/^spec:/,$p')" <<EOF
spec:
  podSelector:
    matchLabels:
$(echo "$compiler" | sed 's/^        //')
  policyTypes: [Ingress, Egress]
  ingress:
    - from:
        - podSelector:
            matchLabels:
$(echo "$compiler" | sed 's/component: compiler$/component: app/')
        - podSelector:
            matchLabels:
$(echo "$compiler" | sed 's/component: compiler$/component: worker/')
      ports:
        - port: http
    - from:
        - namespaceSelector:
            matchLabels:
              kubernetes.io/metadata.name: $jobs
          podSelector:
            matchLabels:
$build
      ports:
        - protocol: TCP
          port: 8061
  egress:
    - ports:
        - protocol: TCP
          port: 443
        - protocol: TCP
          port: 6443
EOF
same "the build-pod NetworkPolicy (no DNS, nothing but the callback)" "$(obj NetworkPolicy $c-build | sed -n '/^spec:/,$p')" <<EOF
spec:
  podSelector:
    matchLabels:
$(echo "$build" | sed 's/^        //')
  policyTypes: [Ingress, Egress]
  ingress: []
  egress:
    - to:
        - namespaceSelector:
            matchLabels:
              kubernetes.io/metadata.name: default
          podSelector:
            matchLabels:
$compiler
      ports:
        - protocol: TCP
          port: 8061
EOF
obj NetworkPolicy $c-build | grep -q "^  namespace: $jobs\$" || fail "the build-pod NetworkPolicy is not in $jobs"
# The admission policy pins the compile service's account to the build-pod shape.
vap=default-papers-sqa-paper-tool-compiler-build-pods
policy="$(obj ValidatingAdmissionPolicy $vap)"
img="$(echo "$image" | tr -d '"')"
for want in "username == 'system:serviceaccount:default:$c'" "request.namespace == '$jobs'" \
  "object.spec.containers.all(c, c.image == '$img')" 'object.spec.volumes.all(v, has(v.emptyDir))' \
  '!has(c.envFrom)' '!has(e.valueFrom)' 'object.spec.automountServiceAccountToken == false' \
  'object.spec.hostNetwork' 'object.spec.hostPID' 'object.spec.hostIPC' '!has(p.hostPort)' \
  "seccompProfile.type == 'RuntimeDefault'" "'ALL' in c.securityContext.capabilities.drop" \
  'c.securityContext.allowPrivilegeEscalation == false' 'failurePolicy: Fail' \
  "labels['app.kubernetes.io/component'] == 'compiler-build'"; do
  echo "$policy" | grep -qF -- "$want" || fail "the admission policy lacks: $want"
done
binding="$(obj ValidatingAdmissionPolicyBinding $vap)"
echo "$binding" | grep -q '^  validationActions: \[Deny\]$' || fail "the policy binding does not deny"
echo "$binding" | grep -q "^  policyName: $vap\$" || fail "the binding names another policy"
# Pinned by digest: the build image and the policy follow it; an operator-made jobs namespace.
digest="sha256:$(printf '%064d' 0)"
helm template papers "$chart" $ok --set compiler.k8s.imageDigest=$digest \
  --set compiler.k8s.jobsNamespace.name=tex-jobs --set compiler.k8s.jobsNamespace.create=false > "$out"
dep="$(obj Deployment $c)"
[ "$(envof COMPILER_K8S_IMAGE)" = "\"$repo/compiler@$digest\"" ] || fail "imageDigest does not reach COMPILER_K8S_IMAGE"
[ "$(envof COMPILER_K8S_JOBS_NAMESPACE)" = '"tex-jobs"' ] || fail "jobsNamespace.name does not reach the service"
obj ValidatingAdmissionPolicy $vap | grep -qF "c.image == '$repo/compiler@$digest'" \
  || fail "the admission policy does not pin the digest"
if grep -q '^kind: Namespace$' "$out"; then fail "renders the jobs namespace with jobsNamespace.create=false"; fi
obj Role $c | grep -q '^  namespace: tex-jobs$' || fail "the Role does not follow jobsNamespace.name"
# Values reach the contract; apiServerCIDRs narrow the compiler's egress; bwrap-only values stay out.
helm template papers "$chart" $ok --set 'imagePullSecrets[0].name=regcred' --set compiler.k8s.pool=0 \
  --set compiler.k8s.nodeSelector.tex=yes --set 'compiler.k8s.apiServerCIDRs={192.0.2.1/32}' \
  --set compiler.hostUsers=false --set compiler.procMount=Unmasked > "$out"
dep="$(obj Deployment $c)"
[ "$(envof COMPILER_K8S_IMAGE_PULL_SECRETS)" = '"[\"regcred\"]"' ] || fail "COMPILER_K8S_IMAGE_PULL_SECRETS"
[ "$(envof COMPILER_K8S_NODE_SELECTOR)" = '"{\"tex\":\"yes\"}"' ] || fail "COMPILER_K8S_NODE_SELECTOR"
[ "$(envof COMPILER_K8S_POOL)" = '"0"' ] || fail "COMPILER_K8S_POOL"
obj NetworkPolicy $c | grep -A1 -- '- ipBlock:' | grep -q 'cidr: 192.0.2.1/32$' || fail "apiServerCIDRs not applied"
if echo "$dep" | grep -Eq 'procMount|hostUsers'; then fail "mode k8s renders procMount/hostUsers"; fi

# bwrap: today's settings, no API access.
helm template papers "$chart" $ok --set compiler.sandbox=bwrap --set compiler.hostUsers=false \
  --set compiler.procMount=Unmasked > "$out"
dep="$(obj Deployment $c)"
for want in 'automountServiceAccountToken: false' 'type: Unconfined' 'localhostProfile: sqa-compiler' \
  'hostUsers: false' 'procMount: Unmasked' 'value: "bwrap"'; do
  echo "$dep" | grep -q "$want\$" || fail "bwrap: the compiler pod lacks '$want'"
done
if echo "$dep" | grep -Eq 'serviceAccountName|8061|COMPILER_K8S_|COMPILER_POD_'; then fail "bwrap renders k8s settings"; fi
if grep -Eq '^kind: (Role|RoleBinding|ServiceAccount|Namespace|ValidatingAdmissionPolicy)$' "$out" \
  || [ -n "$(obj NetworkPolicy $c-build)" ]; then
  fail "bwrap renders the k8s RBAC, jobs namespace, admission policy or build-pod policy"
fi
obj NetworkPolicy $c | grep -q '^  egress: \[\]$' || fail "bwrap: the compiler may open connections"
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
refuses "an unknown compiler.sandbox" $ok --set compiler.sandbox=gvisor
# ADR 4 "Scope": sandbox none runs only with APP_ENV development/test, never in the chart.
refuses "compiler.sandbox none" $ok --set compiler.sandbox=none
refuses "build pods in the release namespace" $ok --set compiler.k8s.jobsNamespace.name=default
refuses "a malformed compiler.k8s.imageDigest" $ok --set compiler.k8s.imageDigest=latest
# Notifications (ADR 6 §8): off by default; switched on, the credentials Secret goes to the worker only.
helm template papers "$chart" $ok > "$out"
grep -q 'NOTIFY_MAIL_ENABLED: "false"' "$out" || fail "mail notifications are not off by default"
grep -q 'NOTIFY_ROCKETCHAT_ENABLED: "false"' "$out" || fail "Rocket.Chat notifications are not off by default"
if grep -q 'name: papers-sqa-paper-tool-notify$' "$out"; then fail "a notify Secret without notifications"; fi
notify="--set notifications.mail.enabled=true --set notifications.mail.smtpHost=relay.example.invalid --set notifications.mail.from=papers@example.invalid --set notifications.rocketchat.enabled=true --set notifications.rocketchat.url=https://chat.example.invalid --set notifications.secret.rocketchatBotUserId=bot --set notifications.secret.rocketchatBotToken=tok"
for mode in "" "--set worker.mode=deployment --set persistence.accessMode=ReadWriteMany"; do
  helm template papers "$chart" $ok $notify $mode > "$out"
  [ "$(grep -c 'name: papers-sqa-paper-tool-notify$' "$out")" = 2 ] || fail "the notify Secret is not referenced by exactly the worker"
  holders="$(awk '/^ *- name: [a-z-]+$/ { c = $3 } ref && /name: papers-sqa-paper-tool-notify$/ { print c } { ref = /- secretRef:$/ }' "$out")"
  [ "$holders" = worker ] || fail "the notify Secret goes to: $holders (only the worker sends)"
done
refuses "mail notifications without a relay" $ok --set notifications.mail.enabled=true
refuses "Rocket.Chat notifications without the bot's token" $ok --set notifications.rocketchat.enabled=true --set notifications.rocketchat.url=https://chat.example.invalid
refuses "notification egress without addresses" $ok $notify --set notifications.egress.enabled=true
# Placement reaches every workload that carries state, the bundled Postgres above all: where its
# storage class lives only on tainted nodes, a database that ignores tolerations provisions its
# volume and then cannot attach it (docs/develop/deployment.md, "Placing the install").
helm template papers "$chart" $ok \
  --set 'nodeSelector.disk=fast' \
  --set 'tolerations[0].key=example/taint' --set 'tolerations[0].effect=NoSchedule' > "$out"
for workload in papers-sqa-paper-tool papers-sqa-paper-tool-postgres papers-sqa-paper-tool-grobid papers-sqa-paper-tool-compiler; do
  kind=Deployment
  [ "$workload" = papers-sqa-paper-tool-postgres ] && kind=StatefulSet
  body="$(obj "$kind" "$workload")"
  echo "$body" | grep -q "example/taint" || { echo "$workload does not take .Values.tolerations" >&2; exit 1; }
  echo "$body" | grep -q "disk: fast" || { echo "$workload does not take .Values.nodeSelector" >&2; exit 1; }
done

echo "chart renders; compiler sandboxes k8s and bwrap render as specified, none is refused; notifications stay with the worker; fail-closed guards hold"
