# ADR 4: One pod per hostile job

Status: proposed (2026-12-15). The four choices in "Decided by the user" were made that day; the
design details await review. Extends [ADR 1](0001-one-pod-per-compile) from builds to everything
that runs or parses attacker content. Roles and sharing are [ADR 3](0003-untrusted-editors).

## Context

Goal (user, 2026-12-15): **even if someone takes over a container, nothing leaks outside that
container and that project.** This is the second layer behind the application's own checks.

An untrusted editor controls LaTeX, uploaded PDFs, images, data files, HTML, and the URLs the
server fetches. Today these are executed or parsed with native code in long-lived processes shared
by all projects:

| Container | Runs on attacker input | A takeover reaches |
|---|---|---|
| Build pod (Helm `k8s`) | TeX and every binary in the image (a latexmk rule runs a shell, see the review) | one build, but in the namespace that holds the app Secret and data volume; network isolation depends on the CNI, unchecked |
| Compile service | `bwrap`/`none`: the builds themselves; `k8s`: each pod's output tar and SyncTeX | warm copies of up to 50 projects; in `k8s` the right to create pods (and so read the Secret) |
| Worker | PDFium, Docling, lxml, Pillow, web fetches | every secret, the database as superuser, all files |
| API | PDFium (upload matching), Pillow, page renders | everything |
| GROBID | every project's PDFs, one shared JVM | later uploads of all projects; runs as root, open egress |

## Decision

### Principle

Code that executes attacker content, or parses it with native code, runs in a **short-lived pod per
job**. Such a pod:

- receives the input of one job of one project;
- holds no secret except a single-use result token;
- reaches only its result endpoint over the network;
- is deleted afterwards.

Long-lived shared processes (API, worker, job relay) never parse attacker bytes beyond size-capped
JSON and tar framing. Every result coming back from a pod is untrusted data: schema-validated,
size-capped, escaped wherever it is shown.

Every result coming back from a job pod is treated as attacker-controlled. A compromised pod can
only return wrong results for its own project's job.

### Scope: the Helm chart

*Decided: Helm only.* The Helm chart is the supported multi-user deployment. Compose with `bwrap`
stays, documented as "trusted users only", and logs that at start-up. Sandbox mode `none` and
in-process parsing refuse to start unless `APP_ENV` is `development` or `test`.

The worker gets a job runner with two modes, as the compiler has sandbox modes:

- `local`: in-process, for compose and dev;
- `k8s`: pods.

### Job kinds

| Job | Pod content | Input | Result | Egress |
|---|---|---|---|---|
| build (exists) | TeX Live image | the project tree | PDF, log, SyncTeX (rewritten in the pod), positions | relay only |
| ingest | extractor (PDFium, Docling) + GROBID sidecar | one PDF | items, text layer, chunks, page renders and figure crops as PNG | relay only |
| source | extractor | one uploaded source (image, HTML, data, code) | normalised text, units, thumbnails, decoded dimensions | relay only |
| fetch | extractor | one URL | snapshot bytes plus extracted text | relay, and the public internet through an egress policy that denies private, CGNAT, link-local and cluster ranges |
| render | extractor | one stored file and a rectangle | a PNG crop | relay only |

