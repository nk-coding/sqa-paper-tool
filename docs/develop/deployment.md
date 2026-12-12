# Deployment

## docker-compose

`infra/docker-compose.yaml` runs `postgres` (pgvector), `grobid`, a one-shot `migrate`,
`backend`, `worker` and `frontend` (nginx serving the SPA, proxying `/api` and `/mcp`,
bound to `127.0.0.1:8080`). Configuration comes from `.env`; `.env.example` lists every key.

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
leaves their passages without vectors until `sqa-papers embed-missing` has run. Short background
calls (claim checker, statement classifier, figure descriptions) switch thinking off with both
template dialects (`enable_thinking: false` for Qwen 3.x, `reasoning_effort: "off"` for Qwen 4,
which refuses the former next to its default effort) and retry the proxy's 502/503/504 ("no
upstream inference server is reachable") three times (2, 5, 10 s).

## Caching and the service worker

The first visit downloads the entry chunk and the chunks of the page it opens; everything heavy
(Monaco, pdf.js and its worker, KaTeX, the LaTeX parser worker, markdown, the chat) is loaded
lazily by the routes and components that need it. Every later visit starts from the browser,
like HyLiMo: a Workbox service worker (`vite-plugin-pwa`, `generateSW`, options in
`frontend/vite.config.ts`) precaches the app shell and every hashed chunk, worker and font of
the build once the page has loaded, so a reload and the next visit come from the cache and the
shell even opens offline.

- **Only build output is cached.** There is no runtime caching: `/api`, `/mcp` and `/git`
  are never answered from the cache and never routed to `index.html`, so data, login,
  SSE, websockets, PDFs, compile output and git always go to the server. Every SPA route,
  including a guest's `/s/<token>`, gets the cached `index.html`.
- **Updates** (`registerType: "autoUpdate"`, `skipWaiting`, `clientsClaim`,
  `cleanupOutdatedCaches`): the worker checks for a new build on every load, installs it in
  the background and takes over at once. Unlike HyLiMo the page is not reloaded on its own
  (half-typed input would be lost); a small notice at the bottom right offers *Reload*
  (`frontend/src/pwa/`). If the old page needs a lazy chunk that the deploy removed, it
  reloads itself once.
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

1. `scripts/check-release-versions.sh` — the chart's `version` and `appVersion`, the backend and
   compiler packages and the frontend name the tag;
2. the three images, built with buildx and pushed to `ghcr.io/<owner>/<repo>/{backend,frontend,compiler}`
   as `vX.Y.Z` and `latest` (the runner frees disk space first: the backend with torch and the
   Docling models and the 9 GB TeX Live base would not fit otherwise);
3. each pushed image is run: the backend migrates twice, answers `/api/health`, imports Docling,
   PDFium and FastMCP and holds no AGPL distribution (`python -m sqa_papers.licenses`); the
   frontend renders its nginx config at `/` and under `BASE_PATH=/paper` and refuses a trailing
   slash; the compiler turns a document into a PDF (with `COMPILER_SANDBOX=none`, since a CI
   container cannot create user namespaces: this checks the image, not the sandbox);
4. the chart is packaged and pushed to `oci://ghcr.io/<owner>/<repo>/charts`.

Packages pushed from Actions start **private**. Make `backend`, `frontend`, `compiler` and
`charts/sqa-paper-tool` public once (package settings → visibility), or give the cluster an image
pull secret (`imagePullSecrets`).
