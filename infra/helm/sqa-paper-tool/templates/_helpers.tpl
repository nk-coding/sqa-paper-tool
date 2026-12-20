{{- define "papers.fullname" -}}
{{- if .Values.fullnameOverride -}}
{{- .Values.fullnameOverride | trunc 63 | trimSuffix "-" -}}
{{- else -}}
{{- $name := default .Chart.Name .Values.nameOverride -}}
{{- if contains $name .Release.Name -}}
{{- .Release.Name | trunc 63 | trimSuffix "-" -}}
{{- else -}}
{{- printf "%s-%s" .Release.Name $name | trunc 63 | trimSuffix "-" -}}
{{- end -}}
{{- end -}}
{{- end -}}

{{- define "papers.labels" -}}
helm.sh/chart: {{ printf "%s-%s" .Chart.Name .Chart.Version | replace "+" "_" | quote }}
app.kubernetes.io/name: {{ default .Chart.Name .Values.nameOverride }}
app.kubernetes.io/instance: {{ .Release.Name }}
app.kubernetes.io/version: {{ .Chart.AppVersion | quote }}
app.kubernetes.io/managed-by: {{ .Release.Service }}
{{- end -}}

{{/* selectorLabels with a component: (dict "root" . "component" "app") */}}
{{- define "papers.selectorLabels" -}}
app.kubernetes.io/name: {{ default .root.Chart.Name .root.Values.nameOverride }}
app.kubernetes.io/instance: {{ .root.Release.Name }}
app.kubernetes.io/component: {{ .component }}
{{- end -}}

{{/* `<repository>/<component>:<tag>`; the tag defaults to the release tag CI pushes. */}}
{{- define "papers.image" -}}
{{- $repo := required "image.repository is required (the registry path, e.g. ghcr.io/<owner>/sqa-paper-tool)" .root.Values.image.repository | trimSuffix "/" -}}
{{- printf "%s/%s:%s" $repo .component (.root.Values.image.tag | default (printf "v%s" .root.Chart.AppVersion)) -}}
{{- end -}}

{{- define "papers.secretName" -}}
{{- if .Values.secret.create -}}
{{- printf "%s-secrets" (include "papers.fullname" .) -}}
{{- else -}}
{{- required "secret.existingSecret is required when secret.create=false" .Values.secret.existingSecret -}}
{{- end -}}
{{- end -}}

{{/* Where this install may run. Every workload that carries state gets the same placement: the app
     (its /data volume), the bundled Postgres and GROBID. A cluster whose storage class lives only on
     tainted nodes cannot place its database otherwise -- the volume provisions and then fails to
     attach ("node.longhorn.io <node> not found"). The compile service keeps its own
     compiler.k8s.nodeSelector for build pods, which is a different question (the TeX image). */}}
{{- define "papers.scheduling" -}}
{{- with .Values.nodeSelector }}
nodeSelector:
  {{- toYaml . | nindent 2 }}
{{- end }}
{{- with .Values.tolerations }}
tolerations:
  {{- toYaml . | nindent 2 }}
{{- end }}
{{- with .Values.affinity }}
affinity:
  {{- toYaml . | nindent 2 }}
{{- end }}
{{- end -}}

{{/* Notifications (ADR 6): is any external channel on, and the worker-only Secret with its credentials. */}}
{{- define "papers.notifyEnabled" -}}
{{- if or .Values.notifications.mail.enabled .Values.notifications.rocketchat.enabled -}}true{{- end -}}
{{- end -}}

{{- define "papers.notifySecretName" -}}
{{- if .Values.notifications.secret.create -}}
{{- printf "%s-notify" (include "papers.fullname" .) -}}
{{- else -}}
{{- required "notifications.secret.existingSecret is required when notifications.secret.create=false" .Values.notifications.secret.existingSecret -}}
{{- end -}}
{{- end -}}

