# Agenten verbinden

Jeder Coding-Agent, der MCP über Streamable HTTP spricht, kann mit einem Projekt arbeiten: Claude
Code, Codex, Cursor, OpenCode, Pi und andere. Der Server liegt unter `<base>/mcp` (`<base>` = die
Adresse, unter der Sie die App öffnen) und erwartet den Header `Authorization: Bearer <Projekt-Token>`.
Skripte und Agenten ohne MCP nutzen den [REST-Spiegel](mcp#rest-spiegel) mit denselben Werkzeugen.

**Projekteinstellungen → Agent-Tokens → Agent verbinden** zeigt die Snippets unten mit der Adresse
Ihres Servers und merkt sich den zuletzt gewählten Client.

## 1. Token

Im Projekt: **Projekteinstellungen → Agent-Tokens → Neues Token** (Rolle Editor oder Eigentümer).
Die Scopes wählen, die der Agent braucht ([Tabelle](mcp#token)); zum Schreiben eines Papers `read`,
`register`, `verify`, `projects:read`, `projects:write` und `git`. Das Geheimnis wird nur einmal
angezeigt. Legen Sie es in die Umgebung, aus der der Agent startet, nie in eine Konfigurationsdatei:

```bash
export SQA_PAPERS_TOKEN=sqa_pat_...
```

Jedes Snippet auf dieser Seite liest das Token aus `SQA_PAPERS_TOKEN`; die Konfigurationsdateien
können also eingecheckt werden. Das Token sieht nur sein Projekt; für ein anderes Projekt dort ein
Token erstellen. Unter `Projekteinstellungen → Agent-Tokens → Aufrufe` sehen Sie, was der Agent
gelesen hat.

## 2. Ihr Client

### Claude Code {#claude-code}

`.mcp.json` im Arbeitsverzeichnis (Claude Code ersetzt `${VAR}` in `url` und `headers`):

```json
{
  "mcpServers": {
    "sqa-papers": {
      "type": "http",
      "url": "https://<host>/mcp",
      "headers": {
        "Authorization": "Bearer ${SQA_PAPERS_TOKEN}"
      }
    }
  }
}
```

oder derselbe Eintrag mit einem Befehl (die einfachen Anführungszeichen lassen die Variable
unaufgelöst, das Geheimnis bleibt aus der Datei):

```bash
claude mcp add --transport http --scope project sqa-papers https://<host>/mcp \
  --header 'Authorization: Bearer ${SQA_PAPERS_TOKEN}'
```

Prüfen mit `/mcp`: Der Server listet seine Werkzeuge; `get_project` nennt das Projekt. Die ganze
Einrichtung in einer VM neben Ihrem Code (Git-Klon, Schreib-Workflow, ein `CLAUDE.md`-Baustein):
[Claude Code in einer VM](claude-code).

### Codex {#codex}

`~/.codex/config.toml` (oder `.codex/config.toml` in einem vertrauenswürdigen Projekt). Codex liest
das Bearer-Token aus der Variable, die `bearer_token_env_var` nennt:

```toml
[mcp_servers.sqa-papers]
url = "https://<host>/mcp"
bearer_token_env_var = "SQA_PAPERS_TOKEN"
```

oder:

```bash
codex mcp add sqa-papers --url https://<host>/mcp --bearer-token-env-var SQA_PAPERS_TOKEN
```

`codex mcp list` zeigt den Server; `/mcp` in Codex listet seine Werkzeuge.

### Cursor {#cursor}

`.cursor/mcp.json` im Arbeitsverzeichnis oder `~/.cursor/mcp.json` für alle. Cursor ersetzt
`${env:NAME}` in `url` und `headers`:

```json
{
  "mcpServers": {
    "sqa-papers": {
      "url": "https://<host>/mcp",
      "headers": {
        "Authorization": "Bearer ${env:SQA_PAPERS_TOKEN}"
      }
    }
  }
}
```

Cursor liest die Variable aus der Umgebung, in der es gestartet wurde: Vom Desktop gestartet sieht
es eine im Terminal exportierte Variable unter Umständen nicht; dann aus diesem Terminal starten
(`cursor .`) oder die Variable für die Sitzung setzen. Über Remote-SSH wird die Variable auf dem
lokalen Rechner gelesen. Der Server erscheint unter Settings → MCP mit seinen Werkzeugen.

### OpenCode {#opencode}

`opencode.json` im Arbeitsverzeichnis oder `~/.config/opencode/opencode.json`. OpenCode ersetzt
`{env:NAME}` (ohne `$`); `oauth: false` verhindert einen OAuth-Anmeldeversuch:

```json
{
  "$schema": "https://opencode.ai/config.json",
  "mcp": {
    "servers": {
      "sqa-papers": {
        "type": "remote",
        "url": "https://<host>/mcp",
        "headers": {
          "Authorization": "Bearer {env:SQA_PAPERS_TOKEN}"
        },
        "oauth": false
      }
    }
  }
}
```

oder (`--global` für alle Projekte):

```bash
opencode mcp add sqa-papers --url https://<host>/mcp \
  --header 'Authorization=Bearer {env:SQA_PAPERS_TOKEN}'
```

`opencode mcp list` zeigt die Verbindung. Versionen vor der V2-Konfiguration erwarten den Server
direkt unter `mcp` (`"mcp": { "sqa-papers": { "type": "remote", … } }`) statt unter `mcp.servers`.

### Pi {#pi}

`~/.pi/agent/mcp.json` (alle Projekte) oder `.pi/mcp.json` (ein Projekt, gelesen, sobald Sie ihm
vertrauen):

```json
{
  "mcpServers": {
    "sqa-papers": {
      "url": "https://<host>/mcp",
      "headers": {
        "Authorization": "Bearer ${SQA_PAPERS_TOKEN}"
      },
      "exposure": "direct"
    }
  }
}
```

oder:

```bash
pi mcp add sqa-papers --url https://<host>/mcp --bearer-token-env-var SQA_PAPERS_TOKEN
```

Der Befehl behält Pis Standard-Exposure (Code-Modus); `exposure: "direct"` zeigt dem Modell die
Werkzeuge als gewöhnliche Werkzeuge. Nach einer Änderung der Datei in einem laufenden Pi `/reload`
ausführen. Mit einem lokalen Modell: [Pi](pi).

### Andere Clients {#other}

Jeder Client mit Streamable HTTP und eigenen Headern braucht nur:

```text
# MCP (Streamable HTTP)
URL:    https://<host>/mcp
Header: Authorization: Bearer <value of $SQA_PAPERS_TOKEN>

# REST mirror: the same tools, JSON in and out
curl -s -H "Authorization: Bearer $SQA_PAPERS_TOKEN" https://<host>/api/v1/agent/tools
curl -s -H "Authorization: Bearer $SQA_PAPERS_TOKEN" -H 'Content-Type: application/json' -d '{}' \
  https://<host>/api/v1/agent/tools/get_project
```

Ein Client, der nur lokale (stdio-)Server startet, erreicht ihn über die Brücke
[mcp-remote](https://github.com/geelen/mcp-remote):

```json
{
  "mcpServers": {
    "sqa-papers": {
      "command": "npx",
      "args": ["-y", "mcp-remote", "https://<host>/mcp", "--header", "Authorization:${AUTH_HEADER}"],
      "env": { "AUTH_HEADER": "Bearer ${SQA_PAPERS_TOKEN}" }
    }
  }
}
```

(Keine Leerzeichen um `:` im Argument: Manche Clients geben Argumente mit Leerzeichen verstümmelt an
`npx` weiter. Ob `${SQA_PAPERS_TOKEN}` in `env` ersetzt wird, hängt vom Client ab; wenn nicht, den
Client mit exportiertem `AUTH_HEADER` starten.) Werkzeugliste und Argumente: [MCP und REST](mcp).

## Quellen

Die Formate folgen der Dokumentation des jeweiligen Clients, Stand 2026-12-12:
[Claude Code](https://code.claude.com/docs/en/mcp),
[Codex](https://developers.openai.com/codex/mcp) (und `codex mcp add --help`),
[Cursor](https://cursor.com/docs/context/mcp),
[OpenCode](https://opencode.ai/docs/mcp-servers/),
[Pi](https://pi.dev/docs/latest/mcp),
[mcp-remote](https://github.com/geelen/mcp-remote). Die Snippets stehen in
`frontend/src/lib/agentClients.ts`; ein Test hält diese Seite und die App im Gleichschritt.
