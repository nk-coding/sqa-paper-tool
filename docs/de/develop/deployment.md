# Bereitstellung

## docker-compose

`infra/docker-compose.yaml` startet `postgres` (pgvector), `grobid`, ein einmaliges
`migrate`, `backend`, `worker` und `frontend` (nginx liefert die SPA aus, leitet `/api` und
`/mcp` weiter, gebunden an `127.0.0.1:8080`). Die Konfiguration kommt aus `.env`;
`.env.example` listet jeden Schlüssel.

Für die lokale Entwicklung startet `infra/docker-compose.dev.yaml` nur Postgres und GROBID;
`scripts/dev.sh` führt die Migrationen aus und startet die API auf `:8050`, den Worker und
Vite auf `:5173`.

## Helm

`infra/helm/sqa-paper-tool` stellt Backend, Worker, Frontend, GROBID, optional ein
mitgeliefertes Postgres (`pgvector/pgvector:0.8.7-pg18`), ein PVC für `/data` und einen
Ingress für `/`, `/api` und `/mcp` bereit. Migrationen laufen in einem **Init-Container**
des Backend-Pods, nicht als Hook-Job (ein Pre-Install-Hook liefe, bevor das mitgelieferte
Postgres existiert). Der Worker läuft standardmäßig als **Sidecar** im Backend-Pod, daher
genügt ein Volume mit einem Schreiber; `worker.mode=deployment` braucht ein
ReadWriteMany-Volume. Ohne Server-Pepper, Keycloak-Issuer und Client-Secret (`oidc.*`,
[Konten und Anmeldung](./auth)) rendert das Chart nicht, mit HTTP-URLs nur bei
`allowInsecureHttp`; ohne `ingress.host` braucht es `config.publicBaseUrl` und legt eine Regel für
alle Hosts an (Zugriff über IP). In
Helm wird `DATABASE_URL` aus dem Postgres-Passwort gebaut, das daher URL-sicher sein muss.

## Unter einem Pfad bereitstellen

Die App kann unter einem Pfadpräfix statt an der Wurzel ihres Hosts laufen, z. B.
`http://<ip>/paper` hinter einem Gateway, das schon die Hostnamen bedient, für die es zuständig ist.
**Ein Image für beides**: Das Präfix ist Konfiguration, kein eigener Build.

- **Gateway**: `/paper` und alles darunter **unverändert** an den Service der App weiterleiten
  (kein Umschreiben des Präfixes). Dazu gehören Websockets (Live-Dokumente), lange Anfragen (SSE,
  MCP, `verify_claim`) und große Bodies (git push), wie bei der Installation an der Wurzel.
- **Helm**: `basePath: /paper`. `config.publicBaseUrl` bleibt der **Origin** (`http://<ip>`, ohne
  Pfad; das Chart lehnt dort einen Pfad ab) oder kommt aus `ingress.host`; das Chart hängt das
  Präfix an `PUBLIC_BASE_URL` an, gibt `BASE_PATH` an den Frontend-Container und richtet den Ingress
  (falls aktiv) nur auf das Präfix.
- **Keycloak**: Die Redirect-URI wird `<origin>/paper/api/auth/oidc/callback` (nach dem Abmelden
  `<origin>/paper/login`).
- **docker-compose / anderes Hosting**: `BASE_PATH=/paper` für den Frontend-Container und
  `PUBLIC_BASE_URL=<origin>/paper` für Backend und Worker.