{{- define "papers.validateNotifications" -}}
{{- $n := .Values.notifications -}}
{{- if and $n.mail.enabled (or (not $n.mail.smtpHost) (not $n.mail.from)) -}}
{{- fail "notifications.mail.enabled needs notifications.mail.smtpHost and notifications.mail.from" -}}
{{- end -}}
{{- if not (has $n.mail.smtpTls (list "starttls" "ssl" "none")) -}}
{{- fail (printf "notifications.mail.smtpTls must be starttls, ssl or none, not %q" $n.mail.smtpTls) -}}
{{- end -}}
{{- if and $n.rocketchat.enabled (not (hasPrefix "https://" $n.rocketchat.url)) -}}
{{- fail "notifications.rocketchat.enabled needs notifications.rocketchat.url (https://…)" -}}
{{- end -}}
{{- if and $n.rocketchat.enabled $n.secret.create (or (not $n.secret.rocketchatBotUserId) (not $n.secret.rocketchatBotToken)) -}}
{{- fail "notifications.rocketchat.enabled needs notifications.secret.rocketchatBotUserId and rocketchatBotToken (or an existingSecret)" -}}
{{- end -}}
{{- if and $n.egress.enabled (not $n.egress.cidrs) -}}
{{- fail "notifications.egress.enabled needs notifications.egress.cidrs (the relay's and the chat server's addresses)" -}}
{{- end -}}
{{- end -}}

{{- define "papers.claimName" -}}
{{- .Values.persistence.existingClaim | default (printf "%s-data" (include "papers.fullname" .)) -}}
{{- end -}}

{{/* The app's public URL: the origin (config.publicBaseUrl, else the ingress host) plus basePath. */}}
{{- define "papers.publicOrigin" -}}
{{- if .Values.config.publicBaseUrl -}}
{{- trimSuffix "/" .Values.config.publicBaseUrl -}}
{{- else if .Values.ingress.host -}}
{{- printf "%s://%s" (ternary "https" "http" .Values.ingress.tls.enabled) .Values.ingress.host -}}
{{- end -}}
{{- end -}}

{{- define "papers.publicBaseUrl" -}}
{{- $origin := include "papers.publicOrigin" . -}}
{{- if $origin -}}{{ $origin }}{{ .Values.basePath }}{{- end -}}
{{- end -}}

{{/* basePath "/paper" (or empty); config.publicBaseUrl an origin without a path, so the two never add up twice. */}}
{{- define "papers.validateBasePath" -}}
{{- if not (regexMatch "^(/[A-Za-z0-9._~-]+)*$" .Values.basePath) -}}
{{- fail (printf "basePath must be empty or look like /paper (no trailing slash), not %q" .Values.basePath) -}}
{{- end -}}
{{- with .Values.config.publicBaseUrl -}}
{{- if not (regexMatch "^https?://[^/?#]+/?$" .) -}}
{{- fail (printf "config.publicBaseUrl is the origin only (scheme://host[:port]), not %q: put a path prefix in basePath" .) -}}
{{- end -}}
{{- end -}}
{{- end -}}

{{- define "papers.oidcRedirectUri" -}}
{{- .Values.oidc.redirectUri | default (printf "%s/api/auth/oidc/callback" (include "papers.publicBaseUrl" .)) -}}
{{- end -}}

{{/* Fail closed like the backend (docs/develop/auth.md): Keycloak sign-in, https unless allowInsecureHttp. */}}
{{- define "papers.validateAuth" -}}
{{- $base := include "papers.publicBaseUrl" . -}}
{{- if not $base -}}
{{- fail "config.publicBaseUrl is required without ingress.host (e.g. http://<ip> with allowInsecureHttp=true)" -}}
{{- end -}}
{{- if not (has .Values.auth.mode (list "local" "oidc" "both")) -}}
{{- fail (printf "auth.mode must be local, oidc or both, not %q" .Values.auth.mode) -}}
{{- end -}}
{{- $oidc := has .Values.auth.mode (list "oidc" "both") -}}
{{- $urls := dict "config.publicBaseUrl" $base -}}
{{- if $oidc -}}
{{- if not .Values.oidc.issuer -}}
{{- fail "oidc.issuer is required with auth.mode=oidc or both (https://<keycloak>/realms/<realm>)" -}}
{{- end -}}
{{- if not .Values.oidc.clientId -}}
{{- fail "oidc.clientId is required with auth.mode=oidc or both" -}}
{{- end -}}
{{- if and .Values.secret.create (not .Values.secret.oidcClientSecret) -}}
{{- fail "secret.oidcClientSecret is required with auth.mode=oidc or both (the Keycloak client's secret)" -}}
{{- end -}}
{{- $urls = merge $urls (dict "oidc.issuer" .Values.oidc.issuer "oidc.redirectUri" (include "papers.oidcRedirectUri" .)) -}}
{{- end -}}
{{- /* With no Keycloak there is only the password in this instance's database: without one nobody
       can sign in at all, so refuse to render rather than ship a locked-out install. */ -}}
{{- if and (eq .Values.auth.mode "local") .Values.secret.create (not .Values.secret.adminPassword) -}}
{{- fail "secret.adminPassword is required with auth.mode=local (the only way in; config.adminUsername names the account)" -}}
{{- end -}}
{{- if not .Values.allowInsecureHttp -}}
{{- range $name, $url := $urls -}}
{{- if not (hasPrefix "https://" $url) -}}
{{- fail (printf "%s must be https (%s); plain HTTP only with allowInsecureHttp=true" $name $url) -}}
{{- end -}}
{{- end -}}
{{- end -}}
{{- if and .Values.ingress.enabled .Values.ingress.tls.enabled (not .Values.ingress.host) -}}
{{- fail "ingress.tls.enabled needs ingress.host (set ingress.tls.enabled=false for access by IP)" -}}
{{- end -}}
{{- end -}}

