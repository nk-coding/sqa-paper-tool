# Das SQA Paper Tool aus Pi nutzen

[Pi](https://github.com/earendil-works/pi) (`@earendil-works/pi-coding-agent`) unterstützt MCP
eingebaut (stdio und Streamable HTTP). Zusammen mit einem lokalen Modell begutachtet es
Paper, ohne dass das Paper das Institut verlässt: Pi fragt nach Gliederungen, Abbildungen,
Passagen und Urteilen, nie nach dem PDF.

## 1. Token

Das Projekt öffnen, in dem Pi arbeiten soll → Projekteinstellungen → Agent-Tokens → eines mit
`read` erstellen (dazu `register` und `verify`, wenn Pi dem Projekt Paper hinzufügen und
Aussagen prüfen soll, und `projects:read` / `projects:write` für das Manuskript). Das Token
sieht nur die Paper und Dateien dieses Projekts. In die Shell-Umgebung legen:

```bash
export SQA_PAPERS_TOKEN=sqa_pat_...
```

## 2. MCP-Server

`~/.pi/agent/mcp.json` (alle Projekte) oder `.pi/mcp.json` (ein Projekt):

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

oder `pi mcp add sqa-papers --url https://<host>/mcp --bearer-token-env-var SQA_PAPERS_TOKEN`
(die Exposure dann mit `/mcp` setzen). Ein laufendes Pi liest die Datei mit `/reload` neu.

`exposure: "direct"` zeigt dem Modell die Werkzeuge als gewöhnliche Werkzeuge statt im
Standard-Code-Modus von Pi; so bleibt der kleine Werkzeugsatz sichtbar und jeder Aufruf
nachvollziehbar. Dieselbe Verbindung für andere Clients: [Agenten verbinden](connect).

## 3. Modell

Pi in `~/.pi/agent/models.json` auf den Institutsendpunkt zeigen lassen (`"api":
"openai-completions"`, `baseUrl` des llm-proxy, Modell `qwen-38-27B`), damit auch das
Schlussfolgern lokal bleibt.

## 4. Arbeitsweise

Ein Prompt in dieser Art: *„Nutze sqa-papers. Finde für jede Aussage in meinem
Related-Work-Abschnitt das Paper unter den Papern des Projekts, prüfe die Aussage mit
verify_claim und liste die Urteile mit ihren Links.“* Ein Token pro Projekt: Für ein anderes
Projekt dort ein eigenes Token erstellen. Die MCP-Anweisungen des Servers beschreiben den Ablauf bereits
(Überblick → Listen → Stücke → Prüfen) und die Grenzen. Unter `Projekteinstellungen →
Agent-Tokens → Aufrufe` sehen Sie genau, was Pi gelesen hat.