So funktioniert es: Das nginx im Frontend-Image (`infra/nginx/`) bildet jede Anfrage unter
`BASE_PATH` mit einem internen Rewrite auf seine Wurzel-Locations ab (`30-base-path.sh`, läuft beim
Containerstart), sodass das Backend seine Routen behält, und schreibt `<base href>` in der
index.html auf das Präfix um. Die SPA wird mit relativen Asset-URLs gebaut (`base: "./"`) und
liest ihr Präfix aus diesem Element (`frontend/src/lib/basePath.ts`): Router, API, Websockets, der
Service Worker (Scope = Präfix) und die URLs, die Agenten angezeigt bekommen. Das Backend leitet das
Präfix aus `PUBLIC_BASE_URL` ab (`settings.base_path`): Weiterleitungen beim Anmelden, der Pfad des
Session-Cookies (`/paper`, damit zwei Apps auf einem Host es nicht teilen) und die URLs, die es
herausgibt. Ein fehlerhaftes `BASE_PATH` stoppt den Frontend-Container, ein fehlerhafter Pfad in
`PUBLIC_BASE_URL` das Backend. Guards: `theAppRunsUnderAPathPrefixFromItsBaseElement.test.ts`
(keine wurzel-absoluten URLs im Code),
`test_deploy_a_path_prefix_in_the_public_url_carries_into_redirects_cookies_and_urls.py` und die
Chart- und Image-Prüfungen der CI.

## Ressourcen

Das Backend-Image nutzt Python 3.14 (festgelegt in `backend/.python-version`; 3.15 bricht
Doclings Abhängigkeiten) und installiert das Extra `ingest`, das `torch` und `torchvision`
führt, damit uv die PyTorch-**CPU**-Wheels nimmt (kein CUDA, kein triton). Doclings Modelle
sind ins Image eingebacken und laufen offline (`DOCLING_ARTIFACTS_PATH`,
`HF_HUB_OFFLINE=1`). GROBID nutzt `grobid/grobid:0.9.1-crf` (`GROBID_IMAGE`; validiert
wurde mit `lfoppiano/grobid:0.8.2`).

Der Worker läuft nur auf CPU: Docling und GROBID brauchen etwa 10–60 s je Paper und
mehrere GB Speicher. Geheimnisse (`LLM_API_KEY`, `SECRET_PEPPER`, `ADMIN_PASSWORD`) gehören
in `.env` oder ein Kubernetes-Secret, nie ins Repository. Statt `LLM_API_KEY` kann der Schlüssel
aus einer Datei kommen: `LLM_API_KEY_FILE` nennt sie (ein eingehängtes Secret, eine Schlüsseldatei
auf dem Host) und hat Vorrang vor `LLM_API_KEY`; eine unlesbare Datei bricht den Start ab, statt
ohne Schlüssel zu laufen. Das Standardmodell für Chat und Hintergrundaufrufe ist `qwen4-35b-a3b`
am llm-proxy; der Proxy bietet außerdem `qwen-embed-4b` für `EMBED_MODEL`. Wird `EMBED_MODEL` für
eine Bibliothek eingeschaltet, die schon Paper enthält, bleiben deren Passagen ohne Vektor, bis
`sqa-papers embed-missing` gelaufen ist. Kurze Hintergrundaufrufe (Belegprüfer, Aussagen-Klassifikator,
Abbildungsbeschreibungen) schalten das Denken in beiden Template-Dialekten ab (`enable_thinking:
false` für Qwen 3.x, `reasoning_effort: "off"` für Qwen 4, das Ersteres neben seinem
Standardaufwand ablehnt) und wiederholen 502/503/504 des Proxys („no upstream inference server is
reachable“) dreimal (2, 5, 10 s).

## Caching und Service Worker

Der erste Besuch lädt den Einstiegs-Chunk und die Chunks der geöffneten Seite; alles
Schwere (Monaco, pdf.js mit Worker, KaTeX, der LaTeX-Parser-Worker, Markdown, der Chat)
wird erst von den Routen und Komponenten geladen, die es brauchen. Jeder weitere Besuch
startet wie bei HyLiMo aus dem Browser: Ein Workbox-Service-Worker (`vite-plugin-pwa`,
`generateSW`, Optionen in `frontend/vite.config.ts`) legt nach dem Laden der Seite die
App-Shell und alle gehashten Chunks, Worker und Schriften des Builds in den Cache. Neu laden
und der nächste Besuch kommen aus dem Cache, die Shell öffnet sich sogar offline.