{{/* Fail closed: no render without the secrets a shared install needs. */}}
{{- define "papers.validate" -}}
{{- include "papers.validateBasePath" . -}}
{{- include "papers.validateNotifications" . -}}
{{- include "papers.validateAuth" . -}}
{{- if .Values.secret.create -}}
{{- if not .Values.secret.secretPepper -}}
{{- fail "secret.secretPepper is required (long random string; hashes passwords and agent tokens)" -}}
{{- end -}}
{{- if and .Values.postgres.enabled (not .Values.secret.postgresPassword) -}}
{{- fail "secret.postgresPassword is required for the bundled postgres" -}}
{{- end -}}
{{- if and (not .Values.postgres.enabled) (not .Values.secret.databaseUrl) -}}
{{- fail "postgres.enabled=false needs secret.databaseUrl (external Postgres with pgvector)" -}}
{{- end -}}
{{- end -}}
{{- if and (eq .Values.worker.mode "deployment") (ne .Values.persistence.accessMode "ReadWriteMany") -}}
{{- fail "worker.mode=deployment shares /data across pods: set persistence.accessMode=ReadWriteMany (or use worker.mode=sidecar)" -}}
{{- end -}}
{{- if not (has .Values.worker.mode (list "sidecar" "deployment")) -}}
{{- fail (printf "worker.mode must be sidecar or deployment, not %q" .Values.worker.mode) -}}
{{- end -}}
{{- if and .Values.compiler.enabled (not (has .Values.compiler.sandbox (list "k8s" "bwrap" "none"))) -}}
{{- fail (printf "compiler.sandbox must be k8s, bwrap or none, not %q" .Values.compiler.sandbox) -}}
{{- end -}}
{{- /* ADR 4 "Scope": none runs only with APP_ENV development or test, which the chart never sets. */ -}}
{{- if and .Values.compiler.enabled (eq .Values.compiler.sandbox "none") -}}
{{- fail "compiler.sandbox none runs TeX without any sandbox and refuses to run outside APP_ENV development or test; the chart is the multi-user deployment: use k8s (or bwrap for trusted users only)" -}}
{{- end -}}
{{- end -}}

{{/* Env shared by backend, worker and migrate: ConfigMap + Secret + in-cluster addresses. */}}
{{- define "papers.envFrom" -}}
- configMapRef:
    name: {{ include "papers.fullname" . }}-config
- secretRef:
    name: {{ include "papers.secretName" . }}
{{- end -}}

{{- define "papers.env" -}}
{{- if .Values.postgres.enabled }}
- name: POSTGRES_PASSWORD
  valueFrom:
    secretKeyRef:
      name: {{ include "papers.secretName" . }}
      key: POSTGRES_PASSWORD
- name: DATABASE_URL
  value: {{ printf "postgresql://%s:$(POSTGRES_PASSWORD)@%s-postgres:5432/%s" .Values.postgres.user (include "papers.fullname" .) .Values.postgres.database | quote }}
{{- end }}
{{- end -}}

{{/* Hardened container securityContext for the backend image (uid 10001). */}}
{{- define "papers.backendSecurityContext" -}}
runAsUser: 10001
runAsGroup: 10001
allowPrivilegeEscalation: false
readOnlyRootFilesystem: true
capabilities:
  drop: [ALL]
{{- end -}}

{{- define "papers.healthProbe" -}}
["python", "-c", "import urllib.request,sys; sys.exit(0 if urllib.request.urlopen('http://127.0.0.1:8050/api/health', timeout=8).status == 200 else 1)"]
{{- end -}}

