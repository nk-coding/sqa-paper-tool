# ADR 1: One pod per compile on Kubernetes

Status: accepted (2026-12-12), with the [decisions](#settled-questions) on the Helm default, the image
and a pod pool.

Amended 2026-12-14: the image is TeX Live **full** again, pinned by digest, so that a release pushes
only the image's own small layers instead of a rebuilt `tlmgr install` layer every time
([Compile service](../compile#the-service-compiler)). Every node that runs builds now has to hold
~6.5 GB unpacked plus 2.6 GiB compressed (~9 GB with containerd), more than the 5.3–8.6 GB free
measured on cluster6 below: such nodes need more disk (or `nodeSelector` on nodes that have it) before mode `k8s` runs there.

On Kubernetes the compile service can run each TeX run in a short-lived pod of its own, and that pod
is the sandbox. This lands as a third sandbox mode, `COMPILER_SANDBOX=k8s`, beside `bwrap` and
`none`. It needs no change to the nodes, and the build pods meet the `restricted` Pod Security
Standard. A slimmer TeX image is a prerequisite: every node that runs builds has to hold the image.

## Context

The compile service ([Compile service](../compile#the-service-compiler)) isolates each run with
bubblewrap. bwrap needs unprivileged user namespaces, so the compiler pod runs with `Unconfined`
seccomp, and on Ubuntu ≥ 23.10 nodes (`kernel.apparmor_restrict_unprivileged_userns=1`) with the
AppArmor profile `infra/apparmor/sqa-compiler` loaded on every node by root. Kubernetes can
reference such a profile but never install it.

The first cluster deployment (cluster6, measured 2026-12-12) rules both out:

| Constraint | Source |
|---|---|
| No change to the nodes: no AppArmor profile, no gVisor/Kata RuntimeClass | the operator, explicitly |
| 5.3–8.6 GB free disk per node | measured with a hostPath pod per node |
| The current image is TeX Live full: 2.61 GiB compressed, ~9 GB unpacked | registry manifests |
| Kubernetes 1.36, NGINX Gateway Fabric, one ReadWriteOnce StorageClass, no RuntimeClass, namespaces under default-deny NetworkPolicies | the cluster |

So the deployment ships with `compiler.enabled: false`, and compiles answer "not available on this
server". `COMPILER_SANDBOX=none` is no way out: any document can then read the container's files
and every other project's warm directory, which is unacceptable for an instance with share links
and external agent tokens.

## Decision

### Where it fits

`sandbox.py` is a narrow seam. `jobs.py` calls `Sandbox.run(workdir, cmd, limits, max_output)` and
then reads what the run left in the project directory (`_collect`). Mode `k8s` keeps that contract:
`run()` executes the command in a build pod and returns once the run's results are back in
`workdir`, as if it had run locally. `jobs.py`, `workspace.py`, `outputs.py`, the HTTP API to the
backend and the warm directories stay as they are.

The warm directories stay in the service pod, and only **one** project's directory goes into a build
pod. A document therefore sees its own files and nothing else. The warm cache keeps its value (aux
files, the per-project `TEXMFVAR`) without being a surface shared between projects.

### A run, step by step

1. `run()` packs the project directory (`work/`, including `sqa-out/`) and the project's home (the
   `TEXMFVAR` next to it, see `project_home`) into an input tar, and mints a random build id and
   two single-use tokens: one to fetch the input (in the pod's environment) and one to post the
   result (handed over with the input, never in the environment).
2. It creates the build pod through the Kubernetes API (stdlib `urllib`, the pod's ServiceAccount
   token and CA under `/var/run/secrets/kubernetes.io/serviceaccount/`). The pod runs the same
   image with `python3 -m sqa_compiler.runner`.
3. The runner fetches `GET http://<service pod IP>:8061/internal/builds/<id>/input` with the input
   token. The answer carries the input tar and the output token. The runner unpacks into `/work`
   and its home and starts the command with the same `prlimit` prefix and only the `tex_env`
   variables, as today.
4. When the command ends, the runner posts the files the run created or changed
   (`POST …/internal/builds/<id>/output`, output token; exit code, duration and the output tail in
   the request).
5. The service writes those files into the warm directory and **stamps them with its own clock**.
   `_collect` decides which outputs are fresh by modification time against the service's clock, and
   another node's clock must not decide that. Then it deletes the pod and returns a `RunResult`.

The service addresses the build pod's callback to **its own pod IP** (downward API `status.podIP`),
not to the Service: with `replicas > 1` the Service could route a build to a replica that does not
hold its warm directory. The pod IP also means a build pod needs no DNS.

### The build pod

```yaml
restartPolicy: Never
automountServiceAccountToken: false
enableServiceLinks: false               # no other Services' addresses in the environment
activeDeadlineSeconds: <COMPILER_MAX_TIMEOUT + 30>
securityContext:
  runAsNonRoot: true
  runAsUser: 10002
  runAsGroup: 10002
  fsGroup: 10002
  seccompProfile: {type: RuntimeDefault}
containers:
  - name: tex
    securityContext:
      allowPrivilegeEscalation: false
      readOnlyRootFilesystem: true
      capabilities: {drop: [ALL]}
    resources:
      requests: {cpu: 500m, memory: 512Mi, ephemeral-storage: 1Gi}
      limits:   {memory: <COMPILER_MEM_MB>Mi, ephemeral-storage: <work size limit>}
    volumeMounts: [/work, /tmp]          # emptyDir, with sizeLimit
```

Labels `app.kubernetes.io/component: compiler-build`, the release name, the build id, the role
(`build` or `pool`) and the compiler pod's uid. The
existing limits map onto the pod rather than new knobs: `mem_mb` → the memory limit,
`max_timeout` → `activeDeadlineSeconds` (the service's own wall-clock timeout stays), `cpu_seconds`,
`fsize_mb` and `nproc` → the unchanged `prlimit` prefix, `max_parallel` → the service's semaphore, so
the cluster never sees more than that many build pods per replica.

### Isolation and policies

- **RBAC.** The service gets a ServiceAccount and a namespaced **Role**, never a ClusterRole:
  `pods` create, get, list, watch, delete; `pods/log` get (diagnostics when a pod never posts back).
  No secrets, no configmaps, no exec.
- **Build pods: no network but the callback.** Ingress none. Egress only to the service pods'
  internal port `8061`. No DNS, no API server, no app, no internet.
- **Service pod.** Ingress from the app and worker pods on `8060` (as today) and from build pods on
  `8061`, which no Service exposes. Egress to the API server only; its addresses are
  cluster-specific, so the chart takes them as a value (`compiler.k8s.apiServerCIDRs`).
- **Tokens.** A document can read the pod's starting environment through LuaTeX's `io.open`
  (`/proc/1/environ`), but the input token there is used up before TeX starts. The output token
  lives only in the runner's memory, and the runner marks itself non-dumpable
  (`prctl(PR_SET_DUMPABLE, 0)`) before TeX starts: its `/proc` entries then belong to root, so TeX,
  though the same user, can neither read them nor attach to it, whatever the node's Yama setting.
  Both tokens are scoped to their one build and one use: even a leaked output token could only post
  garbage as that build's own result.
- **lualatex** is allowed in mode `k8s`. It is off in mode `none` only because LuaTeX can read
  absolute paths there; in a fresh pod there is nothing to read.
- **Garbage collection.** The service deletes each pod when it is done. Every build pod carries an
  ownerReference to its compiler pod, so Kubernetes deletes it when the compiler pod goes. On
  start-up (a container restart in the same pod) the service deletes the build pods labelled with its
  own pod uid, not every pod with the release's `compiler-build` label: with `replicas > 1` that
  would kill the other replicas' builds. `activeDeadlineSeconds` ends a pod whose service died.

### Fail closed

`probe("k8s")` checks at start-up that the API answers, that the ServiceAccount may create and
delete pods (`SelfSubjectAccessReview`), and that the pod IP and the build image are known. If any
check fails, the mode is `unavailable`, `GET /health` answers 503, and every compile is refused with
the reason. It never falls back to running TeX in the service pod. A pod that is not scheduled,
does not post back in time or is evicted (for example its emptyDir over the limit) becomes a
`timed_out` or `error` result. `GET /health` reports `"sandbox": "k8s"`.

### The image

TeX Live **medium** (`texlive/texlive:latest-medium`, 0.87 GiB compressed against 2.61 GiB),
pinned by digest. On top come the packages real papers need, as a short reviewed list
(`tlmgr install`), plus what the image adds today: the patched `texcount` with its build guard,
the seeded `TEXMFVAR`, and the generated third-party notice ([Licensing](../licensing)). The
list is validated before the switch: every sample and demo project, plus the usual class files
(`acmart`, `IEEEtran`, `llncs`, `elsarticle`, `biblatex` with `biber`, `pgfplots`, `siunitx`,
`cleveref`, `microtype`), must compile and give the same PDF text as with the full image. A missing
package is a failed build with a clear log, not a silent difference.

### The pod pool

Each run would otherwise pay for creating and scheduling a pod. The service therefore keeps a small
pool of build pods created in advance (`COMPILER_K8S_POOL`, Helm `compiler.k8s.pool`, default 1 per
replica). A pool pod is the same pod as above and serves **exactly one** build, so the isolation does
not change; only the start-up is paid in advance.

- A pool pod is created with its own claim token in its environment. Its runner long-polls
  `GET /internal/pool/<pod name>/claim` on the service pod's `8061`; the service answers after at
  most 55 s with 204 (poll again) or with a build: the input tar and that build's output token. The
  claim token is good for polling until a build is handed out, then never again.
- `run()` hands its build to a connected idle pool pod if there is one, and otherwise creates a pod
  for it on demand (with an input token as above). Either way the service creates a replacement so
  the pool is full again, and never holds more than `pool` idle pods per replica.
- Idle pool pods are recycled after `COMPILER_K8S_POOL_MAX_IDLE` (default 1 h), so image updates
  and node drains reach them. Their `activeDeadlineSeconds` is that idle time plus the build timeout,
  so a pod whose service died ends on its own; the start-up sweep removes the rest.
- Idle pods hold their resource requests (500m CPU, 512 MiB) on their node. That is the price, and
  why the default pool is one pod.
- `GET /health` reports the pool: wanted, idle, starting.

### The chart

- `compiler.sandbox: k8s` is the chart's **default** (it works on any cluster without node
  changes); `bwrap` stays available for clusters whose nodes have the AppArmor profile.
- `compiler.k8s.{pool, poolMaxIdle, buildResources, workSizeLimit, nodeSelector, tolerations,
  apiServerCIDRs}`.
- The ServiceAccount, Role and RoleBinding, and the two NetworkPolicies, rendered only in that mode.
- In mode `k8s` the service pod drops the bwrap-only settings (`Unconfined` seccomp, AppArmor
  profile, `procMount`, `hostUsers`) and gets `RuntimeDefault`. It then meets `baseline` at least.

## Consequences

| | `bwrap` (today) | `none` | `k8s` |
|---|---|---|---|
| Node change needed | AppArmor profile on Ubuntu ≥ 23.10 | no | **no** |
| A document reads another project | prevented | **possible** | prevented |
| A document reads the container's files | prevented | possible | nothing there to read |
| Pod Security level | privileged (`Unconfined` seccomp) | baseline | **restricted** (build pods), baseline (service) |
| Start-up per run | ~0 | ~0 | ~0 while the pool has an idle pod; otherwise a pod create and schedule (estimated 1–3 s with the image cached, to be measured) |
| Nodes that hold the TeX image | one | one | **every node that builds** (hence the slim image) |
| New moving parts | — | — | API access, RBAC, pod lifecycle, a second port |

- Pods per compile: one for `latexmk`, one more if the forced rerun triggers. A word count and a
  position build take one each. Automatic builds while typing (at most every 30 s per project) set
  the rate.
- The input travels each run: the project (up to `COMPILE_MAX_PROJECT_MB`, 200 MB) plus aux files
  and the home, inside the cluster network.
- `bwrap` stays the mode for Docker Compose and for clusters whose nodes have the profile.
- One image, TeX Live medium, for every mode, Compose and development included. Documents that need
  a package outside the reviewed list fail with a clear log until it is added.

## Alternatives

- **The AppArmor profile on every node** (two commands per node, or a privileged DaemonSet that
  survives reboots). The smallest change and what the service was built for, but it is a node change
  and does nothing about disk.
- **gVisor or Kata via a RuntimeClass**, with `sandbox: none` inside. Strong isolation and no app
  change, but no RuntimeClass exists, and installing one on every node is a bigger node change than
  the profile.
- **Kubernetes user namespaces** (`hostUsers: false`). bwrap's nested namespace becomes possible
  only if the container keeps `CAP_SYS_ADMIN` in its own namespace, which the chart drops. That
  means a chart change plus an untested kernel interaction, for weaker isolation than a pod per run.
- **`COMPILER_SANDBOX=none`.** Needs nothing, gives up cross-project isolation (see Context).
- **The build pod mounts the project volume.** The data volume is ReadWriteOnce: every build pod
  would have to be pinned to the app pod's node, and it would see the whole data directory.
- **Exec streaming** (tar over the exec API, like `kubectl cp`). No network path at all, but the
  exec API needs a WebSocket or SPDY client, and the service is stdlib only. Reconsider if the
  service ever takes a dependency.
- **One long-lived pod per project.** Faster, but idle pods for every active project, and a document
  could leave something behind for the next run of the same project.
- **Job objects instead of bare pods.** The TTL controller would collect them, but the service
  deletes its pods itself anyway, and a Job adds a controller between the service and the pod's
  status.

## Settled questions

1. **Helm default:** `k8s`. It works on any cluster without node changes; `bwrap` is the choice for
   clusters whose nodes carry the profile, Compose keeps `bwrap` (production) and `none`
   (development).
2. **Image:** one TeX Live medium image for every mode, not full for `bwrap` and medium for `k8s`.
   One thing to build, verify and keep in step. (Amended 2026-12-14: still one image, now TeX Live full; see
   the status note.)
3. **Latency:** the pod pool is built now, with mode `k8s` itself, rather than after a measurement.

## Order of work and guards

1. **The slim image**, validated as above. It ships on its own and makes `compiler.enabled: true`
   possible on any cluster with room.
2. **Mode `k8s` with the pool:** `sandbox.py`, the internal port and its routes,
   `sqa_compiler/runner.py`, the pool. Guards, named as the repo names them:
   - the service refuses to compile when it may not create pods;
   - a build pod's manifest carries every security field above;
   - a token works once and only for its build, and the output token never appears in the pod spec;
   - output files are stamped with the service's clock;
   - a pod that does not post back becomes `timed_out` and is deleted;
   - the callback goes to the pod IP, not the Service;
   - a pool pod serves one build only, an idle pool is refilled to its size and never beyond, and
     an idle pod past its age is replaced.
3. **The chart**, with `scripts/check-chart.sh` checking that the Role, the policies and the
   restricted build-pod fields render, and that the bwrap-only settings are gone in this mode.
4. **Docs** ([Compile service](../compile), [Deployment](../deployment)) describe the built mode.
5. **On cluster6** (deployment side): `compiler.enabled: true`, measure the start-up with and without
   an idle pool pod, then check the node disk again.
