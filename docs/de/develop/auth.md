# Konten und Anmeldung

Zwei Wege der Anmeldung, gewählt mit `AUTH_MODE`: `local` (Benutzername + Passwort; Standard für
Entwicklung und Tests), `oidc` („Mit SQA anmelden“ über das Keycloak des Instituts; der einzige
Modus des Helm-Charts) oder `both`. Beide enden in derselben serverseitigen Session; Gäste eines
Freigabelinks und Agent-Tokens melden sich nicht an und bleiben vom Modus unberührt.

- **Lokale Konten**: Passwörter mit argon2id plus Server-Pepper (`SECRET_PEPPER`) gehasht.
  Das erste Konto entsteht mit `sqa-papers create-admin` oder aus
  `ADMIN_USERNAME`/`ADMIN_PASSWORD`; Administratoren legen weitere Konten an. Mit
  `AUTH_MODE=oidc` antwortet das Passwortformular mit 403 (`local_login_disabled`), außer
  `EMERGENCY_LOCAL_ADMIN=true` öffnet es wieder, und zwar nur für lokale **Admin**-Konten (alle
  anderen bekommen die Antwort „falsches Passwort“) — die Tür für einen Keycloak-Ausfall; solange
  sie offen ist, warnt das Backend im Log.
- **Sessions** liegen auf dem Server: Der Browser hält ein undurchsichtiges Cookie
  (`SESSION_COOKIE`), die Datenbank nur dessen sha256. Laufzeit `SESSION_DAYS`. Das Cookie ist
  `Secure`, sobald `PUBLIC_BASE_URL` https ist, und immer mit `APP_ENV=production` (siehe
  *Transportsicherheit*).
- **Rollen**: `admin` (Konten, Protokolle aller Tokens, Jobs) und `member`.
- **Agent-Tokens** (`sqa_pat_<prefix>_<secret>`) werden in einem Projekt angelegt
  (`/api/projects/{id}/tokens`, Rolle ≥ Editor) und gehören einem Konto und diesem Projekt
  (`api_tokens.project_id`). Sie handeln als ihr Konto, nur in diesem Projekt und mit dessen
  aktueller Rolle dort (wer das Projekt verlässt, beendet sie). Das Geheimnis wird einmal angezeigt
  und gehasht gespeichert; Tokens haben Berechtigungen (`read`, `register`, `verify`,
  `projects:read`, `projects:write`, `git`), optionalen Ablauf, `last_used_at` und lassen sich von
  ihrem Konto oder dem Projekteigentümer widerrufen. `GET /api/tokens` listet die Tokens eines
  Kontos über alle Projekte, nur lesend. Kontoweite Tokens aus der Zeit vor der Umstellung hat
  Migration 009 widerrufen; sie werden abgewiesen.
- **Standardmäßig geschlossen**: Routenmodule importieren ihre Schranke aus
  `sqa_papers.api.deps`: `current_user`, `require_admin`, `agent_principal` +
  `require_scope("read"|"register"|"verify")` oder `public` (nur `/api/health`,
  `/api/auth/{login,logout,config}` und `/api/auth/oidc/{login,callback}`). Ein Wächtertest läuft alle Routen ab und schlägt bei einer
  ungeschützten fehl. FastAPI 0.167 kapselt eingebundene Router, daher enthält
  `app.routes` keine `APIRoute`s — sie werden mit `sqa_papers.api.app.api_routes(app)`
  durchlaufen.
- Der Aufrufer steht zusätzlich als Kontextvariable bereit (`auth.models.current_user_var`,
  `current_principal_var`), etwa für Spalten wie `created_by`.
- **Sichtbarkeit** (`access.visibility`, docs/REORG.md §3): Das Projekt besitzt alles. Ein Konto
  sieht ein Paper genau dann, wenn es Mitglied eines Projekts ist, das es hält (jede Rolle);
  Gäste eines Freigabelinks nur die nicht vertraulichen Paper ihres Projekts, Tokens alle Paper
  ihres Projekts (vertrauliche nur als begrenzte Auszüge, Entscheidung 2026-12-11).
  Mitglieder ab Rolle Editor fügen Projektpaper hinzu, entfernen sie und schalten *vertraulich*
  um. Chats und Berichte gehören zu einem Projekt und sind privat, bis sie mit den Mitgliedern des
  Projekts geteilt werden. Es gibt keine globale Bibliothek und kein Paper, das alle sehen.

