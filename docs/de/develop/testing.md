# Tests

- **Backend**: `cd backend && uv run pytest && uv run ruff check`. Reine Unit-Tests laufen
  ohne Datenbank; Tests, die Postgres brauchen, werden übersprungen, wenn `DATABASE_URL`
  nicht erreichbar ist. Das LLM ist standardmäßig ein Mock (`LLM_PROVIDER=mock`).
- **Frontend**: `cd frontend && npm run test && npx vue-tsc --noEmit`.
- **End-to-End**: Playwright in `e2e/` (`npx playwright test`), lokal gegen ein eigenes
  Backend mit Worker (:8081, frische Datenbank und frisches Datenverzeichnis, Mock-LLM) und einen
  eigenen Webserver (:5201); `E2E_PORT_OFFSET` verschiebt beide.

## Webserver der End-to-End-Tests

Die Suite liefert den **Produktions-Build** des Frontends aus (`vite build` einmal pro Lauf nach
`e2e/dist/web-<port>`, dann `vite preview` mit dem Proxy des Dev-Servers; `e2e/vite.config.mts`),
nicht den Vite-Dev-Server. Ausgabe- und Vite-Cache-Verzeichnis gibt es je Web-Port, damit Suiten
auf verschobenen Ports (`E2E_PORT_OFFSET`) gleichzeitig laufen können (Vite verweigert einen
zweiten Build mit demselben Cache). Der Dev-Server liefert jedes Modul einzeln: ein Projekt zu öffnen
brauchte rund 800 Anfragen (die ~390 Module der App, Monacos vorgebündelte Chunks, Einzeldateien
und Stylesheets), und Chrome schickt höchstens 6 HTTP/1.1-Anfragen gleichzeitig an einen Host. Der
Editor zeigte dann nach dem Laden der Seite 10–25 s lang „Verbinde …“, mit zwei Workern auf einer
ausgelasteten Maschine länger, und Specs scheiterten an ihrer 20-s-Wartezeit auf den Editor,
während Backend und Datenbank untätig waren (keine Sperrwartezeiten, keine langen Transaktionen;
jede API-Anfrage und der Websocket antworteten binnen ein bis zwei Sekunden). Der Build verlängert
den Start um ~40 s, parallel zum Start des Backends. Service Worker sind in der Suite blockiert
(`serviceWorkers: "block"`): der Workbox-Worker des Builds würde in jedem frischen Browserkontext
alle Chunks vorab laden.

Läuft ein E2E-Spec in eine Zeitüberschreitung, die beiden Arten des Wartens im Trace
(`trace.zip`, `*.network`) auseinanderhalten: spät beantwortete oder nie gesendete Anfragen deuten
auf Browser oder Webserver, eine langsame API-Anfrage oder ein langsamer Websocket-Aufbau auf das
Backend.

## Wächter

Ein Test, der eine Regel festhält, heißt wie die Regel, als Satz:
`test_a_confidential_paper_is_invisible_to_guests.py`,
`test_every_route_requires_authentication.py`, `locales.test.ts`. Testdateinamen sind im
ganzen Repository eindeutig. Ändert sich eine Regel, ändern sich ihr Wächter und ihre
Dokumentation im selben Commit.

Wächter, die grün bleiben sollen: Authentifizierung jeder Route, Freigabegrenzen und
Budget, i18n-Parität, Parität der Doku-Seiten (jede Seite unter `docs/` und `docs/de/`),
keine nativen `title`-Tooltips.