- **Gecacht wird nur Build-Ausgabe.** Es gibt kein Runtime-Caching: `/api`, `/mcp` und
  `/git` werden nie aus dem Cache beantwortet und nie auf `index.html` umgeleitet; Daten,
  Anmeldung, SSE, Websockets, PDFs, Kompilate und git gehen immer zum Server. Jede
  SPA-Route, auch `/s/<token>` für Gäste, bekommt die gecachte `index.html`.
- **Updates** (`registerType: "autoUpdate"`, `skipWaiting`, `clientsClaim`,
  `cleanupOutdatedCaches`): Der Worker sucht bei jedem Laden nach einem neuen Build,
  installiert ihn im Hintergrund und übernimmt sofort. Anders als bei HyLiMo lädt die Seite
  nicht von selbst neu (halb getippte Eingaben gingen verloren); ein kleiner Hinweis unten
  rechts bietet *Neu laden* an (`frontend/src/pwa/`). Braucht die alte Seite einen
  Lazy-Chunk, den das Deployment entfernt hat, lädt sie sich einmal selbst neu.
- **HTTP-Caching** (`infra/nginx/default.conf.template`): `/assets/*` trägt einen Inhalts-Hash und
  ist ein Jahr lang `immutable`; `index.html`, `sw.js`, das Manifest und die Icons sind
  `no-cache` (bei jedem Laden geprüft, 304 wenn unverändert). nginx komprimiert die
  Build-Ausgabe mit gzip, nie die Antworten des Backends.
- **Entwicklung:** Den Service Worker gibt es nur in der Ausgabe von `vite build`; der
  Dev-Server (`vite`) hat keinen. Zum Ausprobieren `npx vite build && npx vite preview`
  (Port 4173, der Dev-Proxy für `/api`, `/mcp` und `/git` gilt) und in den DevTools unter
  Application → Service workers nachsehen.

## CI

GitHub Actions (`.github/workflows/ci.yml`). Bei jedem Push und Pull Request: Backend (ruff auf
`backend/` und `compiler/`, pytest gegen einen pgvector-Dienst, ohne Docling), Frontend (vitest,
vue-tsc, Build) und das Chart (`scripts/check-chart.sh`: `helm lint --strict`, Renderings und die
Fail-closed-Prüfungen). Bei einem `vX.Y.Z`-Tag zusätzlich:

1. `scripts/check-release-versions.sh` — `version` und `appVersion` des Charts, die Backend- und
   Compiler-Pakete und das Frontend nennen den Tag;
2. die drei Images, mit buildx gebaut und nach `ghcr.io/<owner>/<repo>/{backend,frontend,compiler}`
   als `vX.Y.Z` und `latest` gepusht (der Runner gibt vorher Speicherplatz frei: das Backend mit
   torch und den Docling-Modellen und die 9 GB große TeX-Live-Basis passten sonst nicht);
3. jedes gepushte Image wird gestartet: das Backend migriert zweimal, antwortet auf
   `/api/health`, importiert Docling, PDFium und FastMCP und enthält keine AGPL-Distribution
   (`python -m sqa_papers.licenses`); das Frontend rendert seine nginx-Konfiguration unter `/` und
   mit `BASE_PATH=/paper` und lehnt einen abschließenden Schrägstrich ab; der Compiler macht aus
   einem Dokument ein PDF (mit `COMPILER_SANDBOX=none`, da ein CI-Container keine
   User-Namespaces anlegen kann: geprüft wird das Image, nicht die Sandbox);
4. das Chart wird gepackt und nach `oci://ghcr.io/<owner>/<repo>/charts` gepusht.

Aus Actions gepushte Pakete sind zunächst **privat**. `backend`, `frontend`, `compiler` und
`charts/sqa-paper-tool` einmal öffentlich schalten (Paket-Einstellungen → Sichtbarkeit) oder dem
Cluster ein Pull-Secret geben (`imagePullSecrets`).