## Mit SQA anmelden (OIDC)

`auth/oidc.py`, `auth/provisioning.py`, `api/routes/auth_oidc.py`; Wächtertests
`tests/test_oidc_*.py` gegen einen nachgebauten Provider (`tests/oidc_fake_provider.py`:
Discovery, JWKS mit erzeugtem RSA-Schlüssel, Token- und Userinfo-Endpunkt über
`httpx.MockTransport`).

- **Ablauf**: Authorization Code mit PKCE (`S256`) als **vertraulicher** Client.
  `GET /api/auth/oidc/login?next=/p/…` liest das Discovery-Dokument von `OIDC_ISSUER` (1 h
  gecacht; dessen `issuer` muss passen) und leitet mit `state`, `nonce` und PKCE-Challenge zu
  Keycloak um. Diese drei Werte und `next` liegen in einem 10-Minuten-Cookie `sqa_oidc`
  (HttpOnly, SameSite=Lax, Pfad `/api/auth/oidc`), signiert mit einem aus `SECRET_PEPPER`
  abgeleiteten HMAC-Schlüssel. `GET /api/auth/oidc/callback` prüft `state` gegen das Cookie,
  tauscht den Code am Token-Endpunkt (Client-Secret per HTTP Basic + Verifier, httpx) und prüft
  das **ID-Token**: Signatur gegen die JWKS des Issuers (nur asymmetrische Verfahren, gecacht,
  ein unbekanntes `kid` lädt höchstens alle 30 s neu), `iss`, `aud` enthält `OIDC_CLIENT_ID`
  (`azp` muss der Client sein, wenn vorhanden oder bei mehreren Audiences), `exp`/`iat` (30 s
  Toleranz) und `nonce`. Mit `OIDC_USERINFO=true` kommen die Userinfo-Claims (gleiches `sub`)
  dazu. Anders als llm-proxy (ADR-0011, Claims nur per Userinfo über TLS) prüfen wir das ID-Token
  immer: Das Chart kann über reines HTTP laufen, dann bürgt nur die Signatur für die Claims.
- Fehler leiten auf `/login?error=oidc_<code>` um (`state`, `exchange`, `token`, `provider`,
  `denied`, `disabled`, `account`); der Grund steht im Log, die Seite zeigt eine allgemeine
  Meldung. `next` wird nur befolgt, wenn es ein Pfad derselben Seite ist.
- **Konten (JIT)**: gefunden über `sub` (`users.oidc_subject`, Migration 011; `auth_source` ist
  `local` oder `oidc`, OIDC-Konten haben kein Passwort, `email` ist optional). Nie über Name oder
  E-Mail mit einem lokalen Konto verknüpft: Ein vergebener `preferred_username` bekommt `-2`,
  `-3` … angehängt. Benutzername, Anzeigename (`name`, sonst Vor- + Nachname) und E-Mail folgen
  Keycloak bei jeder Anmeldung. Gesperrte Konten werden abgewiesen. OIDC-Konten können weder das
  Passwortformular nutzen noch ein Passwort ändern.
- **Admins** (wie llm-proxy ADR-0003): Mit `OIDC_ADMIN_GROUP` werden Mitglieder dieser Gruppe im
  Claim `OIDC_GROUPS_CLAIM` (Standard `groups`; ein Punktpfad wie `realm_access.roles` geht,
  `/name` aus „Full group path“ passt zu `name`) bei jeder Anmeldung `admin`, alle anderen
  `member`: Wer die Gruppe verlässt, verliert die Rolle bei der nächsten Anmeldung. **Fehlt** der
  Claim ganz, bleibt die Rolle, wie sie ist — ein kaputter Mapper darf nicht alle herabstufen.
  Mit ihr gilt eine in der App gesetzte Rolle bis zur nächsten Anmeldung des Kontos.