{{/* The worker container, used as sidecar and in the worker Deployment. */}}
{{- define "papers.workerContainer" -}}
- name: worker
  image: {{ include "papers.image" (dict "root" . "component" "backend") | quote }}
  imagePullPolicy: {{ .Values.image.pullPolicy }}
  args: ["worker"]
  envFrom:
    {{- include "papers.envFrom" . | nindent 4 }}
    {{- if include "papers.notifyEnabled" . }}
    # Notification credentials: only the worker sends, so only this container gets them (ADR 6 §8).
    - secretRef:
        name: {{ include "papers.notifySecretName" . }}
    {{- end }}
  env:
    {{- include "papers.env" . | nindent 4 }}
  securityContext:
    {{- include "papers.backendSecurityContext" . | nindent 4 }}
  volumeMounts:
    - name: data
      mountPath: /data
    - name: worker-tmp
      mountPath: /tmp
  resources:
    {{- toYaml .Values.worker.resources | nindent 4 }}
{{- end -}}

{{/* Where build pods run (ADR 4 "The fence"): a namespace that holds nothing else. */}}
{{- define "papers.jobsNamespace" -}}
{{- .Values.compiler.k8s.jobsNamespace.name | default (printf "%s-jobs" .Release.Name) -}}
{{- end -}}

{{/* The build pods' image: the compiler image, by digest when compiler.k8s.imageDigest is set. The
     admission policy admits no other. */}}
{{- define "papers.buildImage" -}}
{{- with .Values.compiler.k8s.imageDigest -}}
{{- if not (regexMatch "^sha256:[0-9a-f]{64}$" .) -}}
{{- fail (printf "compiler.k8s.imageDigest must look like sha256:<64 hex digits>, not %q" .) -}}
{{- end -}}
{{- printf "%s/compiler@%s" ($.Values.image.repository | trimSuffix "/") . -}}
{{- else -}}
{{- include "papers.image" (dict "root" . "component" "compiler") -}}
{{- end -}}
{{- end -}}

{{/* Labels the compile service puts on its build pods (sandbox k8s); it adds a build id. */}}
{{- define "papers.buildSelectorLabels" -}}
{{- include "papers.selectorLabels" (dict "root" . "component" "compiler-build") -}}
{{- end -}}

{{/* The compile service's environment contract for sandbox k8s (ADR 0001): its own pod from the
     downward API, the internal port build pods call back on, and the build pod's template. */}}
{{- define "papers.compilerK8sEnv" -}}
{{- $k8s := .Values.compiler.k8s -}}
{{- $pullSecrets := list -}}
{{- range .Values.imagePullSecrets -}}
{{- $pullSecrets = append $pullSecrets .name -}}
{{- end -}}
- name: COMPILER_INTERNAL_PORT
  value: "8061"
{{- range $name, $field := dict "NAME" "metadata.name" "NAMESPACE" "metadata.namespace" "IP" "status.podIP" "UID" "metadata.uid" }}
- name: COMPILER_POD_{{ $name }}
  valueFrom:
    fieldRef:
      fieldPath: {{ $field }}
{{- end }}
- name: COMPILER_K8S_JOBS_NAMESPACE
  value: {{ include "papers.jobsNamespace" . | quote }}
- name: COMPILER_K8S_IMAGE
  value: {{ include "papers.buildImage" . | quote }}
- name: COMPILER_K8S_IMAGE_PULL_POLICY
  value: {{ .Values.image.pullPolicy | quote }}
- name: COMPILER_K8S_IMAGE_PULL_SECRETS
  value: {{ toJson $pullSecrets | quote }}
- name: COMPILER_K8S_BUILD_LABELS
  value: {{ include "papers.buildSelectorLabels" . | fromYaml | toJson | quote }}
- name: COMPILER_K8S_POOL
  value: {{ int $k8s.pool | quote }}
- name: COMPILER_K8S_POOL_MAX_IDLE
  value: {{ int $k8s.poolMaxIdle | quote }}
- name: COMPILER_K8S_BUILD_RESOURCES
  value: {{ $k8s.buildResources | default dict | toJson | quote }}
- name: COMPILER_K8S_WORK_SIZE_LIMIT
  value: {{ $k8s.workSizeLimit | quote }}
- name: COMPILER_K8S_NODE_SELECTOR
  value: {{ $k8s.nodeSelector | default dict | toJson | quote }}
- name: COMPILER_K8S_TOLERATIONS
  value: {{ $k8s.tolerations | default list | toJson | quote }}
{{- end -}}
