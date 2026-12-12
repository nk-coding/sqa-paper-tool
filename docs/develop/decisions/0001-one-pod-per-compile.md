# ADR 1: One pod per compile on Kubernetes

Status: proposed (2026-12-12). Code starts once the [open questions](#open-questions) are settled.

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

Labels `app.kubernetes.io/component: compiler-build`, the release name and the build id. The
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
- **Garbage collection.** The service deletes each pod when it is done. On start-up it deletes every
  pod with its release's `compiler-build` label. `activeDeadlineSeconds` ends a pod whose service
  died.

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
the seeded `TEXMFVAR`, and the AGPL removal with its guard ([Licensing](../licensing)). The
list is validated before the switch: every sample and demo project, plus the usual class files
(`acmart`, `IEEEtran`, `llncs`, `elsarticle`, `biblatex` with `biber`, `pgfplots`, `siunitx`,
`cleveref`, `microtype`), must compile and give the same PDF text as with the full image. A missing
package is a failed build with a clear log, not a silent difference.

### The chart

- `compiler.sandbox: k8s`.
- `compiler.k8s.{buildResources, workSizeLimit, nodeSelector, tolerations, apiServerCIDRs}`.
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
| Start-up per run | ~0 | ~0 | an extra pod create and schedule per run (estimated 1–3 s with the image cached, to be measured) |
| Nodes that hold the TeX image | one | one | **every node that builds** (hence the slim image) |
| New moving parts | — | — | API access, RBAC, pod lifecycle, a second port |

- Pods per compile: one for `latexmk`, one more if the forced rerun triggers. A word count and a
  position build take one each. Automatic builds while typing (at most every 30 s per project) set
  the rate.
- The input travels each run: the project (up to `COMPILE_MAX_PROJECT_MB`, 200 MB) plus aux files
  and the home, inside the cluster network.
- `bwrap` stays the mode for Docker Compose and for clusters whose nodes have the profile.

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

## Open questions

1. **Helm default:** stay with `bwrap` and make `k8s` an opt-in, or make `k8s` the chart default,
   since it works on any cluster without node changes?
2. **One image or two:** the medium image for every mode (Compose and dev too, one thing to test), or
   full for `bwrap` and medium for `k8s` (two images to build and keep in step)?
3. **Latency:** if the measured start-up per run is too slow for automatic builds, keep a small pool
   of pre-created pods that each wait for exactly one build. That is the same isolation with the
   start-up paid in advance. Build it now, or only if the measurement asks for it?

## Order of work and guards

1. **Spike:** time pod create → runner start → result on cluster6 with the medium image. This
   decides question 3.
2. **The slim image**, validated as above. It ships on its own and makes `compiler.enabled: true`
   possible on any cluster with room.
3. **Mode `k8s`:** `sandbox.py`, the internal port and its routes, `sqa_compiler/runner.py`. Guards,
   named as the repo names them:
   - the service refuses to compile when it may not create pods;
   - a build pod's manifest carries every security field above;
   - a token works once and only for its build, and the output token never appears in the pod spec;
   - output files are stamped with the service's clock;
   - a pod that does not post back becomes `timed_out` and is deleted;
   - the callback goes to the pod IP, not the Service.
4. **The chart**, with `scripts/check-chart.sh` checking that the Role, the policies and the
   restricted build-pod fields render, and that the bwrap-only settings are gone in this mode.
5. **Docs** in both languages ([Compile service](../compile), [Deployment](../deployment)); this ADR
   becomes *accepted*.
6. **On cluster6** (deployment side): `compiler.enabled: true`, `sandbox: k8s`, then check the node
   disk again.