- **Ohne Admin-Gruppe** (`OIDC_ADMIN_GROUP` ist optional): Rollen werden in der App gepflegt
  (Seite Konten). Das **erste OIDC-Konto** der Instanz wird **Admin**, damit dort jemand Rollen
  vergeben kann; jedes weitere beginnt als `member`. Ein lokaler Start-Admin (`ADMIN_USERNAME`)
  zählt nicht, denn im OIDC-Modus kann er sich nicht anmelden. Gleichzeitige erste Anmeldungen
  werden nacheinander behandelt, sodass nur eine Admin wird. Hat sich die falsche Person zuerst
  angemeldet oder fehlt der letzte Admin, hilft der Server:
  `sqa-papers set-role <benutzername> admin|member` (im App-Pod).
- **Abmelden** beendet die Session. Mit `OIDC_LOGOUT=true` liefert `POST /api/auth/logout`
  zusätzlich eine `logout_url` (der `end_session_endpoint` des Providers mit `client_id` und
  `post_logout_redirect_uri=<PUBLIC_BASE_URL>/login`), zu der der Browser wechselt und so auch die
  Keycloak-Session beendet; sonst meldet „Mit SQA anmelden“ sofort wieder an, solange Keycloak den
  Browser noch kennt.
- `GET /api/auth/config` (öffentlich) sagt der Anmeldeseite, was sie zeigt: `{oidc, local, emergency}`.

### Keycloak-Client

Im Realm (z. B. `sqa`) einen Client anlegen:

| Einstellung | Wert |
|---|---|
| Client ID | `sqa-paper-tool` (`oidc.clientId`) |
| Client authentication | **An** (vertraulich); das Secret unter *Credentials* in `secret.oidcClientSecret` |
| Authentication flow | nur Standard flow (kein Implicit, keine Direct Access Grants) |
| PKCE-Verfahren (*Advanced*) | `S256` |
| Valid redirect URIs | `<öffentliche URL>/api/auth/oidc/callback`, z. B. `http://<ip>/api/auth/oidc/callback` |
| Valid post logout redirect URIs | `<öffentliche URL>/login` (nur mit `oidc.logoutAtProvider`) |
| Web origins | `<öffentliche URL>` (oder `+`) |
| Client scopes → dedizierter Scope → Mapper | *Group Membership*, Token Claim Name `groups`, Full group path **aus**, Add to ID token **an** (Userinfo an, Access Token optional) |

Optional eine Admin-Gruppe anlegen (z. B. `paper-admins`) und `oidc.adminGroup` auf ihren Namen
setzen. Ohne sie ist die erste Person, die sich anmeldet, Admin (siehe oben).

### Transportsicherheit

Wie llm-proxy ADR-0025: `APP_ENV` (standardmäßig `production`, sonst `development`, `test`) plus
`ALLOW_INSECURE_HTTP` (Standard false). Reines HTTP für `PUBLIC_BASE_URL`, `OIDC_ISSUER`,
`OIDC_REDIRECT_URI` (und HTTP-Endpunkte im Discovery-Dokument) gilt nur mit
`APP_ENV=development|test` **und** `ALLOW_INSECURE_HTTP=true`; eine stillschweigende
Localhost-Ausnahme gibt es nicht. Production lehnt `ALLOW_INSECURE_HTTP=true` und
`COOKIE_SECURE=false` ab und setzt Cookies immer `Secure`. `create_app()` (und `sqa-papers serve`)
starten bei jedem Verstoß oder unvollständiger OIDC-Konfiguration nicht
(`config.transport_problems`). `scripts/dev.sh` exportiert `APP_ENV=development
ALLOW_INSECURE_HTTP=true`, Tests und e2e nutzen `APP_ENV=test`.

Das Helm-Chart hat keinen Wert `APP_ENV`: `allowInsecureHttp: true` rendert
`APP_ENV=development` und `ALLOW_INSECURE_HTTP=true` und gibt in den Installationshinweisen eine
deutliche Warnung aus; ohne den Schalter rendert das Chart keine HTTP-URLs. Das ist die
Übergangslösung für eine Installation, die nur über eine IP erreichbar ist. Über reines HTTP auf
einer IP behandeln Browser die Seite als unsicheren Kontext: Der **Service Worker**
(Offline-Cache, siehe Bereitstellung) wird nicht registriert und die **Zwischenablage-API**
(Kopier-Knöpfe) fehlt; alles andere funktioniert. Codes und Cookies gehen unverschlüsselt über das
Netz — nur in einem vertrauenswürdigen Netz nutzen und auf einen Hostnamen mit TLS wechseln,
sobald es einen gibt.
