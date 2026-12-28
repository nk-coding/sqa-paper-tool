# Deployment

## docker-compose

`infra/docker-compose.yaml` runs `postgres` (pgvector), `grobid`, a one-shot `migrate`,
`backend`, `worker` and `frontend` (nginx serving the SPA, proxying `/api` and `/mcp`,
bound to `127.0.0.1:8080`). Configuration comes from `.env`; `.env.example` lists every key.

The frontend image also serves the self-hosted draw.io editor at `/drawio/` (about 72 MB, a stage
of `infra/Dockerfile.frontend` that fetches the pinned `draw.war` and checks its SHA-256): the build
needs github.com, or `--build-arg DRAWIO_URL=<mirror>`. No extra service or Helm value; nginx sends
it with a Content-Security-Policy that allows this origin only ([draw.io diagrams](./drawio#hosting)).

For local development `infra/docker-compose.dev.yaml` starts only Postgres and GROBID;
`scripts/dev.sh` runs migrations, the API on `:8050`, the worker and Vite on `:5173`.

## Helm

`infra/helm/sqa-paper-tool` deploys backend, worker, frontend, GROBID, optionally a bundled
Postgres (`pgvector/pgvector:0.8.7-pg18`), a PVC for `/data` and an Ingress for `/`, `/api`
and `/mcp`. Migrations run in an **init container** of the backend pod, not a hook job (a
pre-install hook would run before the bundled Postgres exists). The worker runs as a
**sidecar** in the backend pod by default, so a single-writer volume suffices;
`worker.mode=deployment` needs a ReadWriteMany volume. The chart refuses to render without
the secret pepper, the Keycloak issuer and client secret (`oidc.*`,
[Accounts and sign-in](./auth)), and with HTTP URLs unless `allowInsecureHttp` is set; without
`ingress.host` it needs `config.publicBaseUrl` and serves a catch-all rule (access by IP). In Helm, `DATABASE_URL` is built from the Postgres
password, which must therefore be URL-safe.

## Notifications by mail and Rocket.Chat

Both ship **switched off**: the in-app bell works without them ([Notifications](./notifications), ADR 6).
Switching one on is setting its server and credentials; nothing else changes. Only the **worker** sends
(the API queues), so only the worker needs the credentials and the egress.

| variable | meaning |
|---|---|
| `NOTIFY_MAIL_ENABLED` | `true` switches mail on (default `false`) |
| `SMTP_HOST`, `SMTP_PORT` | the relay (default port 587) |
| `SMTP_TLS` | `starttls` (default), `ssl` (implicit TLS, usually port 465) or `none` (a relay on a trusted network only); certificates are checked against the system store |
| `SMTP_USERNAME`, `SMTP_PASSWORD` | login (none when the username is empty); `SMTP_PASSWORD_FILE` reads the password from a file |
| `NOTIFY_MAIL_FROM` | sender, e.g. `Papers <papers@example.org>` |
| `NOTIFY_ROCKETCHAT_ENABLED` | `true` switches Rocket.Chat on (default `false`) |
| `ROCKETCHAT_URL` | the server, e.g. `https://chat.example.org` |
| `ROCKETCHAT_BOT_USER_ID`, `ROCKETCHAT_BOT_TOKEN` | the bot account's user id and personal access token (`_FILE` variant for the token) |

**Rocket.Chat bot**: create a bot user (role `bot`), sign in as it once, create a personal access
token (Account → Personal Access Tokens, without two-factor) and note the user id shown with it. The bot
needs to open direct messages (`im.create`) and post (`chat.postMessage`); it reads nothing.

A channel switched on without its server counts as unavailable in production (the account section says
*not enabled on this server*); with `APP_ENV` development or test it sends through the log transport
(the worker's log), which is how `scripts/dev.sh` can try the pipeline without a mail server. The mail
**sender's domain** should allow the relay (SPF/DKIM), or mails land in spam; every mail carries
`List-Unsubscribe` with a one-click link (`/api/notify/unsubscribe`, the only public notification route).

**docker-compose** reads them from `.env`; its `backend` service blanks the credentials, so only the
`worker` container holds them.

**Helm** (`notifications.*` in `values.yaml`): `mail.enabled`, `mail.smtpHost`, `mail.smtpPort`,
`mail.smtpTls`, `mail.from`, `rocketchat.enabled`, `rocketchat.url` go into the ConfigMap (the API reads
the switches to tell the UI what is available). The credentials go into a **Secret of their own**,
`<release>-notify` (`notifications.secret.*`, or `notifications.secret.existingSecret` with the keys
`SMTP_USERNAME`, `SMTP_PASSWORD`, `ROCKETCHAT_BOT_USER_ID`, `ROCKETCHAT_BOT_TOKEN`), mounted into the
**worker container only**; with `worker.mode=sidecar` that container runs in the app pod, which the install
notes say. The chart refuses mail without relay and sender, Rocket.Chat without an https URL or the bot's
credentials. The chart sets no egress policy on the app or worker pods; in a namespace whose egress is
default-deny, `notifications.egress.enabled=true` with `notifications.egress.cidrs` (the relay's and the
chat server's addresses) and `notifications.egress.ports` adds a NetworkPolicy that lets the pod running
the worker reach them. Leave it off otherwise: a policy that selects a pod for egress restricts all of
that pod's other egress too. `scripts/check-chart.sh` checks that only the worker gets the Secret.

## The compile service on Kubernetes

The chart deploys the compile service ([Compile service](./compile#the-service-compiler)) as its own
Deployment and Service (`compiler.enabled`, default on; off, compiles answer "not available on this
server"). How it isolates TeX runs is `compiler.sandbox` (`COMPILER_SANDBOX`); the decision and its
reasoning are [ADR 1](./decisions/0001-one-pod-per-compile).

| `compiler.sandbox` | What isolates a run | Needs on the nodes | Pod Security |
|---|---|---|---|
| `k8s` (default) | a short-lived build pod per run, holding only that project's files | nothing; every node that runs builds pulls the compiler image | build pods `restricted`; compiler pod `baseline` at least |
| `bwrap` | bubblewrap inside the compiler pod; **trusted users only** | the AppArmor profile `infra/apparmor/sqa-compiler` loaded on every node (Ubuntu ≥ 23.10) | `privileged` (`Unconfined` seccomp) |
| `none` | refused: the chart does not render it | — | — |

Both fail closed: a sandbox that cannot work leaves the compiler unready (`GET /health` 503)
and every compile refused with the reason. Per [ADR 4](./decisions/0004-one-pod-per-hostile-job)
the chart is the multi-user deployment and mode `k8s` the one meant for untrusted editors. `none`
(no sandbox at all) refuses to run unless `APP_ENV` is `development` or `test`, which the chart never
sets, so the chart refuses to render it; it stays for the development compose file. `bwrap` keeps
every project's warm directory in one pod: **trusted users only**, and the service logs that at
start. `bwrap` needs `Unconfined` seccomp and, on Ubuntu ≥ 23.10
nodes, the AppArmor profile (the `compiler.seccompProfile`, `appArmorProfile`, `hostUsers` and
`procMount` values, documented in `values.yaml`); these bwrap-only settings render in mode `bwrap`
only, mode `k8s` gets `RuntimeDefault` seccomp. Docker Compose keeps `bwrap` (production, trusted
users only, under the seccomp profile `infra/seccomp/sqa-compiler.json`) and `none` (development,
with `APP_ENV=development`).

### Mode `k8s`

The service creates every build pod itself through the Kubernetes API, hands it one project's
directory over the compiler pod's internal port `8061` and deletes it when the run is done; the chart
renders no build pods. Installing needs rights to create a Namespace and cluster-scoped
admission policies (or an operator who creates them). In this mode the chart adds:

- **The jobs namespace** ([ADR 4 "The fence"](./decisions/0004-one-pod-per-hostile-job#the-fence)):
  build pods run in `compiler.k8s.jobsNamespace.name` (default `<release>-jobs`), which holds nothing
  else: no Secret, no volume, no app. The chart creates it (`jobsNamespace.create`, default on;
  off, an operator creates it with the same labels) with Pod Security `restricted` enforced, audited
  and warned. The chart refuses the release namespace as the jobs namespace, and the service refuses
  to start builds there.
- **RBAC**: a ServiceAccount `<release>-compiler` in the release namespace, a **Role** in the jobs
  namespace (`pods`: create, get, list, watch, delete; `pods/log`: get; nothing else, never a
  ClusterRole) and its RoleBinding there. The account has **no rights in the release namespace**;
  the service checks that at start-up and refuses to run if it may create pods there. The
  compiler pod uses that account with `automountServiceAccountToken: true` (false in mode `bwrap`). The start-up check (`SelfSubjectAccessReview`) needs no rule: every authenticated account
  may ask about itself (`system:basic-user`).
- **The compiler pod** runs with `RuntimeDefault` seccomp, no AppArmor profile, no `procMount` or
  `hostUsers`, as uid 10002 without capabilities. It gets a second container port, `8061`
  (`internal`), which the compiler Service does **not** expose: build pods call back their own
  compiler pod by its pod IP, so with `replicas > 1` a build always reaches the replica that holds
  its warm directory.
- **NetworkPolicies.** The compiler's: ingress on `8060` from the app and worker pods (as in
  mode `bwrap`) and on `8061` from build pods of the jobs namespace (`namespaceSelector` on
  `kubernetes.io/metadata.name` plus the build labels); egress only to the API server on TCP 443 and
  6443. In the jobs namespace a **default deny** (`podSelector: {}`, ingress and egress) and the build
  pods' policy (`<release>-compiler-build`, selecting `app.kubernetes.io/component: compiler-build` of
  this release): no ingress, egress only to the compiler pods of the release namespace on TCP `8061`.
  **No DNS**: build pods call back to the compiler pod's IP (`COMPILER_POD_IP`), never a Service name,
  so they need no resolver and the policy needs no port 53 (a Service ClusterIP would not help
  either: most CNIs match the translated endpoint). No API server, no app, no internet for anything
  a document does.
- **A ValidatingAdmissionPolicy** (`<namespace>-<release>-compiler-build-pods`, cluster-scoped, with
  a `Deny` binding, `failurePolicy: Fail`; Kubernetes ≥ 1.30) that matches pod creations by the
  compiler's ServiceAccount only and admits nothing but the build-pod shape: namespace = the jobs
  namespace; every container's image = the build image; no init or ephemeral containers; `emptyDir`
  volumes only; no `envFrom`, no `valueFrom`; `automountServiceAccountToken: false` and no service
  account but `default`; no `hostNetwork`/`hostPID`/`hostIPC`, no host ports; `runAsNonRoot`,
  `RuntimeDefault` seccomp, no privilege escalation, read-only root, all capabilities dropped and
  none added, not privileged; the build labels the NetworkPolicy selects. A taken-over compile
  service can therefore start TeX pods in the fenced namespace and nothing else. **The image pin:**
  values carry a repository and a tag, not a digest, so by default the policy pins the compiler
  image by its tag reference (a tag can be re-pushed by whoever can push to the registry); set
  `compiler.k8s.imageDigest: sha256:…` to run and pin build pods by digest
  (`<repository>/compiler@sha256:…`).
- **The network self-test** ([Compile service](./compile#mode-k8s)): the service starts a probe pod
  in the jobs namespace at start-up and hourly; if it reaches the compiler's port 8060 or the API
  server, NetworkPolicy is not enforced, `/health` reports `unavailable` and every compile is refused
  until a later probe passes. No compile runs before the first pass. Installing therefore needs a CNI
  that enforces NetworkPolicy.
- **The environment contract** with the service: `COMPILER_SANDBOX=k8s`, `COMPILER_INTERNAL_PORT`,
  the pod's own `COMPILER_POD_NAME`, `_NAMESPACE`, `_IP` and `_UID` (downward API),
  `COMPILER_K8S_JOBS_NAMESPACE`, and the build pod template `COMPILER_K8S_IMAGE` (the compiler image
  of the compiler pod, or by digest),
  `COMPILER_K8S_IMAGE_PULL_POLICY`, `COMPILER_K8S_IMAGE_PULL_SECRETS` (JSON list of names),
  `COMPILER_K8S_BUILD_LABELS` (JSON), `COMPILER_K8S_POOL`, `COMPILER_K8S_POOL_MAX_IDLE`,
  `COMPILER_K8S_BUILD_RESOURCES`, `COMPILER_K8S_WORK_SIZE_LIMIT`, `COMPILER_K8S_NODE_SELECTOR` and
  `COMPILER_K8S_TOLERATIONS` (JSON), all from `compiler.k8s.*`, `image.*` and `imagePullSecrets`.

**`compiler.k8s.apiServerCIDRs`.** The API server's addresses are cluster-specific, so the chart
takes them as a value. Empty (the default), the compiler may reach **any** address on TCP 443/6443:
it works everywhere but is wider than needed, and the install notes say so. Narrow it to the API
server's endpoint addresses, e.g. `[10.0.0.10/32, 10.0.0.11/32]` from
`kubectl get endpointslices -n default -l kubernetes.io/service-name=kubernetes`. List those, not the
`kubernetes` Service's ClusterIP: most CNIs apply NetworkPolicies after the ClusterIP has been
translated to an endpoint, which usually listens on 6443. The service finds the API server through
`KUBERNETES_SERVICE_HOST`, which the kubelet sets even with `enableServiceLinks: false`, so the
compiler needs no DNS either.

**The pod pool.** Creating and scheduling a pod per run costs time, so the service keeps
`compiler.k8s.pool` (default 1) idle build pods per compiler replica, each serving exactly one build
and replaced afterwards; an idle pod older than `poolMaxIdle` (default 3600 s) is recycled so image
updates and node drains reach it. Every idle pod **holds its requests** (`buildResources`, default
500m CPU and 512 MiB) on its node, so the pool costs `pool × replicas` of them around the clock.
Size it by concurrent compiles: more than `compiler.maxParallel` per replica never helps, since the
service runs at most that many builds at once; `0` creates every build pod on demand. Build pods
take `buildResources` as requests, a memory limit from the service's own limit, and an emptyDir of
`workSizeLimit` (default 2 Gi) for the project; a run that outgrows it is evicted and reported as
an error. `nodeSelector` and `tolerations` place them; every such node pulls the compiler image
(TeX Live full: ~2.6 GiB download, ~9 GB of the node's disk with containerd, which keeps the
compressed layers beside the unpacked ~6.5 GB), so place them on nodes with room.

**Private registries.** Build pods pull the same image as the compiler pod with the same
`image.pullPolicy`; the service puts the names from the chart's `imagePullSecrets` on each build
pod. Build pods run in the jobs namespace, so the named pull secrets must exist **there** as well
(a pod can only use secrets of its own namespace); the chart does not copy them.

**Pod Security.** Build pods meet `restricted` (non-root uid/gid 10002, `RuntimeDefault` seccomp,
all capabilities dropped, no privilege escalation, read-only root filesystem, no service account
token), and the jobs namespace enforces it. The compiler pod in mode `k8s` meets `baseline` at least; it sets the same fields, so a
namespace enforced at `restricted` admits it too. Mode `bwrap` needs `privileged`.

## Serving under a path

The app can live under a path prefix instead of the root of its host, e.g. `http://<ip>/paper`
behind a gateway that already routes the host names it answers for. **One image serves both**: the
prefix is configuration, not a build.

- **Gateway**: forward `/paper` and everything under it to the app's Service **unchanged** (no
  prefix rewrite). That includes websockets (live documents), long-running requests (SSE, MCP,
  `verify_claim`) and large bodies (git pushes), as for the root install.
- **Helm**: `basePath: /paper`. `config.publicBaseUrl` stays the **origin** (`http://<ip>`, no path;
  the chart refuses a path there) or comes from `ingress.host`; the chart appends the prefix to
  `PUBLIC_BASE_URL`, passes `BASE_PATH` to the frontend container, and points the Ingress (if
  enabled) at the prefix only.
- **Keycloak**: the redirect URI becomes `<origin>/paper/api/auth/oidc/callback` (post-logout
  `<origin>/paper/login`).
- **docker-compose / other hosting**: `BASE_PATH=/paper` for the frontend container and
  `PUBLIC_BASE_URL=<origin>/paper` for backend and worker.

How it works: the frontend image's nginx (`infra/nginx/`) maps every request under `BASE_PATH`
onto its root locations with one internal rewrite (`30-base-path.sh`, run at container start), so
the backend keeps its routes, and rewrites index.html's `<base href>` to the prefix. The SPA is
built with relative asset URLs (`base: "./"`) and takes its prefix from that element
(`frontend/src/lib/basePath.ts`): router, API, websockets, the service worker (scope = the prefix)
and the URLs shown to agents. The backend derives the prefix from `PUBLIC_BASE_URL`
(`settings.base_path`): sign-in redirects, the session cookie's path (`/paper`, so two apps on one
host do not share it) and the URLs it hands out. A malformed `BASE_PATH` stops the frontend
container, a malformed path in `PUBLIC_BASE_URL` the backend. Guards:
`theAppRunsUnderAPathPrefixFromItsBaseElement.test.ts` (no root-absolute URLs in the code),
`test_deploy_a_path_prefix_in_the_public_url_carries_into_redirects_cookies_and_urls.py`, and the
CI's chart and image checks.

## The frontend's nginx: headers, bodies, logs

`infra/nginx/default.conf.template` (guard `test_nginx_redacts_share_tokens_and_sends_security_headers.py`,
which reads the template; no nginx binary needed):

- **Security headers** on every response, errors included (`always`): `X-Content-Type-Options:
  nosniff` and `Content-Security-Policy: frame-ancestors 'self'; object-src 'none'; base-uri 'self'`
  (`infra/nginx/security-headers.conf`, copied to `/etc/nginx/` by `Dockerfile.frontend`). nginx
  inherits `add_header` only into locations without one of their own, so the server level and every
  location with its own `add_header` (`/`, `/assets/`, `/drawio/`, `/sw.js`) include the file. A
  location's own policy (the SPA's `frame-src 'self'`, draw.io's) is a second CSP header; browsers
  enforce both. The Vite dev server sends only the SPA's frame policy.
- **draw.io** (`/drawio/`) is served under a `sandbox` policy: `allow-scripts allow-same-origin
  allow-modals allow-popups allow-downloads`, so no top-level navigation, no form submission and no
  popup that escapes the sandbox. `allow-same-origin` is required (docs/develop/drawio.md): an
  opaque origin breaks its resource loads and its messages to the editor. With scripts and the same
  origin the sandbox does not contain a script running inside draw.io; full isolation would need a
  host of its own.
- **Request bodies**: 8 MB by default (JSON writes, the BibTeX import); 210 MB on the upload routes
  (`/api/projects/<id>/{papers,sources,files}/upload`), 50 MB for agent tools (`/api/v1/agent/`,
  `/mcp`: files travel base64-encoded), 512 MB on `/git/`, 4200 MB on the project import
  (`/api/projects/import`, where `IMPORT_MAX_MB` is the real cap; [Project archives](./project-archive)).
  The Helm ingress lets bodies up to 4200 MB through; the pod's nginx enforces these per-route limits.
- **`limit_req` on `/api/auth/`**: 5 requests/s per address, burst 30, answer 429; a coarse flood
  guard. Behind a proxy all clients share the proxy's address there, so the per-user sign-in
  limiter in the backend (`TRUSTED_PROXIES`, docs/develop/auth.md) does the real counting.
- **Access log**: share tokens are redacted in every path (`…/s/<token>`, `…/git/s/<token>`,
  `…/api/share/<token>`, also under a `BASE_PATH`) and in `?share=`, path and query one after the
  other; the referrer is not logged. nginx's error log stays at `crit` (it would quote raw request
  lines).

## Resources

The backend image is Python 3.14 (pinned in `backend/.python-version`; 3.15 breaks
Docling's dependencies) and installs the `ingest` extra, which lists `torch` and
`torchvision` so uv takes the PyTorch **CPU** wheels (no CUDA, no triton). Docling's models
are baked into the image and run offline (`DOCLING_ARTIFACTS_PATH`, `HF_HUB_OFFLINE=1`).
GROBID uses `grobid/grobid:0.9.1-crf` (`GROBID_IMAGE`; validation ran on
`lfoppiano/grobid:0.8.2`).

The worker runs CPU-only: Docling and GROBID need roughly 10–60 s per paper and several
GB of memory. Secrets (`LLM_API_KEY`, `SECRET_PEPPER`, `ADMIN_PASSWORD`) belong in `.env`
or a Kubernetes Secret, never in the repository. Instead of `LLM_API_KEY` the key can come from a
file: `LLM_API_KEY_FILE` names it (a mounted Secret, a key file on the host) and wins over
`LLM_API_KEY`; an unreadable file stops the start instead of running without a key. The default
model for chat and background calls is `qwen4-35b-a3b` on the llm-proxy; the proxy also offers
`qwen-embed-4b` for `EMBED_MODEL`. Turning `EMBED_MODEL` on for a library that already holds papers
leaves their passages without vectors until `sqa-papers embed-missing` has run. A paper analysed while
GROBID was unreachable (`ready`, but [partial](./ingest#a-partial-analysis): no references) is repaired
with `sqa-papers reanalyse <paper> --wait`, all of them with `sqa-papers reanalyse --partial`
([Ingest → Re-analysing a file](./ingest#re-analysing-a-file)); claim evidence follows its sentences, and
the command prints what moved and what was lost. Short background
calls (claim checker, figure descriptions) switch thinking off with both
template dialects (`enable_thinking: false` for Qwen 3.x, `reasoning_effort: "off"` for Qwen 4,
which refuses the former next to its default effort) and retry the proxy's 502/503/504 ("no
upstream inference server is reachable") three times (2, 5, 10 s).

### GROBID

Measured on `grobid/grobid:0.9.1-crf` (CRF models preloaded, `modelPreload: true`): about **3.1 GiB at
rest** and **~4.1 GiB peak for one paper** (five arXiv papers in a row), whatever the engine pool size;
the models are loaded once and shared. Overlapping requests add about 0.6 GiB each (five at once: 6.7 GiB
with the stock pool of 10, 4.3 GiB with a pool of 2, which answered three of them `503`). The worker sends
one PDF at a time, so the chart's defaults are `requests 4Gi / limits 6Gi`: the former 4 Gi limit sat
below a single paper, and on cluster4 GROBID was OOM-killed six times in 22 h.

Two chart values reach the image's `grobid.yaml`, which reads neither from the environment (nor from
Dropwizard's `-Ddw.` overrides): the container's start command sets them with `sed` and refuses to start
when the file has no such line, so a GROBID image whose config moved does not run silently with its
defaults (`templates/grobid.yaml`; guard
`test_the_chart_sets_grobids_pool_and_pdfalto_cap_or_grobid_does_not_start.py`, and `scripts/check-chart.sh`
renders it).

| Value | Default | What it does |
|---|---|---|
| `grobid.concurrency` | `10` (the image's) | Engine pool. A bound on memory only while requests overlap; one beyond it gets `503` after a second, which ingest [retries](./ingest#when-grobid-is-unreachable). `2` is enough for one worker |
| `grobid.pdfaltoMemoryLimitMb` | `2048` (image: 6096) | pdfalto's memory cap per PDF. The image's default is above the container limit, so one pathological PDF got the whole GROBID killed; now that PDF fails alone (`grobid: failed`) |

docker-compose runs GROBID with the image's own `grobid.yaml` and `mem_limit: 6g`.

## Project usage overview

Admins see every project's resource demands at **Admin → Projects** (`/admin/projects`, route
`GET /api/admin/projects/usage`, `require_admin`; `sqa_papers/admin_usage.py`). A project appears only
as the first three characters of its title followed by "…" (also for shorter titles, so the length
stays hidden) and its owner (user name, display name). The server truncates; no id, slug, full title,
file, member or paper leaves the route (guard
`test_the_admin_usage_overview_shows_only_a_title_prefix_and_the_owner.py`). Per project:

| Figure | Source |
|---|---|
| Storage | entries and binary bytes of the file tree, the same measurement as the project quota (`projects.store.usage_by_project`), shown against `PROJECT_MAX_MB`; plus the PDF versions of the project's own paper rows (`paper_files.size`, all versions; logical bytes, identical PDFs are one blob on disk) |
| Git | bytes of the bare repository under `DATA_DIR/git`, measured like the git quota (`gitrepo.incoming.disk_usage`), against `GIT_REPO_MAX_MB` |
| AI tokens | prompt and completion tokens per model from `llm_usage`, last 30 days and all time; calls tied to no project are summed in the totals row |
| Compile | builds started in the last 30 days and build time (30 days and all time) from `project_builds` |
| Agent traffic | agent-token calls and characters served in the last 30 days from `audit_log` (the rows of one call share its transaction time, so a call is a distinct `(token_id, at)`) |

The storage of the totals row is what the server really uses (`disk` in the response), because a sum
over the projects counts a file once per project that holds it, and a project copy shares every
paper PDF and binary with its original: the blob store on disk (`DATA_DIR/blobs`, every file once; also
source versions, build outputs and blobs not yet garbage collected, which no project's figure
includes) plus the database (`pg_database_size`, with the analysis of papers, which a copy does
duplicate). Git repositories are in the Git column only. The sum over the projects is shown below it.

Each figure is one grouped query over all projects (five queries per request, no per-project round
trips), plus one for the database size. Git sizes and the blob store walk the files on disk and are kept in memory for 5 minutes per process
(`GIT_CACHE_SECONDS`), so a reload within that window shows the same figures. The page sorts by any
column (default: storage descending; clicking the sorted column reverses it), formats bytes (KB/MB/GB)
and tokens (k/M), lists the tokens per model under each project's figure and ends with a totals row
(`AdminProjectsView.vue`, `components/admin/projectUsage.ts`, guard
`adminProjectUsageSortsSumsAndFormatsFigures.test.ts`). The admin area's two pages, Users and
Projects, are pill tabs in its slim header (`AdminTabs.vue`); the rail item is "Admin".

## Caching and the service worker

The first visit downloads the entry chunk and the chunks of the page it opens; everything heavy
(Monaco, pdf.js and its worker, KaTeX, the LaTeX parser worker, markdown, the chat) is loaded
lazily by the routes and components that need it. Every later visit starts from the browser,
like HyLiMo: a Workbox service worker (`vite-plugin-pwa`, `injectManifest`, source
`frontend/src/sw/sw.ts`, options in `frontend/vite.config.ts`) precaches every hashed chunk, worker
and font of the build once the page has loaded, so the next visit loads them from the cache and the
shell even opens offline.

- **Page loads ask the server first** (`frontend/src/pwa/freshPage.ts`): a navigation gets the
  server's `index.html` (a 304 when unchanged, nginx sends it `no-cache`), so the first load after a
  deploy is already the new version and nobody is asked to reload. The precached `index.html` answers
  only when the server cannot: offline, or a 5xx while it restarts. Everything `index.html` loads has
  a content hash in its name, so serving it from the cache can never mix versions.

- **Not the diagram editor.** HyLiMo's editor chunk and its language-server worker (≈ 7 MB
  together, [HyLiMo diagrams](./hylimo#bundle)) are left out of the precache (`globIgnores`):
  they load when a `.hyl` file is opened, so visitors who never open one never download them.
  The same holds for draw.io (`/drawio/`, its own static app): neither precached nor routed to
  `index.html` (`DRAWIO_PATHS`), cached by the browser with `no-cache` revalidation.
- **Not pdf.js's image decoders** (`assets/*.wasm`, ≈ 0.3 MB): they load with the first scanned PDF.
- **Only build output is cached.** There is no runtime caching: `/api`, `/mcp` and `/git`
  are never answered from the cache and never routed to `index.html`, so data, login,
  SSE, websockets, PDFs, compile output and git always go to the server. Every SPA route,
  including a guest's `/s/<token>`, gets `index.html` (from the server, the cache only as above).
- **Updates** (`registerType: "autoUpdate"`, `skipWaiting`, `clientsClaim`,
  `cleanupOutdatedCaches`): the browser checks `sw.js` on every load; a new worker installs in the
  background and takes over at once. There is no "new version, reload" notice (removed 2026-12-18:
  page loads ask the server first, so the next load is new anyway), and an open page is never
  reloaded under the user's hands (half-typed input would be lost). If an open page of the old
  version needs a lazy chunk that the deploy removed, it reloads itself once (`frontend/src/pwa/`).
- **HTTP caching** (`infra/nginx/default.conf.template`): `/assets/*` carries a content hash and is
  `immutable` for a year; `index.html`, `sw.js`, the manifest and the icons are `no-cache`
  (revalidated on every load, a 304 if unchanged). nginx gzips the build output, never
  proxied backend responses.
- **Development:** the service worker exists only in `vite build` output; `vite` (dev server)
  has none. To try it, run `npx vite build && npx vite preview` (port 4173, the dev proxy for
  `/api`, `/mcp` and `/git` applies) and open DevTools → Application → Service workers.

## CI

GitHub Actions (`.github/workflows/ci.yml`). Every push and pull request: backend (ruff on
`backend/` and `compiler/`, pytest against a pgvector service, without Docling), frontend (vitest,
vue-tsc, build) and the chart (`scripts/check-chart.sh`: `helm lint --strict`, renderings and the
fail-closed guards). On a `vX.Y.Z` tag additionally:

1. `scripts/stamp-version.sh` writes the tag's version into the job's checkout (see
   [Releases](#releases)); a tag that is not `vX.Y.Z` stops here;
2. the three images, built with buildx and pushed to `ghcr.io/<owner>/<repo>/{backend,frontend,compiler}`
   as `vX.Y.Z` and `latest` (the runner frees disk space first: the backend with torch and the
   Docling models and the ~6.5 GB TeX Live full image would not fit otherwise). The compiler's TeX
   Live layers come from the pinned base image and are identical in every release, so the registry
   already has them and a release uploads only its own few megabytes;
3. each pushed image is run: the backend and the compiler report the tag's version, the backend
   migrates twice, answers `/api/health`, imports Docling,
   PDFium and FastMCP and holds no GPL or AGPL distribution (`python -m sqa_papers.licenses`); the
   frontend renders its nginx config at `/` and under `BASE_PATH=/paper` and refuses a trailing
   slash; the compiler turns a document into a PDF (with `COMPILER_SANDBOX=none` and `APP_ENV=test`, since a CI
   container cannot create user namespaces: this checks the image, not the sandbox);
4. the chart is packaged and pushed to `oci://ghcr.io/<owner>/<repo>/charts`.

### Releases

The git tag is the version; nothing in the repo is bumped. To release, tag a commit on `main` and
push the tag:

```bash
git tag v0.1.4 && git push origin v0.1.4
```

The repo always says `0.0.0-dev` in the four places a release reports its version: the chart's
`version` and `appVersion` and the backend's and compiler's `__version__` (`/api/health`, the
compiler's health and `Server` header). Every tag job runs `scripts/stamp-version.sh vX.Y.Z` on its
own checkout before it renders, builds or packages, so the images, the chart and `image.tag`'s
default (`v<appVersion>`) all name the tag. The package metadata, `backend/pyproject.toml` (and
with it `uv.lock`) and `frontend/package.json`, stays `0.0.0` and is not stamped: those files are
copied into the images before the code, and an unchanged copy keeps the dependency layers (torch,
Docling, `npm ci`) cached from one release to the next. A guard keeps the repo on the dev version
and checks the stamping (`test_a_release_tag_is_the_version_and_the_repo_is_never_bumped.py`).

A chart rendered from a repo checkout names no release (`v0.0.0-dev` images do not exist): set
`image.tag` there, or install the released chart from `oci://ghcr.io/<owner>/<repo>/charts`.

Packages pushed from Actions start **private**. Make `backend`, `frontend`, `compiler` and
`charts/sqa-paper-tool` public once (package settings → visibility), or give the cluster an image
pull secret (`imagePullSecrets`).
