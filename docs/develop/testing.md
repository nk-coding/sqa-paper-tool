# Testing

- **Backend**: `cd backend && uv run pytest && uv run ruff check`. Pure unit tests run
  without a database; tests that need Postgres skip when `DATABASE_URL` is unreachable.
  The LLM is mocked by default (`LLM_PROVIDER=mock`).
- **Frontend**: `cd frontend && npm run test && npx vue-tsc -b` (`-b` follows the project references; the root `tsconfig.json` lists no files, so `--noEmit` alone checks nothing).
- **End-to-end**: Playwright in `e2e/` (`npx playwright test`), run locally against its own
  backend and worker (:8081, fresh database and data directory, mock LLM) and its own web server
  (:5201); `E2E_PORT_OFFSET` shifts both. The suite needs no internet: specs that would fetch a
  public page (web link sources) run only with `E2E_INTERNET=1`.

## End-to-end web server

The suite serves the **production build** of the frontend (`vite build` once per run into
`e2e/dist/web-<port>`, then `vite preview` with the dev proxy; `e2e/vite.config.mts`), not the
Vite dev server. Output and Vite cache directory are per web port, so suites on shifted ports
(`E2E_PORT_OFFSET`) can run at the same time (Vite refuses a second build with the same cache).
The dev server serves every module on its own: opening a project took ~800 requests (the app's
~390 modules, Monaco's pre-bundled chunks, raw files and stylesheets), and Chrome sends at most
6 HTTP/1.1 requests per host at a time. The editor then showed
"Connecting …" for 10–25 s after the page load, longer with two workers on a busy machine, and
specs failed at their 20 s editor wait while backend and database were idle (no lock waits, no
long transactions; every API request and the websocket answered within a second or two). The
build adds ~40 s to the start, in parallel with the backend's. Service workers are blocked in
the suite (`serviceWorkers: "block"`): the build's Workbox worker would precache every chunk in
each fresh browser context. `vite preview` sends the app's frame policy like nginx
(`appFramePolicy`), so the HTML artefact spec sees the same sandbox as production.

When an e2e spec times out, tell the two kinds of waits apart in its trace
(`trace.zip`, `*.network`): requests answered late or never sent point at the browser or the web
server, a slow API request or websocket upgrade at the backend.

## Guards

A test that pins a rule is named as the rule, as a sentence:
`test_confidential_hides_only_the_pdf_and_full_text_from_tokens_and_guests.py`,
`test_every_route_requires_authentication.py`, `locales.test.ts`. Test file names are
unique across the repository. When a rule changes, its guard and its documentation change
in the same commit.

Guards worth keeping green: route authentication, exposure caps and budget, i18n parity,
docs page parity (every page exists under `docs/` and `docs/de/`), no native `title`
tooltips, no plain browser form controls outside `components/ui`.