- **GROBID** becomes a sidecar of the ingest pod. The chart drops the shared GROBID deployment.
- **Image and page crops** requested on demand (agents' pixels, arbitrary rectangles) run as
  `render` jobs on warm pool pods, as builds do. Each pool pod serves one job.
- **The API stops parsing.** An upload stores the bytes and their sha256 (ADR 3 needs nothing
  more), and the API serves only stored job outputs.
- **Pure-Python parsers stay in the worker.** CSV and JSON have size and depth caps and run no
  native code on raw input.

### The relay

*Decided: stateless relay.* The compile service becomes the job relay and keeps no project files.

- **Input:** it streams the backend's input tar into the pod.
- **Output:** it hands the pod's outputs back as opaque, size-capped bytes.
- **No cache:** without warm directories it sends the whole input every time, within
  `COMPILE_MAX_PROJECT_MB`.
- **Authentication:** the backend authenticates to it with a shared secret (port 8060). Pods
  authenticate with the existing single-use tokens (port 8061).
- **Kubernetes rights:** its service account may manage pods only in the jobs namespace and has no
  rights in the app namespace.

### The fence

*Decided: own namespace, fail closed.*

- **The namespace:** job pods run in `<release>-jobs`, which holds nothing else, carries Pod Security
  `restricted`, and denies all ingress and egress by default. Allowed traffic: pods → relay
  `:8061`; fetch pods → the public internet as above.
- **Admission policy:** a ValidatingAdmissionPolicy pins the relay's service account to the job-pod
  shape: the job images by digest, emptyDir volumes only, no `envFrom`, no service-account token, no
  host namespaces.
- **Network self-test:** at start-up, and hourly, the relay starts a probe pod that tries to reach
  a forbidden address (the relay's port 8060 and the Kubernetes API). If either connects,
  NetworkPolicy is not enforced, and the relay reports `unavailable` and refuses all jobs.
- **The rest of the chart:** the chart also ships policies for app, worker, Postgres and GROBID
  removal, and splits the Secret: the worker gets the database and LLM credentials only.

### Compose and dev

`bwrap` stays for trusted compose installs. Its own gaps are fixed regardless:

- outputs are read without following symlinks;
- temp files are written with `O_NOFOLLOW`;
- the image's working directory is no longer the work volume;
- builds run with `PYTHONSAFEPATH` and `--disable-userns`;
- a seccomp profile replaces `unconfined`.

## Consequences

- **Ingest is slower and heavier:** about 30–60 s of start-up per paper (GROBID and Docling load
  their models) and 2–4 GB RAM per running ingest. A pool of warm ingest pods, each serving one
  paper, hides most of the start-up.
- **Node disk:** nodes must hold the extractor and GROBID images besides TeX Live. ADR 1 measured
  only 5.3–8.6 GB free per node on cluster6. Building this needs either more node disk or
  `nodeSelector` on nodes that have it.
- **Two code paths** (`local`, `k8s`) for ingest and fetch, as for builds. Tests run `local`; the
  `k8s` path gets manifest guards like `test_builds_build_pod_manifest_carries_every_restricted_security_field.py`.
- **Builds send the whole project each time.** This is cheap for LaTeX projects; the cap already
  exists.
- **SSRF is enforced twice:** the app's rules (`sources/fetch.py`) stay, and the fetch pod's egress
  policy enforces the address ranges at the network level.
- **What this does not cover:**
  - a takeover of the API or worker through a bug in our own Python code;
  - the Kubernetes node kernel (no gVisor/Kata on cluster6, ADR 1).
  These remain single points.

## Alternatives

- **Sandboxed subprocesses** (seccomp and Landlock inside the existing containers): cheap, and
  would work on compose, but a kernel exploit crosses the boundary and GROBID stays shared. Not the
  container-level layer asked for.
- **Per-job pods with a shared GROBID:** faster ingest, but a GROBID exploit sees other projects'
  PDFs.
- **Keeping the compile service's warm copies:** saves transfer, but a compromised service sees 50
  projects.
- **Compose with per-job containers** through rootless Podman or Sysbox: a large operator burden
  for a deployment meant for small trusted installs.

## Decided by the user (2026-12-15)

| Question | Answer |
|---|---|
| Which deployments meet the goal | Helm only; compose with bwrap is "trusted users only" |
| The compile service | stateless relay, no project files |
| Hostile-file parsing | per-job pods, GROBID as a sidecar |
| Fencing the job pods | own namespace, admission policy, fail closed on unenforced NetworkPolicy |

## Order of work

0. **Immediate fixes, independent of this ADR** (from the review):
   - latexmk index rule without a shell;
   - symlink-safe output collection and writes;
   - the share-link "external" rule (ADR 3 §1);
   - fail-closed audit;
   - linear regexes.
1. The jobs namespace, admission policy and network self-test; build pods move there.
   Built (2026-12-15): build pods run in `<release>-jobs` (Pod Security `restricted`, default-deny
   NetworkPolicy, only build pods → compiler `:8061`, no DNS since pods call back by the compiler
   pod's IP); the compiler's Role lives there only and the service refuses to run if it may create
   pods in its own namespace; a ValidatingAdmissionPolicy pins its account to the build-pod shape
   (image by tag, or by digest with `compiler.k8s.imageDigest`); the network self-test
   (`netcheck.py`) fails closed. Also built from "Scope" and "Compose and dev": `none` only with
   `APP_ENV=development|test` (the chart refuses it), bwrap logs "trusted users only", runs with
   `--disable-userns` and, in compose, under `infra/seccomp/sqa-compiler.json`
   ([Compile service](../compile#the-service-compiler), [Deployment](../deployment#mode-k8s)).
2. The stateless relay (warm directories removed, SyncTeX rewritten in the pod).
3. Ingest pods with a GROBID sidecar; the API stops parsing PDFs.
4. Source, fetch and render jobs; the API stops decoding images.
5. NetworkPolicies and Secret split for the remaining components; the shared GROBID deployment
   removed.

## Open questions

- Image layout: one extractor image (PDFium, Docling, lxml, Pillow) or one per job kind? This
  depends on the node-disk measurements.
- Size of the warm ingest pool and of the render pool.
- Whether `render` latency (a pool pod per crop) is acceptable for the reader, or the reader should
  crop client-side from stored page renders and keep `render` for agents only.
