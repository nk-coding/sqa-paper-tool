# Agent-Tokens und MCP

Externe Agenten melden sich mit einem **Agent-Token** an. Ein Token gehört zu **einem
Projekt**: Es handelt in Ihrem Namen, aber nur in diesem Projekt. Es sieht dessen Paper (nie
die dort als vertraulich markierten), Dateien und Claims und sonst nichts – weder Ihre anderen
Projekte noch Paper, die andere Projekte halten.

**Token anlegen** im Projekt: **Projekteinstellungen → Agent-Tokens** (Rolle Editor oder
Eigentümer): Name, Berechtigungen und Ablauf.

| Berechtigung | Erlaubt |
|---|---|
| `read` | Paper des Projekts finden, Übersichten, Abbildungen/Tabellen/Formeln/Referenzen auflisten und abrufen, Suche, Passagen |
| `register` | dem Projekt ein Paper über seine Kennung hinzufügen (ohne PDF erscheint es unter [Literatur](./related-work) als *PDF fehlt*) |
| `verify` | eine Aussage gegen ein Paper des Projekts prüfen |
| `projects:read` | das Manuskript: Dateien lesen, kompilieren, Diagnosen, Claims |
| `projects:write` | Dateien des Manuskripts direkt bearbeiten, Belege an Claims hängen |
| `git` | das Repository des Projekts klonen und pushen ([Teilen](./writing-sharing)) |

Das Geheimnis wird **einmal** angezeigt; es gehört in die Konfiguration des Agenten. Ein
Token lässt sich jederzeit in den Projekteinstellungen widerrufen (die eigenen; der
Projekteigentümer kann jedes Token des Projekts widerrufen); sein Aufrufprotokoll zeigt jede
Anfrage mit Paper, Eintrag und Umfang. Ein Token erlischt, wenn Sie das Projekt verlassen. Für
ein anderes Projekt legen Sie dort ein eigenes Token an.

**Einstellungen → Agent-Tokens** (globale Einstellungen) listet alle Ihre Tokens über alle
Projekte, nur lesend. Tokens aus der Zeit, bevor Projekte alles besaßen (kontoweite Tokens ohne
Projekt), hat die Migration widerrufen; sie werden abgewiesen. Legen Sie im Projekt ein neues an.

**Grenzen.** Paper, die das Projekt offen hält (z. B. öffentliche arXiv-Paper), darf der Agent
ganz lesen, samt PDF. Im Projekt **vertraulich** markierte Paper erreicht er nur in begrenzten
Antworten (etwa zehn Sätze oder ein Unterabschnitt), angerechnet auf ein 24-Stunden-Budget je
Benutzer (über alle seine Tokens) und Paper, und nie als PDF. Ein hochgeladenes PDF ohne DOI oder
arXiv-ID beginnt vertraulich; nur Mitglieder ändern die Markierung. Jeder Aufruf steht im
Aufrufprotokoll des Tokens.

**Einen Agenten verbinden** (Claude Code, Codex, Cursor, OpenCode, Pi oder ein anderer
MCP-Client): Der Server spricht MCP über Streamable HTTP unter `/mcp` mit
`Authorization: Bearer <token>`. Unter der Token-Liste zeigt **Agent verbinden** die Konfiguration
für Ihren Client mit der Adresse dieses Servers; das Token kommt aus `SQA_PAPERS_TOKEN`. Schritt
für Schritt: [Agenten verbinden](../agents/connect) und [MCP-Werkzeuge](../agents/mcp).
